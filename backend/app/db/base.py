from datetime import datetime

from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings
from app.db.types import UTCDateTime

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    # Every `Mapped[datetime]` column is stored and returned as UTC.
    type_annotation_map = {datetime: UTCDateTime}


def ensure_schema_is_current() -> None:
    """Stop with a clear message if the database predates the current models.

    `create_all` adds missing tables but never alters existing ones, and there
    is no migration tool yet.
    """
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    outdated = []
    for table in Base.metadata.sorted_tables:
        if table.name not in existing_tables:
            continue
        existing_columns = {column["name"] for column in inspector.get_columns(table.name)}
        missing = {column.name for column in table.columns} - existing_columns
        if missing:
            outdated.append(f"{table.name} ({', '.join(sorted(missing))})")
    if outdated:
        raise RuntimeError(
            "The database is older than the code. Missing columns: "
            + "; ".join(outdated)
            + ". For local development, delete backend/metis.db and restart."
        )


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
