from pydantic import BaseModel, UUID4
from decimal import Decimal
from datetime import datetime

class AccountCreate(BaseModel):
    name: str
    account_number: str
    balance: Decimal = Decimal("0.00")

class AccountResponse(BaseModel):
    id: UUID4
    name: str
    account_number: str
    balance: Decimal
    created_at: datetime

    model_config = {"from_attributes": True}
