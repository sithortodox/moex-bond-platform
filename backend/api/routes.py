from fastapi import APIRouter, Depends, Query, BackgroundTasks
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import text
from datetime import date, datetime
from io import BytesIO, StringIO
import threading
import csv
import openpyxl

from backend.database import get_db
from backend.models.tables import BondDescription, BondHistory, BondAggregate, BondAnalytics

router = APIRouter(prefix="/api", tags=["bonds"])

_collector_status = {
    "running": False,
    "task": None,
    "started_at": None,
    "progress": "",
    "last_error": None,
}
_collector_lock = threading.Lock()


def _bond_to_dict(r: BondDescription, latest: BondHistory | None, analytics: BondAnalytics | None = None) -> dict:
    return {
        "secid": r.secid,
        "isin": r.isin,
        "shortname": r.shortname,
        "secname": r.secname,
        "issuer_type": r.issuer_type,
        "bond_type": r.bond_type,
        "bond_subtype": r.bond_subtype,
        "listing_level": r.listing_level,
        "coupon_period": r.coupon_period,
        "coupon_percent": r.coupon_percent,
        "coupon_value": r.coupon_value,
        "coupon_date": r.coupon_date.isoformat() if r.coupon_date else None,
        "coupon_frequency": r.coupon_frequency,
        "facevalue": r.facevalue,
        "currency": r.currencyid,
        "matdate": r.matdate.isoformat() if r.matdate else None,
        "offerdate": r.offerdate.isoformat() if r.offerdate else None,
        "rating": r.rating,
        "rating_source": r.rating_source,
        "is_qualified": r.is_qualified_investors,
        "hasdefault": r.hasdefault,
        "hastechdefault": r.hastechdefault,
        "daystoredemption": r.daystoredemption,
        "regnumber": r.regnumber,
        "issuedate": r.issuedate.isoformat() if r.issuedate else None,
        "emitter_id": r.emitter_id,
        "lotsize": r.lotsize,
        "nkD": r.nkd,
        "nextcoupon": r.nextcoupon.isoformat() if r.nextcoupon else None,
        "yield_close": latest.yield_close if latest else None,
        "duration": latest.duration if latest else None,
        "close_price": latest.close if latest else None,
        "accint": latest.accint if latest else None,
        "volume": latest.volume if latest else None,
        "effective_yield": analytics.effective_yield if analytics else None,
        "zspread_bp": analytics.zspread_bp if analytics else None,
        "gspread_bp": analytics.gspread_bp if analytics else None,
        "bei": analytics.bei if analytics else None,
        "cbr_rate": analytics.cbr_rate if analytics else None,
        "yield_to_offer_analytics": analytics.yield_to_offer if analytics else None,
    }


@router.get("/bonds")
def search_bonds(
    secid: str | None = Query(None),
    isin: str | None = Query(None),
    issuer_type: str | None = Query(None),
    bond_type: str | None = Query(None),
    listing_level: int | None = Query(None),
    currency: str | None = Query(None),
    coupon_percent_min: float | None = Query(None),
    coupon_percent_max: float | None = Query(None),
    yield_min: float | None = Query(None),
    yield_max: float | None = Query(None),
    duration_min: float | None = Query(None),
    duration_max: float | None = Query(None),
    matdate_from: date | None = Query(None),
    matdate_till: date | None = Query(None),
    offerdate_from: date | None = Query(None),
    offerdate_till: date | None = Query(None),
    rating: str | None = Query(None),
    is_qualified: bool | None = Query(None),
    hasdefault: bool | None = Query(None),
    q: str | None = Query(None),
    limit: int = Query(100, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    query = db.query(BondDescription)

    if q:
        query = query.filter(
            (BondDescription.secid.ilike(f"%{q}%"))
            | (BondDescription.shortname.ilike(f"%{q}%"))
            | (BondDescription.isin.ilike(f"%{q}%"))
            | (BondDescription.secname.ilike(f"%{q}%"))
            | (BondDescription.issuer_type.ilike(f"%{q}%"))
        )
    if secid:
        query = query.filter(BondDescription.secid.ilike(f"%{secid}%"))
    if isin:
        query = query.filter(BondDescription.isin.ilike(f"%{isin}%"))
    if issuer_type:
        query = query.filter(BondDescription.issuer_type == issuer_type)
    if bond_type:
        query = query.filter(BondDescription.bond_type == bond_type)
    if listing_level is not None:
        query = query.filter(BondDescription.listing_level == listing_level)
    if currency:
        query = query.filter(BondDescription.currencyid == currency)
    if is_qualified is not None:
        query = query.filter(BondDescription.is_qualified_investors == is_qualified)
    if hasdefault is not None:
        query = query.filter(BondDescription.hasdefault == hasdefault)
    if rating:
        query = query.filter(BondDescription.rating.ilike(f"{rating}%"))
    if coupon_percent_min is not None:
        query = query.filter(BondDescription.coupon_percent >= coupon_percent_min)
    if coupon_percent_max is not None:
        query = query.filter(BondDescription.coupon_percent <= coupon_percent_max)
    if matdate_from:
        query = query.filter(BondDescription.matdate >= matdate_from)
    if matdate_till:
        query = query.filter(BondDescription.matdate <= matdate_till)
    if offerdate_from:
        query = query.filter(BondDescription.offerdate >= offerdate_from)
    if offerdate_till:
        query = query.filter(BondDescription.offerdate <= offerdate_till)

    needs_hist_filter = any(v is not None for v in [yield_min, yield_max, duration_min, duration_max])

    if needs_hist_filter:
        all_rows = query.order_by(BondDescription.secid).all()
        filtered = []
        for r in all_rows:
            latest = (
                db.query(BondHistory)
                .filter_by(secid=r.secid)
                .order_by(BondHistory.trade_date.desc())
                .first()
            )
            y = latest.yield_close if latest else None
            d = latest.duration if latest else None
            if yield_min is not None and (y is None or y < yield_min):
                continue
            if yield_max is not None and (y is None or y > yield_max):
                continue
            if duration_min is not None and (d is None or d < duration_min):
                continue
            if duration_max is not None and (d is None or d > duration_max):
                continue
            analytics = db.query(BondAnalytics).filter_by(secid=r.secid).first()
            filtered.append(_bond_to_dict(r, latest, analytics))
        total = len(filtered)
        results = filtered[offset:offset + limit]
    else:
        total = query.count()
        rows = query.order_by(BondDescription.secid).offset(offset).limit(limit).all()
        results = []
        for r in rows:
            latest = (
                db.query(BondHistory)
                .filter_by(secid=r.secid)
                .order_by(BondHistory.trade_date.desc())
                .first()
            )
            analytics = db.query(BondAnalytics).filter_by(secid=r.secid).first()
            results.append(_bond_to_dict(r, latest, analytics))

    return {"total": total, "offset": offset, "limit": limit, "results": results}


@router.get("/filters")
def get_filter_options(db: Session = Depends(get_db)):
    from sqlalchemy import func
    bond_types = [r[0] for r in db.query(BondDescription.bond_type)
                  .filter(BondDescription.bond_type.isnot(None), BondDescription.bond_type != "")
                  .distinct().order_by(BondDescription.bond_type).all()]
    issuer_types = [r[0] for r in db.query(BondDescription.issuer_type)
                   .filter(BondDescription.issuer_type.isnot(None), BondDescription.issuer_type != "")
                   .distinct().order_by(BondDescription.issuer_type).all()]
    currencies = [r[0] for r in db.query(BondDescription.currencyid)
                  .filter(BondDescription.currencyid.isnot(None), BondDescription.currencyid != "")
                  .distinct().order_by(BondDescription.currencyid).all()]
    ratings = [r[0] for r in db.query(BondDescription.rating)
               .filter(BondDescription.rating.isnot(None), BondDescription.rating != "")
               .distinct().order_by(BondDescription.rating).all()]
    return {
        "bond_types": bond_types,
        "issuer_types": issuer_types,
        "currencies": currencies,
        "ratings": ratings if ratings else ["AAA", "AA", "A", "BBB", "BB", "B", "C", "D"],
    }


@router.get("/history/{secid}")
def get_bond_history(
    secid: str,
    from_date: date = Query(None),
    till_date: date = Query(None),
    limit: int = Query(5000, le=50000),
    db: Session = Depends(get_db),
):
    query = db.query(BondHistory).filter_by(secid=secid)
    if from_date:
        query = query.filter(BondHistory.trade_date >= from_date)
    if till_date:
        query = query.filter(BondHistory.trade_date <= till_date)
    rows = query.order_by(BondHistory.trade_date).limit(limit).all()
    return {
        "secid": secid,
        "count": len(rows),
        "results": [
            {
                "trade_date": r.trade_date.isoformat(),
                "close": r.close,
                "yield_close": r.yield_close,
                "duration": r.duration,
                "volume": r.volume,
                "value": r.value,
                "numtrades": r.numtrades,
                "accint": r.accint,
                "coupon_percent": r.coupon_percent,
                "coupon_value": r.coupon_value,
                "facevalue": r.facevalue,
            }
            for r in rows
        ],
    }


@router.get("/analytics/{secid}")
def get_bond_analytics(secid: str, db: Session = Depends(get_db)):
    analytics = db.query(BondAnalytics).filter_by(secid=secid).first()
    if not analytics:
        return {"secid": secid, "analytics": None}
    return {
        "secid": secid,
        "analytics": {
            "boardid": analytics.boardid,
            "effective_yield": analytics.effective_yield,
            "duration": analytics.duration,
            "zspread_bp": analytics.zspread_bp,
            "gspread_bp": analytics.gspread_bp,
            "bei": analytics.bei,
            "cbr_rate": analytics.cbr_rate,
            "yield_to_offer": analytics.yield_to_offer,
            "yield_last_coupon": analytics.yield_last_coupon,
            "price": analytics.price,
            "updated_at": analytics.updated_at.isoformat() if analytics.updated_at else None,
        },
    }


@router.get("/aggregates")
def get_aggregates(
    boardid: str | None = Query(None),
    from_date: date | None = Query(None),
    till_date: date | None = Query(None),
    db: Session = Depends(get_db),
):
    query = db.query(BondAggregate)
    if boardid:
        query = query.filter_by(boardid=boardid)
    if from_date:
        query = query.filter(BondAggregate.trade_date >= from_date)
    if till_date:
        query = query.filter(BondAggregate.trade_date <= till_date)
    rows = query.order_by(BondAggregate.trade_date).limit(10000).all()
    return {
        "count": len(rows),
        "results": [
            {
                "trade_date": r.trade_date.isoformat(),
                "boardid": r.boardid,
                "total_volume": r.total_volume,
                "total_value": r.total_value,
                "num_bonds_traded": r.num_bonds_traded,
                "avg_yield": round(r.avg_yield, 2) if r.avg_yield else None,
                "avg_duration": round(r.avg_duration, 2) if r.avg_duration else None,
                "num_trades": r.num_trades,
            }
            for r in rows
        ],
    }


@router.get("/export")
def export_bonds(
    format: str = Query("csv"),
    secid: str | None = Query(None),
    issuer_type: str | None = Query(None),
    bond_type: str | None = Query(None),
    currency: str | None = Query(None),
    from_date: date | None = Query(None),
    till_date: date | None = Query(None),
    db: Session = Depends(get_db),
):
    query = db.query(BondDescription)
    if secid:
        query = query.filter(BondDescription.secid.ilike(f"%{secid}%"))
    if issuer_type:
        query = query.filter(BondDescription.issuer_type == issuer_type)
    if bond_type:
        query = query.filter(BondDescription.bond_type == bond_type)
    if currency:
        query = query.filter(BondDescription.currencyid == currency)

    bonds = query.order_by(BondDescription.secid).limit(10000).all()

    rows_out = []
    for b in bonds:
        hq = db.query(BondHistory).filter_by(secid=b.secid)
        if from_date:
            hq = hq.filter(BondHistory.trade_date >= from_date)
        if till_date:
            hq = hq.filter(BondHistory.trade_date <= till_date)
        history = hq.order_by(BondHistory.trade_date).all()

        if from_date and till_date:
            for h in history:
                rows_out.append({
                    "secid": b.secid, "isin": b.isin, "shortname": b.shortname,
                    "issuer_type": b.issuer_type, "bond_type": b.bond_type,
                    "currency": b.currencyid, "matdate": b.matdate,
                    "rating": b.rating, "regnumber": b.regnumber,
                    "trade_date": h.trade_date, "close": h.close,
                    "yield_close": h.yield_close, "duration": h.duration,
                    "volume": h.volume, "coupon_percent": h.coupon_percent,
                    "accint": h.accint, "facevalue": h.facevalue,
                })
        else:
            latest = history[-1] if history else None
            rows_out.append({
                "secid": b.secid, "isin": b.isin, "shortname": b.shortname,
                "issuer_type": b.issuer_type, "bond_type": b.bond_type,
                "currency": b.currencyid, "matdate": b.matdate,
                "rating": b.rating, "regnumber": b.regnumber,
                "trade_date": latest.trade_date if latest else None,
                "close": latest.close if latest else None,
                "yield_close": latest.yield_close if latest else None,
                "duration": latest.duration if latest else None,
                "volume": latest.volume if latest else None,
                "coupon_percent": b.coupon_percent,
                "accint": latest.accint if latest else None,
                "facevalue": b.facevalue,
            })

    if format == "xlsx":
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Bonds"
        if rows_out:
            ws.append(list(rows_out[0].keys()))
            for r in rows_out:
                ws.append(list(r.values()))
        buf = BytesIO()
        wb.save(buf)
        buf.seek(0)
        return StreamingResponse(
            buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=bonds_export.xlsx"},
        )
    else:
        buf = StringIO()
        fieldnames = list(rows_out[0].keys()) if rows_out else ["secid"]
        writer = csv.DictWriter(buf, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows_out)
        csv_bytes = buf.getvalue().encode("utf-8")
        return StreamingResponse(
            iter([csv_bytes]), media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=bonds_export.csv"},
        )


@router.post("/collector/snapshot")
def trigger_snapshot(background_tasks: BackgroundTasks):
    with _collector_lock:
        if _collector_status["running"]:
            return {"status": "busy", "message": "Another task is running", "task": _collector_status["task"]}
        _collector_status["running"] = True
        _collector_status["task"] = "snapshot"
        _collector_status["started_at"] = datetime.now().isoformat()
        _collector_status["progress"] = "starting"
        _collector_status["last_error"] = None

    def _run():
        try:
            from backend.services.collector import collect_current_snapshot
            _collector_status["progress"] = "collecting snapshot"
            collect_current_snapshot()
            _collector_status["progress"] = "done"
        except Exception as e:
            _collector_status["last_error"] = str(e)
            _collector_status["progress"] = "error"
        finally:
            _collector_status["running"] = False

    background_tasks.add_task(_run)
    return {"status": "started", "message": "Snapshot collection started in background"}


@router.post("/collector/history")
def trigger_history(background_tasks: BackgroundTasks, board: str | None = None, from_date: str | None = None):
    with _collector_lock:
        if _collector_status["running"]:
            return {"status": "busy", "message": "Another task is running", "task": _collector_status["task"]}
        _collector_status["running"] = True
        _collector_status["task"] = f"history:{board or 'all'}"
        _collector_status["started_at"] = datetime.now().isoformat()
        _collector_status["progress"] = "starting"
        _collector_status["last_error"] = None

    def _run():
        try:
            from backend.services.collector import collect_history_all_boards, collect_history_for_board
            if board:
                _collector_status["progress"] = f"collecting history for board {board}"
                collect_history_for_board(board, from_date=from_date)
            else:
                _collector_status["progress"] = "collecting history for all boards"
                collect_history_all_boards(from_date=from_date)
            _collector_status["progress"] = "done"
        except Exception as e:
            _collector_status["last_error"] = str(e)
            _collector_status["progress"] = "error"
        finally:
            _collector_status["running"] = False

    background_tasks.add_task(_run)
    return {"status": "started", "message": f"History collection started for {board or 'all boards'}"}


@router.post("/collector/aggregates")
def trigger_aggregates(background_tasks: BackgroundTasks):
    with _collector_lock:
        if _collector_status["running"]:
            return {"status": "busy", "message": "Another task is running", "task": _collector_status["task"]}
        _collector_status["running"] = True
        _collector_status["task"] = "aggregates"
        _collector_status["started_at"] = datetime.now().isoformat()
        _collector_status["progress"] = "starting"
        _collector_status["last_error"] = None

    def _run():
        try:
            from backend.services.collector import compute_aggregates
            _collector_status["progress"] = "computing aggregates"
            compute_aggregates()
            _collector_status["progress"] = "done"
        except Exception as e:
            _collector_status["last_error"] = str(e)
            _collector_status["progress"] = "error"
        finally:
            _collector_status["running"] = False

    background_tasks.add_task(_run)
    return {"status": "started", "message": "Aggregates computation started in background"}


@router.post("/collector/enrich")
def trigger_enrich(background_tasks: BackgroundTasks, limit: int = 500):
    with _collector_lock:
        if _collector_status["running"]:
            return {"status": "busy", "message": "Another task is running", "task": _collector_status["task"]}
        _collector_status["running"] = True
        _collector_status["task"] = "enrich"
        _collector_status["started_at"] = datetime.now().isoformat()
        _collector_status["progress"] = "starting"
        _collector_status["last_error"] = None

    def _run():
        try:
            from backend.services.collector import enrich_descriptions, reclassify_issuer_types
            _collector_status["progress"] = f"enriching up to {limit} bonds"
            enrich_descriptions(limit=limit)
            _collector_status["progress"] = "reclassifying issuer types"
            reclassify_issuer_types()
            _collector_status["progress"] = "done"
        except Exception as e:
            _collector_status["last_error"] = str(e)
            _collector_status["progress"] = "error"
        finally:
            _collector_status["running"] = False

    background_tasks.add_task(_run)
    return {"status": "started", "message": f"Enrichment started for {limit} bonds (includes reclassification)"}





@router.get("/collector/status")
def get_collector_status():
    from sqlalchemy import func
    db = next(get_db())
    hist_count = db.query(func.count(BondHistory.id)).scalar()
    hist_dates = db.query(func.min(BondHistory.trade_date), func.max(BondHistory.trade_date)).first()
    desc_count = db.query(func.count(BondDescription.id)).scalar()
    agg_count = db.query(func.count(BondAggregate.id)).scalar()
    analytics_count = db.query(func.count(BondAnalytics.id)).scalar()
    db.close()
    return {
        **_collector_status,
        "db_stats": {
            "bonds": desc_count,
            "history_rows": hist_count,
            "history_from": hist_dates[0].isoformat() if hist_dates and hist_dates[0] else None,
            "history_till": hist_dates[1].isoformat() if hist_dates and hist_dates[1] else None,
            "aggregates_rows": agg_count,
            "analytics_rows": analytics_count,
        },
    }
