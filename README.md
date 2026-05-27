# MOEX Bond Platform v2

Поиск, анализ и выгрузка исторических данных по облигациям Московской биржи. FastAPI + Streamlit + PostgreSQL.

## Возможности

- **Поиск облигаций** — фильтры по типу эмитента (OFZ/Corporate/Municipal), виду облигации, валюте, YTM, дюрации, купону, рейтингу, дате погашения, оферте
- **Исторические данные** — загрузка торговых данных с 2013 года через ISS API с пагинацией
- **Агрегированные итоги** — средняя доходность, объём, количество облигаций в торговле по бордам и дням
- **Визуализация** — графики доходности, цены, объёма по облигации (Plotly)
- **Выгрузка** — экспорт в CSV и XLSX с фильтрами и периодами
- **Локальная БД** — PostgreSQL, данные загружаются один раз и хранятся локально

## Архитектура

```
┌─────────────────────────────────────────────────┐
│  FastAPI Backend (:8000)                        │
│  /api/bonds      — поиск + фильтры              │
│  /api/history    — исторические данные           │
│  /api/aggregates — итоги торгов                  │
│  /api/export     — CSV/XLS выгрузка              │
│  /api/collector  — управление загрузкой данных   │
└────────────┬────────────────────────────────────┘
             │ PostgreSQL
             │ (bond_descriptions, bond_history, bond_aggregates)
┌────────────┴────────────────────────────────────┐
│  Streamlit Frontend (:8501)                      │
│  Поиск | История | Итоги | Выгрузка | Управление│
└─────────────────────────────────────────────────┘
```

## Структура проекта

```
moex-bond-platform/
├── backend/
│   ├── main.py                  # FastAPI app
│   ├── database.py              # SQLAlchemy подключение
│   ├── api/
│   │   └── routes.py            # REST API endpoints
│   ├── models/
│   │   └── tables.py            # ORM модели (BondDescription, BondHistory, BondAggregate)
│   └── services/
│       ├── moex_client.py       # ISS API клиент с пагинацией и retry
│       ├── collector.py         # Сбор данных: snapshot, history, aggregates, enrich
│       └── collector_runner.py  # CLI runner для фонового сбора
├── frontend/
│   └── app.py                   # Streamlit UI
├── schema.sql                   # Схема PostgreSQL
├── requirements.txt
├── Dockerfile
├── docker-compose.yml           # db + api + app + collector
├── start.sh                     # Локальный запуск (без Docker)
└── README.md
```

## Быстрый старт

### Вариант 1: Docker Compose (рекомендуется)

```bash
git clone https://github.com/sithortodox/moex-bond-platform.git
cd moex-bond-platform
docker compose up -d
```

Сервисы:
- **API**: http://localhost:8000/docs (Swagger)
- **Streamlit**: http://localhost:8501
- **PostgreSQL**: localhost:5432

### Вариант 2: Amvera (облако)

1. Создать проект в [Amvera](https://amvera.ru), подключить GitHub-репозиторий
2. Создать managed PostgreSQL в Amvera (отдельный сервис)
3. В настройках приложения Amvera задать переменные:
   - `DATABASE_URL` = `postgresql://<user>:<pass>@amvera-<user>-cnpg-<project>-rw:5432/<dbname>` (секрет)
   - `API_URL` = `http://127.0.0.1:8000`
4. Привязать бесплатное доменное имя Amvera (или своё)
5. При push в GitHub Amvera автоматически соберёт и задеплоит

Архитектура на Amvera: один контейнер (FastAPI:8000 + Streamlit:8501 + nginx:80), PostgreSQL — отдельный managed-сервис.

### Вариант 3: Локальный запуск

**Требования:** Python 3.12+, PostgreSQL 16+

```bash
# 1. Клонировать
git clone https://github.com/sithortodox/moex-bond-platform.git
cd moex-bond-platform

# 2. Создать venv и установить зависимости
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 3. Создать базу данных
sudo -u postgres psql -c "CREATE USER moex WITH PASSWORD 'moex123';"
sudo -u postgres psql -c "CREATE DATABASE moex_bonds OWNER moex;"

# 4. Применить схему
PGPASSWORD=moex123 psql -h localhost -U moex -d moex_bonds -f schema.sql

# 5. Запустить
bash start.sh
```

Или через systemd (автозапуск):

```bash
# Скопировать unit-файлы (предварительно отредактировать пути)
mkdir -p ~/.config/systemd/user/
cp contrib/moex-api.service ~/.config/systemd/user/
cp contrib/moex-streamlit.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now moex-api moex-streamlit
```

## Загрузка данных

При первом запуске база пуста. Данные загружаются через веб-интерфейс (вкладка "⚙️ Управление") или через API:

```bash
# Текущий снепшот облигаций (~3112 штук, ~2 мин)
curl -X POST http://localhost:8000/api/collector/snapshot

# Исторические данные (с 2013, часов/дней в зависимости от борда)
curl -X POST "http://localhost:8000/api/collector/history?board=TQOB&from_date=2013-03-25"
curl -X POST "http://localhost:8000/api/collector/history?board=TQCB&from_date=2013-03-25"

# Вычислить агрегаты
curl -X POST http://localhost:8000/api/collector/aggregates

# Обогатить описания (тип эмитента, оферты и т.д.)
curl -X POST "http://localhost:8000/api/collector/enrich?limit=100"

# Проверить статус загрузки
curl http://localhost:8000/api/collector/status
```

Все задачи выполняются в фоне — API отвечает мгновенно, статус можно проверить через `/api/collector/status`.

## Борды (торговые площадки)

| Board | Описание |
|-------|----------|
| TQOB | ОФЗ (государственные облигации) |
| TQCB | Корпоративные облигации |
| TQRD | Облигации D |
| TQOD | Облигации (USD) |
| TQOE | Облигации (EUR) |
| TQOY | Облигации (CNY) |

## API Endpoints

| Endpoint | Метод | Описание |
|----------|-------|----------|
| `/health` | GET | Health check |
| `/api/bonds` | GET | Поиск облигаций с фильтрами |
| `/api/history/{secid}` | GET | История по облигации (from/till) |
| `/api/aggregates` | GET | Агрегированные итоги торгов |
| `/api/export` | GET | Выгрузка CSV/XLSX |
| `/api/collector/snapshot` | POST | Загрузить текущий снепшот |
| `/api/collector/history` | POST | Загрузить исторические данные |
| `/api/collector/aggregates` | POST | Вычислить агрегаты |
| `/api/collector/enrich` | POST | Обогатить описания |
| `/api/collector/status` | GET | Статус текущей задачи + статистика БД |

### Параметры фильтров `/api/bonds`

| Параметр | Тип | Описание |
|----------|-----|----------|
| `q` | string | Поиск по SECID/названию/ISIN |
| `issuer_type` | string | OFZ, Corporate, Municipal, Eurobond, Belarus |
| `bond_type` | string | Вид облигации |
| `currency` | string | SUR, USD, EUR, CNY |
| `listing_level` | int | Уровень листинга (1-3) |
| `yield_min/yield_max` | float | Фильтр по YTM % |
| `duration_min/duration_max` | float | Фильтр по дюрации |
| `coupon_percent_min/max` | float | Фильтр по купону % |
| `matdate_from/matdate_till` | date | Фильтр по дате погашения |
| `offerdate_from/offerdate_till` | date | Фильтр по дате оферты |
| `is_qualified` | bool | Только для квалифицированных инвесторов |
| `limit` | int | Максимум записей (до 1000) |
| `offset` | int | Смещение для пагинации |

## Переменные окружения

| Переменная | По умолчанию | Описание |
|---|---|---|
| `DATABASE_URL` | `postgresql://moex:${DB_PASSWORD:-moex123}@localhost:5432/moex_bonds` | Подключение к PostgreSQL |
| `API_URL` | `http://localhost:8000` | URL FastAPI (для Streamlit) |
| `DB_PASSWORD` | `moex123` | Пароль PostgreSQL |

## Схема базы данных

**`bond_descriptions`** — текущие параметры облигаций (3112 записей):
- secid, isin, shortname, secname, boardid
- issuer_type (OFZ/Corporate/Municipal/Eurobond/Belarus)
- bond_type, coupon_period, coupon_percent, facevalue
- matdate, offerdate, call/put option dates
- currencyid, listing_level, is_qualified_investors
- rating, credit_quality, issuer_quality

**`bond_history`** — исторические торговые данные (~100K+ строк):
- secid, boardid, trade_date
- open, high, low, close, legalcloseprice, waprice
- yield_close, yield_at_wap, duration
- volume, value, numtrades
- coupon_percent, coupon_value, accint, facevalue
- matdate, offerdate, yield_to_offer
- call/put option dates, bond_type

**`bond_aggregates`** — агрегированные итоги по дням/бордам:
- trade_date, boardid
- total_volume, total_value, num_bonds_traded
- avg_yield, avg_duration, num_trades

## Nginx reverse proxy

```nginx
server {
    listen 80;
    server_name your-domain.com;
    client_max_body_size 200M;

    location /api/ {
        proxy_pass http://127.0.0.1:8001/api/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_read_timeout 300;
    }

    location /health {
        proxy_pass http://127.0.0.1:8001/health;
    }

    location / {
        proxy_pass http://127.0.0.1:8501;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 86400;
        proxy_buffering off;
    }
}
```

## Обновление

```bash
cd moex-bond-platform
git pull
pip install -r requirements.txt
# Перезапустить сервисы
systemctl --user restart moex-api moex-streamlit
# Или через Docker
docker compose up -d --build
```

## Источники данных

- [MOEX ISS API](https://www.moex.com/a2193) — Informational & Statistical Server
- [empenoso/moex-bond-search-and-analysis](https://github.com/empenoso/moex-bond-search-and-analysis) — логика отбора и endpoints
- [mbk-dev/moex](https://github.com/mbk-dev/moex) — ISS клиент с пагинацией (вдохновение)

## Лицензия

Apache-2.0
