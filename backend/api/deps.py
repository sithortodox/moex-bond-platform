from functools import wraps
from datetime import datetime
from fastapi import BackgroundTasks, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func, text, and_

from backend.database import get_db
from backend.auth import verify_api_key
from backend.collector_state import collector_status, collector_lock


def collector_task(task_name: str):
    def decorator(func):
        @wraps(func)
        def wrapper(background_tasks: BackgroundTasks, *args, **kwargs):
            with collector_lock:
                if collector_status["running"]:
                    return {
                        "status": "busy",
                        "message": "Another task is running",
                        "task": collector_status["task"],
                    }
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


def latest_history_map(db, secids, columns=None):
    if not secids:
        return {}
    if columns is None:
        columns = ("secid", "yield_close", "duration", "close", "accint", "volume", "boardid")
    from backend.models.tables import BondHistory

    dialect = db.bind.dialect.name
    if dialect == "sqlite":
        subq = (
            db.query(BondHistory.secid, func.max(BondHistory.trade_date).label("max_date"))
            .filter(BondHistory.secid.in_(secids))
            .group_by(BondHistory.secid)
            .subquery()
        )
        hist_cols = [getattr(BondHistory, c) for c in columns]
        rows = db.query(*hist_cols).join(
            subq, and_(BondHistory.secid == subq.c.secid, BondHistory.trade_date == subq.c.max_date)
        ).all()
        return {r[0]: r for r in rows}
    else:
        col_list = ", ".join(columns)
        latest_rows = db.execute(
            text(f"""
                SELECT DISTINCT ON (secid) {col_list}
                FROM bond_history
                WHERE secid = ANY(:secids)
                ORDER BY secid, trade_date DESC
            """),
            {"secids": secids},
        ).fetchall()
        return {r[0]: r for r in latest_rows}
