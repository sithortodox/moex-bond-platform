from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import text
from datetime import date
from io import BytesIO, StringIO
import csv
import openpyxl

from backend.database import get_db
from backend.models.tables import BondDescription, BondHistory
from backend.auth import verify_api_key
from backend.api.deps import latest_history_map
from backend.limiter import limiter

router = APIRouter(prefix="/api", tags=["export"])


@router.get("/export")
@limiter.limit("10/minute")
def export_bonds(
    request: Request,
    format: str = Query("csv"),
    secid: str | None = Query(None),
    issuer_type: str | None = Query(None),
    bond_type: str | None = Query(None),
    currency: str | None = Query(None),
    from_date: date | None = Query(None),
    till_date: date | None = Query(None),
    db: Session = Depends(get_db),
):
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

        rows_out = []
        for r in rows:
            rows_out.append({
                "secid": r[0], "isin": r[9], "shortname": r[10],
                "issuer_type": r[11], "bond_type": r[12],
                "currency": r[13], "matdate": r[14],
                "rating": r[15], "regnumber": r[16],
                "trade_date": r[1], "close": r[2],
                "yield_close": r[3], "duration": r[4],
                "volume": r[5], "coupon_percent": r[6],
                "accint": r[7], "facevalue": r[8],
            })
    else:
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
        secids = [b.secid for b in bonds]

        if from_date or till_date:
            hist_map = latest_history_map(db, secids)

            rows_out = []
            for b in bonds:
                h = hist_map.get(b.secid)
                rows_out.append({
                    "secid": b.secid, "isin": b.isin, "shortname": b.shortname,
                    "issuer_type": b.issuer_type, "bond_type": b.bond_type,
                    "currency": b.currencyid, "matdate": b.matdate,
                    "rating": b.rating, "regnumber": b.regnumber,
                    "trade_date": h[1] if h else None,
                    "close": h[3] if h else None,
                    "yield_close": h[1] if h else None,
                    "duration": h[2] if h else None,
                    "volume": h[5] if h else None,
                    "coupon_percent": b.coupon_percent,
                    "accint": h[4] if h else None,
                    "facevalue": b.facevalue,
                })
        else:
            hist_map = latest_history_map(db, secids)

            rows_out = []
            for b in bonds:
                h = hist_map.get(b.secid)
                rows_out.append({
                    "secid": b.secid, "isin": b.isin, "shortname": b.shortname,
                    "issuer_type": b.issuer_type, "bond_type": b.bond_type,
                    "currency": b.currencyid, "matdate": b.matdate,
                    "rating": b.rating, "regnumber": b.regnumber,
                    "trade_date": h[1] if h else None,
                    "close": h[3] if h else None,
                    "yield_close": h[1] if h else None,
                    "duration": h[2] if h else None,
                    "volume": h[5] if h else None,
                    "coupon_percent": b.coupon_percent,
                    "accint": h[4] if h else None,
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
