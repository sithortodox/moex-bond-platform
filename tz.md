# ТЕХНИЧЕСКОЕ ЗАДАНИЕ
## MOEX Bond Platform v2 — Исправления и улучшения

**Статус проекта:** Production
**Объём изменений:** Полный рефакторинг (один PR)
**Stack:** Python 3.12, FastAPI, Streamlit, PostgreSQL 16, SQLAlchemy 2.0

---

## ЧАСТЬ 1: КРИТИЧЕСКИЕ ПРОБЛЕМЫ БЕЗОПАСНОСТИ

### 1.1 Убрать захардкоженные credentials

**Проблема:** Логин `admin` и SHA-256 хеш пароля в `frontend/app.py:18-20`. Пароль БД `moex123` как fallback в `database.py:11`, `start.sh:3`, `docker-compose.yml:7`.

**Решение:**

**Файл `backend/database.py`:**
```python
DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL environment variable is required")
```
Убрать fallback. При старте без переменной — краш с понятным сообщением.

**Файл `frontend/app.py`:**
- Убрать `_CREDENTIALS` dict из кода
- Читать из env: `ADMIN_USERNAME` и `ADMIN_PASSWORD_HASH`
- В `docker-compose.yml` передавать через env-секреты (или `.env` файл, добавить в `.gitignore`)
- Заменить SHA-256 на `bcrypt` (добавить `bcrypt` в requirements.txt)

**Файл `docker-compose.yml`:**
- Добавить `env_file: .env` на сервисы `api` и `app`
- `.env` (gitignored) содержит `DB_PASSWORD=...`, `ADMIN_PASSWORD_HASH=...`
- Убрать `${DB_PASSWORD:-moex123}` fallback → `${DB_PASSWORD}` без дефолта

### 1.2 Аутентификация API

**Проблема:** Все эндпоинты `/api/*` открыты, включая `/api/collector/*` (POST).

**Решение:** API-key в заголовке `X-API-Key`.

**Новые файлы:**
- `backend/auth.py` — dependency для FastAPI:
```python
import os
from fastapi import Security, HTTPException
from fastapi.security import APIKeyHeader

API_KEY = os.environ.get("API_KEY")
API_KEY_HEADER = APIKeyHeader(name="X-API-Key", auto_error=False)

async def verify_api_key(api_key: str = Security(API_KEY_HEADER)):
    if not API_KEY:
        return  # ключ не задан — auth отключена (dev mode)
    if api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid API Key")
```

**Изменения в `backend/api/routes.py`:**
- Добавить `Depends(verify_api_key)` на все эндпоинты, кроме `/health`
- Эндпоинты `/api/bonds`, `/api/filters`, `/api/history/*`, `/api/analytics/*`, `/api/aggregates`, `/api/export` — чтение, можно оставить без auth для dev/demo, но добавить опционально
- Эндпоинты `/api/collector/*` — **обязательно** с auth

**Изменения в `frontend/app.py`:**
- Читать `API_KEY` из env, передавать в заголовке `X-API-Key` при вызовах `api_get`/`api_post`

### 1.3 Исправить CORS

**Проблема:** `allow_origins=["*"]` + `allow_credentials=True` в `main.py:20-23`.

**Файл `backend/main.py`:**
```python
ALLOWED_ORIGINS = os.environ.get("ALLOWED_ORIGINS", "http://localhost:8501").split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
```

### 1.4 Закрыть порты PostgreSQL и CloudBeaver

**Файл `docker-compose.yml`:**
- PostgreSQL: убрать `"5432:5432"`, оставить только внутренний порт (сервис `api` подключается через `db:5432`)
- CloudBeaver: убрать `"8978:8978"` или оставить только для dev-окружения через профиль `docker compose --profile dev`

### 1.5 Включить XSRF-защиту Streamlit

**Файл `.streamlit/config.toml`:**
```toml
[server]
enableCORS = false
enableXsrfProtection = true
```

**Файл `docker-compose.yml` (сервис app):**
```yaml
command: streamlit run frontend/app.py --server.port 8501 --server.address 0.0.0.0 --server.headless true --server.enableXsrfProtection true --browser.gatherUsageStats false
```
Убрать `--server.enableCORS false`.

---

## ЧАСТЬ 2: ИСПРАВЛЕНИЕ БАГОВ

### 2.1 Уникальный constraint `(secid, trade_date)` теряет данные по бордам

**Проблема:** `schema.sql:75`, `tables.py:88` — unique на `(secid, trade_date)`, но одна облигация торгуется на нескольких бордах. Данные по второму борду теряются.

**Решение:**
- В Alembic миграции: `DROP INDEX IF EXISTS ix_bond_history_secid_date;` → `CREATE UNIQUE INDEX ix_bond_history_secid_date_board ON bond_history(secid, trade_date, boardid);`
- Обновить ORM: `tables.py:87-89`
```python
__table_args__ = (
    Index("ix_bond_history_secid_date_board", "secid", "trade_date", "boardid", unique=True),
)
```
- Обновить `_save_history_rows()` в `collector.py:360` — искать по `secid + trade_date + boardid`
- Обновить `search_bonds()` в `routes.py:144-148` — брать последнюю запись с учётом борда

### 2.2 reclassify_issuer_types() — rollback логика

**Проблема:** `collector.py:49-62` — `db.commit()` внутри цикла на неправильном уровне вложенности, `rollback` откатывает все изменения.

**Файл `collector.py`, функция `reclassify_issuer_types()`:**
```python
for b in bonds:
    try:
        desc = get_description(b.secid)
        desc_map = {d.get("name"): d.get("value") for d in desc}
        typename = desc_map.get("TYPENAME", "")
        new_type = _classify_issuer_by_typename(b.secid, typename)
        if new_type != b.issuer_type:
            b.issuer_type = new_type
            updated += 1
    except Exception as e:
        log.warning("Reclassify failed for %s: %s", b.secid, e)
        # НЕ делаем rollback — просто пропускаем эту облигацию
db.commit()  # Один commit после всего цикла
```

### 2.3 get_collector_status() — утечка сессии

**Проблема:** `routes.py:505-511` — ручное управление сессией через `next(get_db())`.

**Файл `backend/api/routes.py`, эндпоинт `get_collector_status()`:**
```python
@router.get("/collector/status")
def get_collector_status(db: Session = Depends(get_db)):
    from sqlalchemy import func
    hist_count = db.query(func.count(BondHistory.id)).scalar()
    # ... остальной код без ручного db.close()
```

### 2.4 Убрать мёртвые зависимости

**Файл `requirements.txt`:**
- Удалить `streamlit-aggrid>=0.3.4` (не импортируется)
- Удалить `httpx>=0.28.0` (не импортируется)

### 2.5 Убрать мёртвый код

- `moex_client.py:216-236` — `get_bondization()` и `get_aggregates()` удалить
- `collector.py:343-349` — `collect_history_for_bond()` удалить (не вызывается)
- `routes.py:183` — `from sqlalchemy import func` внутри `get_filter_options()` перенести наверх файла

---

## ЧАСТЬ 3: ПРОИЗВОДИТЕЛЬНОСТЬ

### 3.1 N+1 запросы в search_bonds()

**Проблема:** `routes.py:140-176` — для каждой облигации 2 дополнительных запроса (history + analytics). 3112 облигаций = 6000+ запросов.

**Решение — batch-запросы:**

**Файл `routes.py`, замена блока `if needs_hist_filter:` и `else:`:**
```python
# Получаем все secid из основного запроса
secids = [r.secid for r in query.order_by(BondDescription.secid).all()]

# Batch-запрос истории (последняя запись по каждой облигации)
from sqlalchemy import func
hist_map = {}
if secids:
    latest_per_bond = db.execute(text("""
        SELECT DISTINCT ON (secid) secid, yield_close, duration, close, accint, volume
        FROM bond_history
        WHERE secid = ANY(:secids)
        ORDER BY secid, trade_date DESC
    """), {"secids": secids}).fetchall()
    hist_map = {r[0]: r for r in latest_per_bond}

analytics_map = {}
if secids:
    rows = db.query(BondAnalytics).filter(BondAnalytics.secid.in_(secids)).all()
    analytics_map = {a.secid: a for a in rows}
```

### 3.2 N+1 в export

**Проблема:** `routes.py:320-326` — для каждой из 10 000 облигаций отдельный запрос истории.

**Решение:** Один batch-запрос:
```python
if from_date and till_date:
    rows = db.execute(text("""
        SELECT h.secid, h.trade_date, h.close, h.yield_close, h.duration,
               h.volume, h.coupon_percent, h.accint, h.facevalue,
               d.isin, d.shortname, d.issuer_type, d.bond_type,
               d.currencyid, d.matdate, d.rating, d.regnumber
        FROM bond_history h
        JOIN bond_descriptions d ON h.secid = d.secid
        WHERE h.trade_date >= :from_date AND h.trade_date <= :till_date
        ORDER BY h.secid, h.trade_date
    """), {"from_date": from_date, "till_date": till_date}).fetchall()
```

### 3.3 Bulk upsert истории

**Проблема:** `collector.py:352-402` — per-row SELECT + INSERT/UPDATE.

**Файл `collector.py`, замена `_save_history_rows()`:**
```python
def _save_history_rows(board: str | None, rows: list[dict]):
    if not rows:
        return
    db = SessionLocal()
    try:
        stmt = text("""
            INSERT INTO bond_history (secid, boardid, trade_date, numtrades, value, volume,
                open_price, low, high, close, legalcloseprice, waprice,
                yield_close, yield_at_wap, duration, coupon_percent, coupon_value,
                accint, facevalue, face_unit, currencyid, matdate, offerdate,
                yield_to_offer, call_option_date, call_option_yield,
                call_option_duration, put_option_date, bond_type)
            VALUES (:secid, :boardid, :trade_date, :numtrades, :value, :volume,
                :open_price, :low, :high, :close, :legalcloseprice, :waprice,
                :yield_close, :yield_at_wap, :duration, :coupon_percent, :coupon_value,
                :accint, :facevalue, :face_unit, :currencyid, :matdate, :offerdate,
                :yield_to_offer, :call_option_date, :call_option_yield,
                :call_option_duration, :put_option_date, :bond_type)
            ON CONFLICT (secid, trade_date, boardid) DO UPDATE SET
                numtrades = EXCLUDED.numtrades, value = EXCLUDED.value,
                volume = EXCLUDED.volume, close = EXCLUDED.close,
                yield_close = EXCLUDED.yield_close, duration = EXCLUDED.duration,
                accint = EXCLUDED.accint
        """)
        batch = []
        for r in rows:
            secid = r.get("SECID")
            trade_date = _parse_date(r.get("TRADEDATE"))
            if not secid or not trade_date:
                continue
            batch.append({
                "secid": secid, "boardid": board or r.get("BOARDID", ""),
                "trade_date": trade_date,
                # ... все поля
            })
        db.execute(stmt, batch)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
```

### 3.4 HTTP session reuse

**Файл `moex_client.py`:**
```python
_session = requests.Session()

def _iss_get(url: str, params: Optional[dict] = None) -> dict:
    for attempt in range(MAX_RETRIES):
        try:
            resp = _session.get(url, params=params, timeout=30)
            # ...
```

### 3.5 Пропуск неторговых дней

**Файл `collector.py`, функция `collect_history_for_board()`:**
```python
# Получаем список торговых дней с MOEX один раз
trading_dates = get_trading_dates(board)  # новая функция в moex_client
# Фильтруем только торговые дни
for current in date_range:
    if current not in trading_dates:
        continue
```

Добавить в `moex_client.py`:
```python
def get_trading_dates(board: str) -> set:
    """Возвращает множество торговых дней для борда."""
    url = f"{ISS_BASE}/history/engines/stock/markets/bonds/boards/{board}/dates.json"
    data = _iss_get(url)
    dates_data = _parse_columns(data.get("dates", {}))
    return set()
```

Альтернатива (проще): перед вызовом `get_board_history_all()` проверять, вернулся ли пустой результат, и пропускать день без логирования ошибки. Текущий код уже делает `continue` на пустом ответе (строка 321), но HTTP-запрос всё равно отправляется.

---

## ЧАСТЬ 4: АРХИТЕКТУРНЫЕ УЛУЧШЕНИЯ

### 4.1 Разбить routes.py на модули

**Текущее состояние:** `routes.py` — 522 строки, все эндпоинты в одном файле.

**Новая структура `backend/api/`:**
```
backend/api/
├── __init__.py
├── router.py          # Общий router, подключает все sub-routers
├── deps.py            # Зависимости (get_db, verify_api_key)
├── bonds.py           # /api/bonds, /api/filters, /api/history, /api/analytics
├── aggregates.py      # /api/aggregates
├── export.py          # /api/export
├── collector.py       # /api/collector/*
└── schemas.py         # Pydantic модели
```

### 4.2 Pydantic модели

**Новый файл `backend/api/schemas.py`:**
```python
from pydantic import BaseModel, Field
from datetime import date

class BondSearchParams(BaseModel):
    secid: str | None = None
    isin: str | None = None
    issuer_type: str | None = None
    bond_type: str | None = None
    listing_level: int | None = None
    currency: str | None = None
    coupon_percent_min: float | None = None
    coupon_percent_max: float | None = None
    yield_min: float | None = None
    yield_max: float | None = None
    duration_min: float | None = None
    duration_max: float | None = None
    matdate_from: date | None = None
    matdate_till: date | None = None
    rating: str | None = None
    is_qualified: bool | None = None
    hasdefault: bool | None = None
    q: str | None = None
    limit: int = Field(100, le=1000)
    offset: int = Field(0, ge=0)

class BondResponse(BaseModel):
    secid: str
    isin: str | None
    shortname: str | None
    issuer_type: str | None
    # ... все поля из _bond_to_dict

class BondSearchResponse(BaseModel):
    total: int
    offset: int
    limit: int
    results: list[BondResponse]

class CollectorStatusResponse(BaseModel):
    running: bool
    task: str | None
    started_at: str | None
    progress: str
    last_error: str | None
    db_stats: dict
```

### 4.3 Убрать циклическую зависимость routes ↔ collector

**Проблема:** `collector.py:24` импортирует `_collector_status` из `routes.py`. `routes.py:398` импортирует функции из `collector.py`.

**Решение:** Вынести `_collector_status` в отдельный модуль:

**Новый файл `backend/collector_state.py`:**
```python
import threading

collector_status = {
    "running": False,
    "task": None,
    "started_at": None,
    "progress": "",
    "last_error": None,
}
collector_lock = threading.Lock()
```

**Изменения:**
- `collector.py` → `from backend.collector_state import collector_status` (прямой импорт)
- `routes.py` → `from backend.collector_state import collector_status, collector_lock` (прямой импорт)
- Убрать lazy imports в обоих файлах

### 4.4 Добавить foreign keys

**Файл `schema.sql` (и Alembic миграция):**
```sql
ALTER TABLE bond_history
    ADD CONSTRAINT fk_history_secid
    FOREIGN KEY (secid) REFERENCES bond_descriptions(secid);

ALTER TABLE bond_analytics
    ADD CONSTRAINT fk_analytics_secid
    FOREIGN KEY (secid) REFERENCES bond_descriptions(secid);
```

### 4.5 Настроить Alembic

**Шаги:**
1. `alembic init alembic` (создаёт `alembic/` и `alembic.ini`)
2. В `alembic/env.py` — настроить `target_metadata = Base.metadata` и подключение к БД из env
3. `alembic revision --autogenerate -m "initial"` — создать миграцию на основе текущих моделей
4. `alembic upgrade head` — применить
5. В `database.py` — убрать `Base.metadata.create_all()`, заменить на:
```python
def init_db():
    if not wait_for_db():
        return False
    try:
        if os.environ.get("ENV") == "development":
            Base.metadata.create_all(bind=engine)
        log.info("Database initialized")
        return True
    except Exception as e:
        log.error("Failed to initialize database: %s", e)
        return False
```

### 4.6 Collector state — декоратор для фоновых задач

**Убрать дублирование** в `routes.py:385-496` (4 эндпоинта с одинаковым паттерном lock-check-status-background):

**Новый файл `backend/api/deps.py`:**
```python
from functools import wraps
from datetime import datetime
from backend.collector_state import collector_status, collector_lock

def collector_task(task_name: str):
    """Декоратор для эндпоинтов запуска collector задач."""
    def decorator(func):
        @wraps(func)
        def wrapper(background_tasks: BackgroundTasks, *args, **kwargs):
            with collector_lock:
                if collector_status["running"]:
                    return {"status": "busy", "message": "Another task is running",
                            "task": collector_status["task"]}
                collector_status["running"] = True
                collector_status["task"] = task_name
                collector_status["started_at"] = datetime.now().isoformat()
                collector_status["progress"] = "starting"
                collector_status["last_error"] = None

            def _run():
                try:
                    func(*args, **kwargs)
                    collector_status["progress"] = "done"
                except Exception as e:
                    collector_status["last_error"] = str(e)
                    collector_status["progress"] = "error"
                finally:
                    collector_status["running"] = False

            background_tasks.add_task(_run)
            return {"status": "started", "message": f"{task_name} started"}
        return wrapper
    return decorator
```

---

## ЧАСТЬ 5: ТЕСТИРОВАНИЕ

### 5.1 Добавить pytest + httpx

**Файл `requirements.txt` (добавить):**
```
pytest>=8.0
pytest-asyncio>=0.23
httpx>=0.28.0
```

**Новая структура тестов:**
```
tests/
├── conftest.py              # Фикстуры: test DB, test client
├── test_api_bonds.py        # Тесты /api/bonds
├── test_api_history.py      # Тесты /api/history
├── test_api_export.py       # Тесты /api/export
├── test_api_collector.py    # Тесты /api/collector/*
├── test_collector.py        # Unit-тесты collector logic
├── test_moex_client.py      # Mock-тесты MOEX API клиента
└── test_auth.py             # Тесты аутентификации
```

**Файл `tests/conftest.py`:**
```python
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.main import app
from backend.database import Base, get_db
from backend.models.tables import BondDescription

TEST_DATABASE_URL = "postgresql://moex:moex123@localhost:5432/moex_bonds_test"

engine = create_engine(TEST_DATABASE_URL)
TestingSessionLocal = sessionmaker(bind=engine)

@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)

@pytest.fixture
def db():
    session = TestingSessionLocal()
    yield session
    session.close()

@pytest.fixture
def client(db):
    def override_get_db():
        yield db
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
```

**Пример теста `tests/test_api_bonds.py`:**
```python
def test_search_bonds_empty(client):
    response = client.get("/api/bonds")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 0
    assert data["results"] == []

def test_search_bonds_with_data(client, db):
    db.add(BondDescription(secid="TEST01", shortname="Test Bond", bond_type="Exchange"))
    db.commit()
    response = client.get("/api/bonds?q=TEST")
    assert response.status_code == 200
    assert response.json()["total"] == 1

def test_collector_endpoints_require_auth(client):
    response = client.post("/api/collector/snapshot")
    assert response.status_code == 401  # без API ключа
```

### 5.2 Конфигурация pytest

**Новый файл `pyproject.toml`:**
```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
asyncio_mode = "auto"
```

---

## ЧАСТЬ 6: ИНФРАСТРУКТУРА

### 6.1 Dockerfile — multi-stage build

```dockerfile
# Stage 1: build
FROM python:3.12-slim AS builder
RUN apt-get update && apt-get install -y --no-install-recommends gcc libpq-dev && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# Stage 2: runtime
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libpq5 && rm -rf /var/lib/apt/lists/*
COPY --from=builder /install /usr/local
RUN useradd -m appuser
WORKDIR /app
COPY backend/ /app/backend/
COPY frontend/ /app/frontend/
COPY .streamlit/ /app/.streamlit/
USER appuser
```

### 6.2 Убрать schema.sql из Docker image

**Файл `.dockerignore` (добавить):**
```
schema.sql
start.sh
cloudbeaver.conf
initial-data.conf
README.md
docker-compose.yml
amvera/
tests/
```

### 6.3 Типизированный логинг

**Добавить `python-json-logger` в requirements.txt:**
```
python-json-logger>=2.0
```

**В `backend/main.py`:**
```python
import logging
from pythonjsonlogger import jsonlogger

handler = logging.StreamHandler()
handler.setFormatter(jsonlogger.JsonFormatter())
logging.basicConfig(level=logging.INFO, handlers=[handler])
```

---

## ЧАСТЬ 7: ДОПОЛНИТЕЛЬНЫЙ ФУНКЦИОНАЛ

### 7.1 Rate limiting

**Добавить `slowapi` в requirements.txt:**
```
slowapi>=0.1.9
```

**В `backend/main.py`:**
```python
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter

@app.get("/api/bonds")
@limiter.limit("30/minute")
async def search_bonds(...):
```

### 7.2 SSE для статуса collector'а

**Новый эндпоинт в `routes.py`:**
```python
from fastapi.responses import StreamingResponse
import json
import asyncio

@router.get("/collector/stream")
async def stream_collector_status():
    async def event_generator():
        while True:
            status = {**collector_status}
            yield f"data: {json.dumps(status)}\n\n"
            if not collector_status["running"]:
                break
            await asyncio.sleep(1)
    return StreamingResponse(event_generator(), media_type="text/event-stream")
```

### 7.3 Валидация диапазонов

**В Pydantic модели `BondSearchParams`:**
```python
from pydantic import model_validator

@model_validator(mode='after')
def validate_ranges(self):
    if self.yield_min is not None and self.yield_max is not None:
        if self.yield_min > self.yield_max:
            raise ValueError("yield_min must be <= yield_max")
    if self.matdate_from and self.matdate_till:
        if self.matdate_from > self.matdate_till:
            raise ValueError("matdate_from must be <= matdate_till")
    return self
```

---

## ПОРЯДОК РЕАЛИЗАЦИИ

| Этап | Описание | Файлы |
|------|----------|-------|
| **1** | Alembic миграции + Pydantic модели | `alembic/`, `backend/api/schemas.py`, `pyproject.toml` |
| **2** | Безопасность: credentials, auth, CORS | `database.py`, `frontend/app.py`, `backend/auth.py`, `main.py`, `docker-compose.yml`, `.env` |
| **3** | Архитектура: collector_state, split routes | `backend/collector_state.py`, `backend/api/` (разбиение) |
| **4** | Баги: unique constraint, rollback, мёртвый код | `tables.py`, `collector.py`, `moex_client.py`, `requirements.txt` |
| **5** | Производительность: N+1, bulk upsert, HTTP session | `routes.py`, `collector.py`, `moex_client.py` |
| **6** | Тесты | `tests/`, `pyproject.toml` |
| **7** | Инфраструктура: Dockerfile, .dockerignore, логинг | `Dockerfile`, `.dockerignore`, `backend/main.py` |
| **8** | Доп. функционал: rate limiting, SSE, валидация | `main.py`, `routes.py`, `schemas.py` |

---

## ПРИМЕРЫ .env И pyproject.toml

**`.env` (gitignored):**
```
DATABASE_URL=postgresql://moex:PASSWORD@db:5432/moex_bonds
DB_PASSWORD=PASSWORD
API_KEY=your-secret-api-key-here
ADMIN_USERNAME=admin
ADMIN_PASSWORD_HASH=$2b$12$...  # bcrypt hash
ALLOWED_ORIGINS=http://localhost:8501,http://your-domain.com
ENV=production
```

**`pyproject.toml`:**
```toml
[project]
name = "moex-bond-platform"
version = "2.1.0"
requires-python = ">=3.12"

[tool.pytest.ini_options]
testpaths = ["tests"]
asyncio_mode = "auto"
```
