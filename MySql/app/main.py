from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from .api import router
from .config import settings
from .database import engine, get_db
from .models import FlashRecord


def ensure_flash_record_schema() -> None:
    FlashRecord.__table__.create(bind=engine, checkfirst=True)
    columns = {column["name"] for column in inspect(engine).get_columns("flash_records")}
    if "operator_username" not in columns:
        with engine.begin() as connection:
            connection.execute(text(
                "ALTER TABLE flash_records "
                "ADD COLUMN operator_username VARCHAR(80) NULL AFTER operator_user_id"
            ))
            connection.execute(text(
                "CREATE INDEX ix_flash_records_operator_username "
                "ON flash_records (operator_username)"
            ))
    with engine.begin() as connection:
        connection.execute(text(
            "UPDATE flash_records AS records "
            "JOIN users ON users.id = records.operator_user_id "
            "SET records.operator_username = users.username "
            "WHERE records.operator_username IS NULL"
        ))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.validate_secrets()
    settings.firmware_storage.mkdir(parents=True, exist_ok=True)
    ensure_flash_record_schema()
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Local prototype for CAN firmware authorization and traceability.",
    lifespan=lifespan,
)
app.include_router(router)


@app.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    return {"status": "ok", "environment": settings.app_env}
