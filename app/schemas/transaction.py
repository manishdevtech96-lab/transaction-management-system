from pydantic import BaseModel, UUID4, field_validator
from decimal import Decimal
from datetime import datetime
from app.models.transaction import TransactionStatus

class TransactionCreate(BaseModel):
    from_account_id: UUID4
    to_account_id: UUID4
    amount: Decimal
    description: str | None = None

    @field_validator("amount")
    @classmethod
    def amount_must_be_positive(cls, v):
        if v <= 0:
            raise ValueError("Amount must be greater than zero")
        return v

class TransactionResponse(BaseModel):
    id: UUID4
    idempotency_key: str
    from_account_id: UUID4
    to_account_id: UUID4
    amount: Decimal
    status: TransactionStatus
    description: str | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
