# ТЕХНИЧЕСКОЕ ЗАДАНИЕ v2
## MOEX Bond Platform v2.1.0 — Исправления после рефакторинга

**Дата:** 30 мая 2026
**Контекст:** Анализ изменений после коммита `4a86487` ("Full refactoring per TZ")
**Объём:** 4 исправления

---

## ИСПРАВЛЕНИЕ 1: Удалить мёртвый код routes.py

**Проблема:** Старый монолитный файл `backend/api/routes.py` (522 строки) не удалён после рефакторинга. Новый `router.py` импортирует из `bonds.py`, `aggregates.py`, `export.py`, `collector_routes.py`. Старый `routes.py` содержит неиспользуемые `_collector_status`, `_collector_lock`, все старые эндпоинты.

**Решение:** Удалить `backend/api/routes.py`.

**Проверка:** Убедиться, что `backend/api/router.py` нигде не импортирует из `routes.py`.

**Файл:** `backend/api/routes.py` — удалить

---

## ИСПРАВЛЕНИЕ 2: Синхронизировать schema.sql с Alembic

**Проблема:** `schema.sql:75` определяет `UNIQUE(secid, trade_date)`, а ORM модель `tables.py:87-89` и Alembic миграция используют `UNIQUE(secid, trade_date, boardid)`. Docker Compose монтирует `schema.sql` как init-скрипт БД (`./schema.sql:/docker-entrypoint-initdb.d/01-schema.sql`). При новой развёртывании БД создаётся со старым constraint, а миграция пытается его изменить — потенциальный конфликт.

**Решение:**

В `schema.sql` изменить строку 75:
```sql
-- Было:
UNIQUE(secid, trade_date)

-- Стало:
UNIQUE(secid, trade_date, boardid)
```

Убрать дублирование: `bond_analytics` таблица определена и в `schema.sql` (строки 96-110), и в Alembic миграции. Оставить только `schema.sql` для init, миграцию — для изменений схемы.

**Файлы:** `schema.sql:75`, `alembic/versions/6b1b4dad4f79_initial.py`

---

## ИСПРАВЛЕНИЕ 3: Убрать захардкоженный IP CloudBeaver

**Проблема:** В `docker-compose.yml:42` захардкожен внешний IP-адрес:
```yaml
CLOUDBEAVER_URL: http://81.90.31.242:8978
```
При смене сервера или IP нужно пересобирать образ.

**Решение:** Заменить на переменную окружения:
```yaml
CLOUDBEAVER_URL: ${CLOUDBEAVER_URL:-http://localhost:8978}
```

Добавить в `.env.example`:
```
CLOUDBEAVER_URL=http://localhost:8978
```

**Файл:** `docker-compose.yml:42`, `.env.example`

---

## ИСПРАВЛЕНИЕ 4: Убрать избыточный индекс

**Проблема:** В `tables.py:114` у `BondAnalytics.secid` одновременно заданы `unique=True` и `index=True`. Unique constraint автоматически создаёт индекс, явный `index=True` избыточен.

**Решение:**
```python
# Было:
secid = Column(String(32), unique=True, nullable=False, index=True)

# Стало:
secid = Column(String(32), unique=True, nullable=False)
```

**Файл:** `backend/models/tables.py:114`

---

## ПОРЯДОК

| # | Исправление | Сложность | Риск |
|---|-------------|-----------|------|
| 1 | Удалить `routes.py` | Trivial | Низкий — если никто не импортирует |
| 2 | Синхронизировать `schema.sql` | Low | Средний — влияет на новые развёртывания |
| 3 | CloudBeaver URL → env | Trivial | Низкий |
| 4 | Убрать `index=True` | Trivial | Низкий |

**Общий объём:** ~10 строк изменений.
