from fastapi import APIRouter, Depends, Query, BackgroundTasks, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import date, datetime
import asyncio
import json

from backend.database import get_db
from backend.models.tables import BondDescription, BondHistory, BondAggregate, BondAnalytics
from backend.auth import verify_api_key
from backend.collector_state import collector_status, collector_lock
from backend.api.deps import collector_task
from backend.limiter import limiter

router = APIRouter(prefix="/api/collector", tags=["collector"])


@router.post("/snapshot")
@limiter.limit("5/minute")
async def trigger_snapshot(request: Request, background_tasks: BackgroundTasks, _=Depends(verify_api_key)):
    @collector_task("snapshot")
    def _task():
        from backend.services.collector import collect_current_snapshot
        collector_status["progress"] = "collecting snapshot"
        collect_current_snapshot()

    return _task(background_tasks)


@router.post("/history")
@limiter.limit("5/minute")
async def trigger_history(
    request: Request,
    background_tasks: BackgroundTasks,
    board: str | None = None,
    from_date: str | None = None,
    _=Depends(verify_api_key),
):
    task_name = f"history:{board or 'all'}"

    @collector_task(task_name)
    def _task():
        from backend.services.collector import collect_history_all_boards, collect_history_for_board
        if board:
            collector_status["progress"] = f"collecting history for board {board}"
            collect_history_for_board(board, from_date=from_date)
        else:
            collector_status["progress"] = "collecting history for all boards"
            collect_history_all_boards(from_date=from_date)

    return _task(background_tasks)


@router.post("/aggregates")
@limiter.limit("5/minute")
async def trigger_aggregates(request: Request, background_tasks: BackgroundTasks, _=Depends(verify_api_key)):
    @collector_task("aggregates")
    def _task():
        from backend.services.collector import compute_aggregates
        collector_status["progress"] = "computing aggregates"
        compute_aggregates()

    return _task(background_tasks)


@router.post("/enrich")
@limiter.limit("5/minute")
async def trigger_enrich(request: Request, background_tasks: BackgroundTasks, limit: int = 500, _=Depends(verify_api_key)):
    @collector_task("enrich")
    def _task():
        from backend.services.collector import enrich_descriptions, reclassify_issuer_types
        collector_status["progress"] = f"enriching up to {limit} bonds"
        enrich_descriptions(limit=limit)
        collector_status["progress"] = "reclassifying issuer types"
        reclassify_issuer_types()

    return _task(background_tasks)


@router.get("/status")
def get_collector_status(db: Session = Depends(get_db)):
    hist_count = db.query(func.count(BondHistory.id)).scalar()
    hist_dates = db.query(func.min(BondHistory.trade_date), func.max(BondHistory.trade_date)).first()
    desc_count = db.query(func.count(BondDescription.id)).scalar()
    agg_count = db.query(func.count(BondAggregate.id)).scalar()
    analytics_count = db.query(func.count(BondAnalytics.id)).scalar()
    return {
        **collector_status,
        "db_stats": {
            "bonds": desc_count,
            "history_rows": hist_count,
            "history_from": hist_dates[0].isoformat() if hist_dates and hist_dates[0] else None,
            "history_till": hist_dates[1].isoformat() if hist_dates and hist_dates[1] else None,
            "aggregates_rows": agg_count,
            "analytics_rows": analytics_count,
        },
    }


@router.get("/stream")
async def stream_collector_status():
    async def event_generator():
        while True:
            status = {**collector_status}
            yield f"data: {json.dumps(status)}\n\n"
            if not collector_status["running"]:
                break
            await asyncio.sleep(1)
    return StreamingResponse(event_generator(), media_type="text/event-stream")
