from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.accounts import router as accounts_router
from app.api.transactions import router as transactions_router
from app.database import init_db
from app.config import settings

app = FastAPI(
    title="Transaction Management System",
    description="Reliable transaction processing with approval workflows, idempotency, and audit trails",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def startup():
    init_db(settings.DATABASE_URL)

app.include_router(accounts_router)
app.include_router(transactions_router)

@app.get("/health")
async def health_check():
    return {"status": "ok"}
