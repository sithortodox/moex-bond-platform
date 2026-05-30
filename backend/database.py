import os
import time
import logging
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase

log = logging.getLogger("database")

DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    if os.environ.get("ENV") == "development":
        DATABASE_URL = "postgresql://moex:moex123@localhost:5432/moex_bonds"
        log.warning("DATABASE_URL not set, using development fallback")
    else:
        raise RuntimeError("DATABASE_URL environment variable is required")

_connect_args = {"connect_timeout": 5} if not DATABASE_URL.startswith("sqlite") else {"check_same_thread": False}

engine = create_engine(
    DATABASE_URL,
    pool_size=20 if not DATABASE_URL.startswith("sqlite") else 5,
    max_overflow=10 if not DATABASE_URL.startswith("sqlite") else 0,
    connect_args=_connect_args,
)
SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def wait_for_db(max_retries: int = 30, delay: int = 2):
    for i in range(max_retries):
        try:
            conn = engine.connect()
            conn.close()
            log.info("Database connection established")
            return True
        except Exception as e:
            log.warning("DB not ready (attempt %d/%d): %s", i + 1, max_retries, e)
            time.sleep(delay)
    log.error("Could not connect to database after %d attempts", max_retries)
    return False


def init_db():
    if not wait_for_db():
        return False
    try:
        if os.environ.get("ENV") in ("development", "test") or DATABASE_URL.startswith("sqlite"):
            Base.metadata.create_all(bind=engine)
            log.info("Database tables created/verified")
        else:
            log.info("Database initialized (use Alembic for migrations in production)")
        return True
    except Exception as e:
        log.error("Failed to initialize database: %s", e)
        return False
