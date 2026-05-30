import requests
import time
import logging
from typing import Optional

log = logging.getLogger("moex_client")

BOARDS = {
    "TQOB": "T+ Gov Bonds (OFZ)",
    "TQCB": "T+ Corporate Bonds",
    "TQRD": "T+ Bonds D",
    "TQOD": "T+ Bonds (USD)",
    "TQOE": "T+ Bonds (EUR)",
    "TQOY": "T+ Bonds (CNY)",
}

BOARD_GROUPS = [58, 193, 105, 77, 207, 167, 245]

ISS_BASE = "https://iss.moex.com/iss"

RATE_LIMIT_DELAY = 0.3
MAX_RETRIES = 3
RETRY_BACKOFF = 5


def _iss_get(url: str, params: Optional[dict] = None) -> dict:
    for attempt in range(MAX_RETRIES):
        try:
            resp = requests.get(url, params=params, timeout=30)
            resp.raise_for_status()
            data = resp.json()
            time.sleep(RATE_LIMIT_DELAY)
            return data
        except (requests.ConnectionError, requests.Timeout, requests.exceptions.SSLError) as e:
            if attempt < MAX_RETRIES - 1:
                wait = RETRY_BACKOFF * (attempt + 1)
                log.warning("ISS request failed (attempt %d/%d): %s, retrying in %ds", attempt + 1, MAX_RETRIES, e, wait)
                time.sleep(wait)
            else:
                raise


def _parse_columns(section: dict) -> list[dict]:
    columns = section.get("columns", [])
    rows = section.get("data", [])
    return [dict(zip(columns, row)) for row in rows]


def _iss_get_paginated(url: str, section: str, params: Optional[dict] = None, pagesize: int = 100) -> list[dict]:
    all_rows = []
    start = 0
    while True:
        p = {**(params or {}), "start": start}
        data = _iss_get(url, p)
        rows = _parse_columns(data.get(section, {}))
        if not rows:
            break
        all_rows.extend(rows)
        raw_cursor = data.get(section, {}).get("cursor")
        if raw_cursor and len(raw_cursor) >= 3:
            total = raw_cursor[1]
            ps = raw_cursor[2]
            if start + ps >= total:
                break
            start += ps
        else:
            if len(rows) < pagesize:
                break
            start += pagesize
    return all_rows


def get_board_history(board: str, date: str, start: int = 0) -> tuple[list[dict], dict]:
    url = f"{ISS_BASE}/history/engines/stock/markets/bonds/boards/{board}/securities.json"
    params = {"date": date, "start": start}
    data = _iss_get(url, params)
    history = _parse_columns(data.get("history", {}))
    raw_cursor = data.get("history", {}).get("cursor")
    if raw_cursor and len(raw_cursor) >= 3:
        cursor_info = {
            "index": raw_cursor[0],
            "total": raw_cursor[1],
            "pagesize": raw_cursor[2],
        }
    else:
        cursor_info = {
            "index": start,
            "total": -1,
            "pagesize": 100,
        }
    return history, cursor_info


def get_board_history_all(board: str, date: str) -> list[dict]:
    all_rows = []
    start = 0
    while True:
        rows, cursor = get_board_history(board, date, start)
        if not rows:
            break
        all_rows.extend(rows)
        if cursor["total"] >= 0:
            if cursor["index"] + cursor["pagesize"] >= cursor["total"]:
                break
            start = cursor["index"] + cursor["pagesize"]
        else:
            if len(rows) < cursor["pagesize"]:
                break
            start += cursor["pagesize"]
    return all_rows


def get_security_history(secid: str, from_date: str, till_date: str, start: int = 0) -> tuple[list[dict], dict]:
    url = f"{ISS_BASE}/history/engines/stock/markets/bonds/securities/{secid}.json"
    params = {"from": from_date, "till": till_date, "start": start}
    data = _iss_get(url, params)
    history = _parse_columns(data.get("history", {}))
    raw_cursor = data.get("history", {}).get("cursor")
    if raw_cursor and len(raw_cursor) >= 3:
        cursor_info = {
            "index": raw_cursor[0],
            "total": raw_cursor[1],
            "pagesize": raw_cursor[2],
        }
    else:
        cursor_info = {
            "index": start,
            "total": -1,
            "pagesize": 100,
        }
    return history, cursor_info


def get_security_history_all(secid: str, from_date: str, till_date: str) -> list[dict]:
    all_rows = []
    start = 0
    while True:
        rows, cursor = get_security_history(secid, from_date, till_date, start)
        if not rows:
            break
        all_rows.extend(rows)
        if cursor["total"] >= 0:
            if cursor["index"] + cursor["pagesize"] >= cursor["total"]:
                break
            start = cursor["index"] + cursor["pagesize"]
        else:
            if len(rows) < cursor["pagesize"]:
                break
            start += cursor["pagesize"]
    return all_rows


def get_board_dates(board: str) -> tuple[Optional[str], Optional[str]]:
    url = f"{ISS_BASE}/history/engines/stock/markets/bonds/boards/{board}/dates.json"
    data = _iss_get(url)
    dates = _parse_columns(data.get("dates", {}))
    if dates:
        return dates[0].get("from"), dates[0].get("till")
    return None, None


def get_security_dates(secid: str) -> tuple[Optional[str], Optional[str]]:
    url = f"{ISS_BASE}/history/engines/stock/markets/bonds/securities/{secid}/dates.json"
    data = _iss_get(url)
    dates = _parse_columns(data.get("dates", {}))
    if dates:
        return dates[0].get("from"), dates[0].get("till")
    return None, None


def get_securities(board_group: int = 58) -> list[dict]:
    url = f"{ISS_BASE}/engines/stock/markets/bonds/boardgroups/{board_group}/securities.json"
    data = _iss_get(url)
    securities = _parse_columns(data.get("securities", {}))
    marketdata = _parse_columns(data.get("marketdata", {}))
    market_by_secid = {m.get("SECID"): m for m in marketdata}
    result = []
    for s in securities:
        secid = s.get("SECID")
        if secid and secid in market_by_secid:
            merged = {**s, **market_by_secid[secid]}
            result.append(merged)
    return result


def get_tqcb_securities() -> list[dict]:
    url = f"{ISS_BASE}/engines/stock/markets/bonds/boards/TQCB/securities.json"
    return _iss_get_paginated(url, "securities")


def get_marketdata_yields() -> list[dict]:
    url = f"{ISS_BASE}/engines/stock/markets/bonds/boards/TQCB/securities.json"
    all_rows = []
    start = 0
    while True:
        params = {"start": start, "iss.meta": "off"}
        data = _iss_get(url, params)
        yields_data = _parse_columns(data.get("marketdata_yields", {}))
        if not yields_data:
            break
        all_rows.extend(yields_data)
        raw_cursor = data.get("marketdata_yields", {}).get("cursor")
        if raw_cursor and len(raw_cursor) >= 3:
            total = raw_cursor[1]
            ps = raw_cursor[2]
            if start + ps >= total:
                break
            start += ps
        else:
            if len(yields_data) < 100:
                break
            start += 100
    return all_rows


def get_bondization(secid: str) -> dict:
    url = f"{ISS_BASE}/statistics/engines/stock/markets/bonds/bondization/{secid}.json"
    data = _iss_get(url)
    coupons = _parse_columns(data.get("coupons", {}))
    amortizations = _parse_columns(data.get("amortizations", {}))
    return {"coupons": coupons, "amortizations": amortizations}


def get_description(secid: str) -> list[dict]:
    url = f"{ISS_BASE}/securities/{secid}.json"
    data = _iss_get(url)
    return _parse_columns(data.get("description", {}))


def get_aggregates(boardid: str = "TQCB", date: Optional[str] = None) -> list[dict]:
    url = f"{ISS_BASE}/statistics/engines/stock/markets/bonds/aggregates.json"
    params = {"boardid": boardid}
    if date:
        params["date"] = date
    data = _iss_get(url, params)
    return _parse_columns(data.get("aggregates", {}))


def get_current_snapshot() -> list[dict]:
    all_bonds = []
    for bg in BOARD_GROUPS:
        try:
            bonds = get_securities(bg)
            all_bonds.extend(bonds)
        except Exception as e:
            log.warning("Board group %s error: %s", bg, e)
    seen = set()
    unique = []
    for b in all_bonds:
        sid = b.get("SECID")
        if sid and sid not in seen:
            seen.add(sid)
            unique.append(b)
    return unique
