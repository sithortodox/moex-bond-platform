import os
import time
import logging
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase

log = logging.getLogger("database")

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://moex:moex123@localhost:5432/moex_bonds",
)

if os.environ.get("AMVERA") and not os.environ.get("DATABASE_URL"):
    _db_host = os.environ.get("POSTGRES_HOST", "localhost")
    _db_port = os.environ.get("POSTGRES_PORT", "5432")
    _db_user = os.environ.get("POSTGRES_USER", "moex")
    _db_pass = os.environ.get("POSTGRES_PASSWORD", "moex123")
    _db_name = os.environ.get("POSTGRES_DB", "moex_bonds")
    DATABASE_URL = f"postgresql://{_db_user}:{_db_pass}@{_db_host}:{_db_port}/{_db_name}"

engine = create_engine(
    DATABASE_URL,
    pool_size=20,
    max_overflow=10,
    connect_args={"connect_timeout": 5},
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
        Base.metadata.create_all(bind=engine)
        log.info("Database tables created/verified")
        return True
    except Exception as e:
        log.error("Failed to create tables: %s", e)
        return False
