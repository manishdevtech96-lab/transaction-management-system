from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from app.models.transaction import Transaction, TransactionStatus
from app.models.account import Account
from app.models.journal import JournalEntry, EntryType
from app.models.audit import AuditLog
from fastapi import HTTPException
from decimal import Decimal

async def post_transaction(transaction_id: str, db: AsyncSession):
    # lock the transaction row
    result = await db.execute(
        select(Transaction)
        .where(Transaction.id == transaction_id)
        .with_for_update()
    )
    transaction = result.scalar_one_or_none()

    if not transaction:
        raise HTTPException(status_code=404, detail="Transaction not found")
    if transaction.status != TransactionStatus.APPROVED:
        raise HTTPException(status_code=400, detail=f"Cannot post a {transaction.status} transaction")

    # lock both accounts to prevent concurrent balance corruption
    from_result = await db.execute(
        select(Account)
        .where(Account.id == transaction.from_account_id)
        .with_for_update()
    )
    from_account = from_result.scalar_one()

    to_result = await db.execute(
        select(Account)
        .where(Account.id == transaction.to_account_id)
        .with_for_update()
    )
    to_account = to_result.scalar_one()

    # check sufficient balance
    if from_account.balance < transaction.amount:
        transaction.status = TransactionStatus.REJECTED
        db.add(AuditLog(
            transaction_id=transaction.id,
            action="REJECTED",
            from_status="APPROVED",
            to_status="REJECTED",
            performed_by="system",
            extra_data={"reason": "insufficient balance"},
        ))
        await db.flush()
        raise HTTPException(status_code=400, detail="Insufficient balance")

    # move the money
    from_account.balance -= transaction.amount
    to_account.balance += transaction.amount

    # create double-entry journal entries
    db.add(JournalEntry(
        transaction_id=transaction.id,
        account_id=from_account.id,
        entry_type=EntryType.DEBIT,
        amount=transaction.amount,
    ))
    db.add(JournalEntry(
        transaction_id=transaction.id,
        account_id=to_account.id,
        entry_type=EntryType.CREDIT,
        amount=transaction.amount,
    ))

    transaction.status = TransactionStatus.POSTED
    db.add(AuditLog(
        transaction_id=transaction.id,
        action="POSTED",
        from_status="APPROVED",
        to_status="POSTED",
        performed_by="system",
    ))

    await db.flush()
    await db.refresh(transaction)
    return transaction
