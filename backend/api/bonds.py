from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import date

from backend.database import get_db
from backend.models.tables import BondDescription, BondHistory, BondAnalytics
from backend.auth import verify_api_key
from backend.api.deps import latest_history_map
from backend.limiter import limiter

router = APIRouter(prefix="/api", tags=["bonds"])


def _bond_to_dict(r: BondDescription, latest_row: tuple | None, analytics: BondAnalytics | None = None) -> dict:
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
        "yield_close": latest_row[1] if latest_row else None,
        "duration": latest_row[2] if latest_row else None,
        "close_price": latest_row[3] if latest_row else None,
        "accint": latest_row[4] if latest_row else None,
        "volume": latest_row[5] if latest_row else None,
        "effective_yield": analytics.effective_yield if analytics else None,
        "zspread_bp": analytics.zspread_bp if analytics else None,
        "gspread_bp": analytics.gspread_bp if analytics else None,
        "bei": analytics.bei if analytics else None,
        "cbr_rate": analytics.cbr_rate if analytics else None,
        "yield_to_offer_analytics": analytics.yield_to_offer if analytics else None,
    }


@router.get("/bonds")
@limiter.limit("30/minute")
def search_bonds(
    request: Request,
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
        secids = [r.secid for r in all_rows]

        hist_map = latest_history_map(db, secids)

        filtered = []
        for r in all_rows:
            h = hist_map.get(r.secid)
            y = h[1] if h else None
            d = h[2] if h else None
            if yield_min is not None and (y is None or y < yield_min):
                continue
            if yield_max is not None and (y is None or y > yield_max):
                continue
            if duration_min is not None and (d is None or d < duration_min):
                continue
            if duration_max is not None and (d is None or d > duration_max):
                continue
            filtered.append(r)

        secids_filtered = [r.secid for r in filtered]
        analytics_map = {}
        if secids_filtered:
            analytics_rows = db.query(BondAnalytics).filter(BondAnalytics.secid.in_(secids_filtered)).all()
            analytics_map = {a.secid: a for a in analytics_rows}

        total = len(filtered)
        page = filtered[offset:offset + limit]
        results = [_bond_to_dict(r, hist_map.get(r.secid), analytics_map.get(r.secid)) for r in page]
    else:
        total = query.count()
        rows = query.order_by(BondDescription.secid).offset(offset).limit(limit).all()
        secids = [r.secid for r in rows]

        hist_map = latest_history_map(db, secids)

        analytics_map = {}
        if secids:
            analytics_rows = db.query(BondAnalytics).filter(BondAnalytics.secid.in_(secids)).all()
            analytics_map = {a.secid: a for a in analytics_rows}

        results = [_bond_to_dict(r, hist_map.get(r.secid), analytics_map.get(r.secid)) for r in rows]

    return {"total": total, "offset": offset, "limit": limit, "results": results}


@router.get("/filters")
def get_filter_options(db: Session = Depends(get_db)):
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
