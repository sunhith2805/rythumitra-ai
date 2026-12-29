import os
from dotenv import load_dotenv
from sqlalchemy import text
from sqlmodel import SQLModel, create_engine, Session

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./rythumitra.db")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, echo=False, connect_args=connect_args)


def _ensure_sqlite_columns() -> None:
    """Safely add profile_id to existing SQLite tables so no legacy farmer data is lost."""
    if not DATABASE_URL.startswith("sqlite"):
        return
    with engine.begin() as conn:
        for table_name in ("transaction", "chatlog"):
            rows = conn.execute(text(f"PRAGMA table_info('{table_name}')")).fetchall()
            cols = {row[1] for row in rows}
            if cols and "profile_id" not in cols:
                conn.execute(
                    text(
                        f"ALTER TABLE '{table_name}' "
                        "ADD COLUMN profile_id VARCHAR DEFAULT 'farmer'"
                    )
                )
                conn.execute(
                    text(
                        f"UPDATE '{table_name}' SET profile_id = 'farmer' "
                        "WHERE profile_id IS NULL OR profile_id = ''"
                    )
                )


def create_db_and_tables() -> None:
    SQLModel.metadata.create_all(engine)
    _ensure_sqlite_columns()


def get_session():
    with Session(engine) as session:
        yield session
