from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import get_db
from app.models.transaction import Transaction, TransactionStatus
from app.models.account import Account
from app.models.audit import AuditLog
from app.models.journal import JournalEntry, EntryType
from app.schemas.transaction import TransactionCreate, TransactionResponse
import uuid

router = APIRouter(prefix="/transactions", tags=["transactions"])

@router.post("/", response_model=TransactionResponse, status_code=201)
async def create_transaction(
    payload: TransactionCreate,
    db: AsyncSession = Depends(get_db),
    idempotency_key: str = Header(...),
):
    existing = await db.execute(
        select(Transaction).where(Transaction.idempotency_key == idempotency_key)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Duplicate request: idempotency key already used")

    from_acc = await db.execute(select(Account).where(Account.id == payload.from_account_id))
    if not from_acc.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Source account not found")

    to_acc = await db.execute(select(Account).where(Account.id == payload.to_account_id))
    if not to_acc.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Destination account not found")

    transaction = Transaction(
        idempotency_key=idempotency_key,
        **payload.model_dump()
    )
    db.add(transaction)
    await db.flush()

    audit = AuditLog(
        transaction_id=transaction.id,
        action="CREATED",
        to_status="PENDING",
        performed_by="system",
    )
    db.add(audit)
    await db.refresh(transaction)
    return transaction


@router.get("/{transaction_id}", response_model=TransactionResponse)
async def get_transaction(transaction_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Transaction).where(Transaction.id == transaction_id))
    transaction = result.scalar_one_or_none()
    if not transaction:
        raise HTTPException(status_code=404, detail="Transaction not found")
    return transaction


@router.post("/{transaction_id}/approve", response_model=TransactionResponse)
async def approve_transaction(transaction_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Transaction).where(Transaction.id == transaction_id))
    transaction = result.scalar_one_or_none()
    if not transaction:
        raise HTTPException(status_code=404, detail="Transaction not found")
    if transaction.status != TransactionStatus.PENDING:
        raise HTTPException(status_code=400, detail=f"Cannot approve a {transaction.status} transaction")

    transaction.status = TransactionStatus.APPROVED
    db.add(AuditLog(
        transaction_id=transaction.id,
        action="APPROVED",
        from_status="PENDING",
        to_status="APPROVED",
        performed_by="system",
    ))
    await db.flush()
    await db.refresh(transaction)
    return transaction


@router.post("/{transaction_id}/reject", response_model=TransactionResponse)
async def reject_transaction(transaction_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Transaction).where(Transaction.id == transaction_id))
    transaction = result.scalar_one_or_none()
    if not transaction:
        raise HTTPException(status_code=404, detail="Transaction not found")
    if transaction.status != TransactionStatus.PENDING:
        raise HTTPException(status_code=400, detail=f"Cannot reject a {transaction.status} transaction")

    transaction.status = TransactionStatus.REJECTED
    db.add(AuditLog(
        transaction_id=transaction.id,
        action="REJECTED",
        from_status="PENDING",
        to_status="REJECTED",
        performed_by="system",
    ))
    await db.flush()
    await db.refresh(transaction)
    return transaction


@router.post("/{transaction_id}/post", response_model=TransactionResponse)
async def post_transaction_endpoint(transaction_id: str, db: AsyncSession = Depends(get_db)):
    from app.services.transaction_service import post_transaction
    return await post_transaction(transaction_id, db)


@router.post("/{transaction_id}/reverse", response_model=TransactionResponse)
async def reverse_transaction(transaction_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Transaction).where(Transaction.id == transaction_id).with_for_update()
    )
    transaction = result.scalar_one_or_none()
    if not transaction:
        raise HTTPException(status_code=404, detail="Transaction not found")
    if transaction.status != TransactionStatus.POSTED:
        raise HTTPException(status_code=400, detail=f"Cannot reverse a {transaction.status} transaction")

    from_result = await db.execute(
        select(Account).where(Account.id == transaction.from_account_id).with_for_update()
    )
    from_account = from_result.scalar_one()

    to_result = await db.execute(
        select(Account).where(Account.id == transaction.to_account_id).with_for_update()
    )
    to_account = to_result.scalar_one()

    from_account.balance += transaction.amount
    to_account.balance -= transaction.amount

    db.add(JournalEntry(
        transaction_id=transaction.id,
        account_id=from_account.id,
        entry_type=EntryType.CREDIT,
        amount=transaction.amount,
    ))
    db.add(JournalEntry(
        transaction_id=transaction.id,
        account_id=to_account.id,
        entry_type=EntryType.DEBIT,
        amount=transaction.amount,
    ))

    transaction.status = TransactionStatus.REVERSED
    db.add(AuditLog(
        transaction_id=transaction.id,
        action="REVERSED",
        from_status="POSTED",
        to_status="REVERSED",
        performed_by="system",
    ))

    await db.flush()
    await db.refresh(transaction)
    return transaction
