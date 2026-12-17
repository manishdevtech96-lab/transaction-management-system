from app.workers.celery_app import celery_app
import asyncio

@celery_app.task(bind=True, max_retries=3, default_retry_delay=5)
def post_transaction_task(self, transaction_id: str, database_url: str):
    async def _run():
        from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
        from sqlalchemy.orm import sessionmaker
        from app.services.transaction_service import post_transaction

        engine = create_async_engine(database_url)
        AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

        async with AsyncSessionLocal() as session:
            try:
                await post_transaction(transaction_id, session)
                await session.commit()
            except Exception as e:
                await session.rollback()
                raise e
            finally:
                await engine.dispose()

    try:
        asyncio.run(_run())
    except Exception as exc:
        raise self.retry(exc=exc)
