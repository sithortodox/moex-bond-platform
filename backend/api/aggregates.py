from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from datetime import date

from backend.database import get_db
from backend.models.tables import BondAggregate
from backend.auth import verify_api_key

router = APIRouter(prefix="/api", tags=["aggregates"])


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
