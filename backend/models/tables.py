from datetime import date
from sqlalchemy import (
    Column, Integer, String, Float, Date, Boolean, BigInteger, Index,
)
from backend.database import Base


class BondDescription(Base):
    __tablename__ = "bond_descriptions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    secid = Column(String(32), unique=True, nullable=False, index=True)
    isin = Column(String(12), index=True)
    shortname = Column(String(255))
    secname = Column(String(512))
    boardid = Column(String(16))
    bond_type = Column(String(64))
    bond_subtype = Column(String(64))
    listing_level = Column(Integer)
    coupon_period = Column(Integer)
    coupon_percent = Column(Float)
    coupon_value = Column(Float)
    coupon_date = Column(Date)
    coupon_frequency = Column(Integer)
    facevalue = Column(Float)
    face_unit = Column(String(8))
    currencyid = Column(String(8))
    matdate = Column(Date)
    offerdate = Column(Date)
    call_option_date = Column(Date)
    put_option_date = Column(Date)
    buyback_date = Column(Date)
    issue_size = Column(BigInteger)
    is_qualified_investors = Column(Boolean)
    issuer_type = Column(String(32))
    rating = Column(String(16))
    rating_source = Column(String(32))
    credit_quality = Column(String(32))
    issuer_quality = Column(String(32))
    complexity = Column(String(32))
    regnumber = Column(String(32))
    issuedate = Column(Date)
    emitter_id = Column(Integer)
    hasdefault = Column(Boolean)
    hastechdefault = Column(Boolean)
    daystoredemption = Column(Integer)
    lotsize = Column(Integer)
    nkd = Column("nkd", Float)
    nextcoupon = Column(Date)
    updated_at = Column(Date)


class BondHistory(Base):
    __tablename__ = "bond_history"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    secid = Column(String(32), nullable=False, index=True)
    boardid = Column(String(16))
    trade_date = Column(Date, nullable=False, index=True)
    numtrades = Column(Integer)
    value = Column(Float)
    volume = Column(BigInteger)
    open_price = Column(Float)
    low = Column(Float)
    high = Column(Float)
    close = Column(Float)
    legalcloseprice = Column(Float)
    waprice = Column(Float)
    yield_close = Column(Float)
    yield_at_wap = Column(Float)
    duration = Column(Float)
    coupon_percent = Column(Float)
    coupon_value = Column(Float)
    accint = Column(Float)
    facevalue = Column(Float)
    face_unit = Column(String(8))
    currencyid = Column(String(8))
    matdate = Column(Date)
    offerdate = Column(Date)
    yield_to_offer = Column(Float)
    call_option_date = Column(Date)
    call_option_yield = Column(Float)
    call_option_duration = Column(Float)
    put_option_date = Column(Date)
    bond_type = Column(String(64))

    __table_args__ = (
        Index("ix_bond_history_secid_date_board", "secid", "trade_date", "boardid", unique=True),
    )


class BondAggregate(Base):
    __tablename__ = "bond_aggregates"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    trade_date = Column(Date, nullable=False, index=True)
    boardid = Column(String(16), nullable=False)
    total_volume = Column(BigInteger)
    total_value = Column(Float)
    num_bonds_traded = Column(Integer)
    avg_yield = Column(Float)
    avg_duration = Column(Float)
    num_trades = Column(Integer)

    __table_args__ = (
        Index("ix_bond_aggregates_date_board", "trade_date", "boardid", unique=True),
    )


class BondAnalytics(Base):
    __tablename__ = "bond_analytics"

    id = Column(Integer, primary_key=True, autoincrement=True)
    secid = Column(String(32), unique=True, nullable=False, index=True)
    boardid = Column(String(16))
    effective_yield = Column(Float)
    duration = Column(Float)
    zspread_bp = Column(Float)
    gspread_bp = Column(Float)
    bei = Column(Float)
    cbr_rate = Column(Float)
    yield_to_offer = Column(Float)
    yield_last_coupon = Column(Float)
    price = Column(Float)
    updated_at = Column(Date)
