import logging
import time
from datetime import date, timedelta, datetime
from sqlalchemy import text
from backend.database import SessionLocal
from backend.services.moex_client import (
    get_board_history_all,
    get_current_snapshot,
    get_description,
    get_board_dates,
    get_tqcb_securities,
    get_marketdata_yields,
    BOARDS,
)
from backend.models.tables import BondDescription, BondHistory, BondAggregate, BondAnalytics

log = logging.getLogger("collector")

HISTORY_START = "2013-03-25"


def _update_progress(msg: str):
    from backend.collector_state import collector_status
    collector_status["progress"] = msg


def reclassify_issuer_types():
    db = SessionLocal()
    try:
        bonds = db.query(BondDescription).filter(
            BondDescription.issuer_type == "Corporate",
            (BondDescription.shortname.ilike("%Обл%"))
            | (BondDescription.shortname.ilike("%обл%"))
            | (BondDescription.shortname.ilike("%респ%"))
            | (BondDescription.shortname.ilike("%Респ%"))
            | (BondDescription.shortname.ilike("%Край%"))
            | (BondDescription.shortname.ilike("%край%"))
            | (BondDescription.shortname.ilike("%Город%"))
            | (BondDescription.shortname.ilike("%город%"))
            | (BondDescription.shortname.ilike("%Моск%"))
            | (BondDescription.secname.ilike("%муниципал%"))
            | (BondDescription.secname.ilike("%регион%"))
            | (BondDescription.secname.ilike("%област%"))
            | (BondDescription.secname.ilike("%республик%"))
        ).all()
        log.info("Reclassifying %d candidate bonds for Municipal type", len(bonds))
        updated = 0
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
        db.commit()
        log.info("Reclassified %d bonds to Municipal", updated)
    finally:
        db.close()


def collect_current_snapshot():
    log.info("Collecting current bond snapshot...")
    bonds = get_current_snapshot()
    log.info("Got %d bonds from MOEX snapshot", len(bonds))

    db = SessionLocal()
    try:
        existing = {r[0] for r in db.query(BondDescription.secid).all()}
        new_count = 0
        updated_count = 0
        for b in bonds:
            secid = b.get("SECID")
            if not secid:
                continue
            obj = BondDescription(
                secid=secid,
                isin=b.get("ISIN", ""),
                shortname=b.get("SHORTNAME", ""),
                secname=b.get("SECNAME", ""),
                boardid=b.get("PRIMARY_BOARDID", ""),
                currencyid=b.get("CURRENCYID", ""),
                facevalue=b.get("FACEVALUE"),
                face_unit=b.get("FACEUNIT", ""),
                coupon_percent=b.get("COUPONPERCENT"),
                coupon_period=b.get("COUPONLENGTH"),
                matdate=_parse_date(b.get("MATDATE")),
                offerdate=_parse_date(b.get("OFFERDATE")),
                issue_size=b.get("ISSUESIZE"),
                listing_level=b.get("LISTLEVEL"),
                bond_type=b.get("BONDTYPE", ""),
                bond_subtype=b.get("SECTYPE", ""),
                is_qualified_investors=_parse_bool(b.get("ISQUALIFIEDINVESTORS")),
                issuer_type=_classify_issuer(secid),
                updated_at=date.today(),
            )
            if secid in existing:
                db.query(BondDescription).filter_by(secid=secid).update(
                    {c.name: getattr(obj, c.name) for c in BondDescription.__table__.columns if c.name not in ("id", "issuer_type", "rating", "rating_source")}
                )
                updated_count += 1
            else:
                db.add(obj)
                new_count += 1
        db.commit()
        log.info("Snapshot done: %d new, %d updated", new_count, updated_count)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    _collect_tqcb_securities()
    _collect_analytics()


def _collect_tqcb_securities():
    log.info("Collecting TQCB securities details (NKD, lotsize, nextcoupon)...")
    try:
        rows = get_tqcb_securities()
    except Exception as e:
        log.warning("TQCB securities failed: %s", e)
        return

    db = SessionLocal()
    try:
        for r in rows:
            secid = r.get("SECID")
            if not secid:
                continue
            bond = db.query(BondDescription).filter_by(secid=secid).first()
            if bond:
                if r.get("ACCRUEDINT") is not None:
                    bond.nkd = float(r["ACCRUEDINT"])
                if r.get("NEXTCOUPON"):
                    bond.nextcoupon = _parse_date(r["NEXTCOUPON"])
                if r.get("LOTSIZE") is not None:
                    bond.lotsize = int(r["LOTSIZE"])
                if r.get("COUPONVALUE") is not None:
                    bond.coupon_value = float(r["COUPONVALUE"])
                if r.get("COUPONPERCENT") is not None and bond.coupon_percent is None:
                    bond.coupon_percent = float(r["COUPONPERCENT"])
                if r.get("COUPONPERIOD") is not None and bond.coupon_period is None:
                    bond.coupon_period = int(r["COUPONPERIOD"])
                if r.get("MATDATE") and bond.matdate is None:
                    bond.matdate = _parse_date(r["MATDATE"])
        db.commit()
        log.info("TQCB securities details updated for %d bonds", len(rows))
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _collect_analytics():
    log.info("Collecting marketdata_yields (Z-spread, G-spread, BEI, effective yield)...")
    try:
        rows = get_marketdata_yields()
    except Exception as e:
        log.warning("marketdata_yields failed: %s", e)
        return

    db = SessionLocal()
    try:
        for r in rows:
            secid = r.get("SECID")
            if not secid:
                continue
            existing = db.query(BondAnalytics).filter_by(secid=secid).first()
            data = {
                "boardid": r.get("BOARDID", ""),
                "effective_yield": r.get("EFFECTIVEYIELD"),
                "duration": r.get("DURATION"),
                "zspread_bp": r.get("ZSPREADBP"),
                "gspread_bp": r.get("GSPREADBP"),
                "bei": r.get("BEI"),
                "cbr_rate": r.get("CBR"),
                "yield_to_offer": r.get("YIELDTOOFFER"),
                "yield_last_coupon": r.get("YIELDLASTCOUPON"),
                "price": r.get("PRICE"),
                "updated_at": date.today(),
            }
            if existing:
                for k, v in data.items():
                    setattr(existing, k, v)
            else:
                data["secid"] = secid
                db.add(BondAnalytics(**data))
        db.commit()
        log.info("Analytics updated for %d bonds", len(rows))
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def enrich_descriptions(secids: list[str] | None = None, limit: int = 500):
    db = SessionLocal()
    try:
        q = db.query(BondDescription)
        if secids:
            q = q.filter(BondDescription.secid.in_(secids))
        else:
            q = q.filter(
                (BondDescription.issuer_type.is_(None))
                | (BondDescription.coupon_value.is_(None))
                | (BondDescription.regnumber.is_(None))
            ).limit(limit)
        bonds = q.all()
        log.info("Enriching %d bond descriptions", len(bonds))
        for i, b in enumerate(bonds):
            try:
                desc = get_description(b.secid)
                desc_map = {d.get("name"): d.get("value") for d in desc}
                typename = desc_map.get("TYPENAME", "")
                b.issuer_type = _classify_issuer_by_typename(b.secid, typename)
                val = desc_map.get("ISQUALIFIEDINVESTORS")
                if val is not None:
                    b.is_qualified_investors = _parse_bool(val)
                b.put_option_date = _parse_date(desc_map.get("PUTOPTIONDATE"))
                b.call_option_date = _parse_date(desc_map.get("CALLOPTIONDATE"))
                b.buyback_date = _parse_date(desc_map.get("BUYBACKDATE"))
                bond_type = desc_map.get("BOND_TYPE")
                if bond_type:
                    b.bond_type = bond_type
                bond_subtype = desc_map.get("BOND_SUBTYPE")
                if bond_subtype:
                    b.bond_subtype = bond_subtype
                coupon_value = desc_map.get("COUPONVALUE")
                if coupon_value is not None:
                    b.coupon_value = float(coupon_value)
                coupon_date = desc_map.get("COUPONDATE")
                if coupon_date:
                    b.coupon_date = _parse_date(coupon_date)
                coupon_freq = desc_map.get("COUPONFREQUENCY")
                if coupon_freq is not None:
                    b.coupon_frequency = int(coupon_freq)
                regnumber = desc_map.get("REGNUMBER")
                if regnumber:
                    b.regnumber = str(regnumber)
                issuedate = desc_map.get("ISSUEDATE")
                if issuedate:
                    b.issuedate = _parse_date(issuedate)
                emitter_id = desc_map.get("EMITTER_ID")
                if emitter_id is not None:
                    b.emitter_id = int(emitter_id)
                hasdefault = desc_map.get("HASDEFAULT")
                if hasdefault is not None:
                    b.hasdefault = _parse_bool(hasdefault)
                hastechdefault = desc_map.get("HASTECHNICALDEFAULT")
                if hastechdefault is not None:
                    b.hastechdefault = _parse_bool(hastechdefault)
                daystoredemption = desc_map.get("DAYSTOREDEMPTION")
                if daystoredemption is not None:
                    b.daystoredemption = int(daystoredemption)
                issue_size = desc_map.get("ISSUESIZE")
                if issue_size is not None and b.issue_size is None:
                    b.issue_size = int(issue_size)
                listing = desc_map.get("LISTLEVEL")
                if listing is not None and b.listing_level is None:
                    b.listing_level = int(listing)
                db.commit()
            except Exception as e:
                log.warning("Enrich failed for %s: %s", b.secid, e)
                db.rollback()
            if (i + 1) % 100 == 0:
                _update_progress(f"enriched {i + 1}/{len(bonds)}")
                log.info("Enriched %d/%d bonds", i + 1, len(bonds))
    finally:
        db.close()


def collect_history_for_board(board: str, from_date: str | None = None, till_date: str | None = None):
    if till_date is None:
        till_date = date.today().isoformat()
    if from_date is None:
        from_date = HISTORY_START

    log.info("Collecting history for board %s from %s to %s", board, from_date, till_date)

    earliest, latest = get_board_dates(board)
    if earliest:
        from_date = max(from_date, earliest)
    if latest:
        till_date = min(till_date, latest)

    db = SessionLocal()
    try:
        latest_in_db = db.execute(
            text("SELECT MAX(trade_date) FROM bond_history WHERE boardid = :board"),
            {"board": board},
        ).scalar()
        if latest_in_db:
            effective_from = (latest_in_db + timedelta(days=1)).isoformat()
            if effective_from > from_date:
                from_date = effective_from
                log.info("Resuming from %s (latest in DB: %s)", from_date, latest_in_db)
    finally:
        db.close()

    start_date = datetime.strptime(from_date, "%Y-%m-%d").date()
    end_date = datetime.strptime(till_date, "%Y-%m-%d").date()
    current = start_date
    day_count = 0

    while current <= end_date:
        ds = current.isoformat()
        _update_progress(f"board {board}: day {day_count}, date {ds}")
        try:
            rows = get_board_history_all(board, ds)
        except Exception as e:
            log.warning("Error fetching %s for %s: %s", board, ds, e)
            current += timedelta(days=1)
            continue

        if rows:
            _save_history_rows(board, rows)
            day_count += 1
            if day_count % 50 == 0:
                log.info("Board %s: %d days processed, current date: %s", board, day_count, ds)
        else:
            log.debug("Board %s: no data for %s (non-trading day)", board, ds)

        current += timedelta(days=1)

    log.info("Board %s history done: %d days", board, day_count)


def collect_history_all_boards(from_date: str | None = None):
    for board in BOARDS:
        try:
            _update_progress(f"starting board {board}")
            collect_history_for_board(board, from_date=from_date)
        except Exception as e:
            log.error("Board %s failed: %s", board, e)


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
                "numtrades": r.get("NUMTRADES"),
                "value": r.get("VALUE"),
                "volume": r.get("VOLUME"),
                "open_price": r.get("OPEN"),
                "low": r.get("LOW"),
                "high": r.get("HIGH"),
                "close": r.get("LEGALCLOSEPRICE") or r.get("CLOSE"),
                "legalcloseprice": r.get("LEGALCLOSEPRICE"),
                "waprice": r.get("WAPRICE"),
                "yield_close": r.get("YIELDCLOSE"),
                "yield_at_wap": r.get("YIELDATWAP"),
                "duration": r.get("DURATION"),
                "coupon_percent": r.get("COUPONPERCENT"),
                "coupon_value": r.get("COUPONVALUE"),
                "accint": r.get("ACCINT"),
                "facevalue": r.get("FACEVALUE"),
                "face_unit": r.get("FACEUNIT", ""),
                "currencyid": r.get("CURRENCYID", ""),
                "matdate": _parse_date(r.get("MATDATE")),
                "offerdate": _parse_date(r.get("OFFERDATE")),
                "yield_to_offer": r.get("YIELDTOOFFER"),
                "call_option_date": _parse_date(r.get("CALLOPTIONDATE")),
                "call_option_yield": r.get("CALLOPTIONYIELD"),
                "call_option_duration": r.get("CALLOPTIONDURATION"),
                "put_option_date": _parse_date(r.get("PUTOPTIONDATE")),
                "bond_type": r.get("BONDTYPE", ""),
            })
        db.execute(stmt, batch)
        db.commit()
        log.info("Saved %d history rows for board %s", len(batch), board)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def compute_aggregates():
    db = SessionLocal()
    try:
        db.execute(text("""
            INSERT INTO bond_aggregates (trade_date, boardid, total_volume, total_value, num_bonds_traded, avg_yield, avg_duration, num_trades)
            SELECT
                trade_date,
                boardid,
                SUM(COALESCE(volume, 0)),
                SUM(COALESCE(value, 0)),
                COUNT(DISTINCT secid),
                AVG(COALESCE(yield_close, 0)),
                AVG(COALESCE(duration, 0)),
                SUM(COALESCE(numtrades, 0))
            FROM bond_history
            WHERE trade_date > COALESCE((SELECT MAX(trade_date) FROM bond_aggregates), '2013-01-01')
            GROUP BY trade_date, boardid
            ON CONFLICT (trade_date, boardid) DO UPDATE SET
                total_volume = EXCLUDED.total_volume,
                total_value = EXCLUDED.total_value,
                num_bonds_traded = EXCLUDED.num_bonds_traded,
                avg_yield = EXCLUDED.avg_yield,
                avg_duration = EXCLUDED.avg_duration,
                num_trades = EXCLUDED.num_trades
        """))
        db.commit()
        log.info("Aggregates computed")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _classify_issuer(secid: str) -> str:
    if secid.startswith("SU"):
        return "OFZ"
    elif secid.startswith("XS"):
        return "Eurobond"
    elif secid.startswith("BY"):
        return "Belarus"
    else:
        return "Corporate"


def _classify_issuer_by_typename(secid: str, typename: str | None) -> str:
    if secid.startswith("SU"):
        return "OFZ"
    elif secid.startswith("XS"):
        return "Eurobond"
    elif secid.startswith("BY"):
        return "Belarus"
    elif typename and ("егиональн" in typename or "униципальн" in typename):
        return "Municipal"
    else:
        return "Corporate"


def _parse_date(val) -> date | None:
    if not val or val == "0000-00-00" or val == "-":
        return None
    try:
        if isinstance(val, date):
            return val
        return datetime.strptime(str(val)[:10], "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def _parse_bool(val) -> bool | None:
    if val is None:
        return None
    return str(val).lower() in ("1", "true", "yes")
