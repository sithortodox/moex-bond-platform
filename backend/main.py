from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.api.routes import router
from backend.database import init_db, engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    ok = init_db()
    if not ok:
        import logging
        logging.getLogger("main").error("Database init failed — check DATABASE_URL")
    yield

app = FastAPI(title="MOEX Bond Platform API", version="2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.get("/health")
def health():
    db_ok = False
    try:
        conn = engine.connect()
        conn.close()
        db_ok = True
    except Exception:
        pass
    return {"status": "ok" if db_ok else "degraded", "db": db_ok}
