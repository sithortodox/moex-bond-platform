CREATE TABLE IF NOT EXISTS bond_descriptions (
    id SERIAL PRIMARY KEY,
    secid VARCHAR(32) UNIQUE NOT NULL,
    isin VARCHAR(12),
    shortname VARCHAR(255),
    secname VARCHAR(512),
    boardid VARCHAR(16),
    bond_type VARCHAR(64),
    bond_subtype VARCHAR(64),
    listing_level INTEGER,
    coupon_period INTEGER,
    coupon_percent DOUBLE PRECISION,
    coupon_value DOUBLE PRECISION,
    coupon_date DATE,
    coupon_frequency INTEGER,
    facevalue DOUBLE PRECISION,
    face_unit VARCHAR(8),
    currencyid VARCHAR(8),
    matdate DATE,
    offerdate DATE,
    call_option_date DATE,
    put_option_date DATE,
    buyback_date DATE,
    issue_size BIGINT,
    is_qualified_investors BOOLEAN,
    issuer_type VARCHAR(32),
    rating VARCHAR(16),
    rating_source VARCHAR(32),
    credit_quality VARCHAR(32),
    issuer_quality VARCHAR(32),
    complexity VARCHAR(32),
    regnumber VARCHAR(32),
    issuedate DATE,
    emitter_id INTEGER,
    hasdefault BOOLEAN,
    hastechdefault BOOLEAN,
    daystoredemption INTEGER,
    lotsize INTEGER,
    nkd DOUBLE PRECISION,
    nextcoupon DATE,
    updated_at DATE
);

CREATE TABLE IF NOT EXISTS bond_history (
    id BIGSERIAL PRIMARY KEY,
    secid VARCHAR(32) NOT NULL,
    boardid VARCHAR(16),
    trade_date DATE NOT NULL,
    numtrades INTEGER,
    value DOUBLE PRECISION,
    volume BIGINT,
    open_price DOUBLE PRECISION,
    low DOUBLE PRECISION,
    high DOUBLE PRECISION,
    close DOUBLE PRECISION,
    legalcloseprice DOUBLE PRECISION,
    waprice DOUBLE PRECISION,
    yield_close DOUBLE PRECISION,
    yield_at_wap DOUBLE PRECISION,
    duration DOUBLE PRECISION,
    coupon_percent DOUBLE PRECISION,
    coupon_value DOUBLE PRECISION,
    accint DOUBLE PRECISION,
    facevalue DOUBLE PRECISION,
    face_unit VARCHAR(8),
    currencyid VARCHAR(8),
    matdate DATE,
    offerdate DATE,
    yield_to_offer DOUBLE PRECISION,
    call_option_date DATE,
    call_option_yield DOUBLE PRECISION,
    call_option_duration DOUBLE PRECISION,
    put_option_date DATE,
    bond_type VARCHAR(64),
    UNIQUE(secid, trade_date, boardid)
);

CREATE INDEX IF NOT EXISTS ix_bond_history_secid ON bond_history(secid);
CREATE INDEX IF NOT EXISTS ix_bond_history_trade_date ON bond_history(trade_date);

CREATE TABLE IF NOT EXISTS bond_aggregates (
    id BIGSERIAL PRIMARY KEY,
    trade_date DATE NOT NULL,
    boardid VARCHAR(16) NOT NULL,
    total_volume BIGINT,
    total_value DOUBLE PRECISION,
    num_bonds_traded INTEGER,
    avg_yield DOUBLE PRECISION,
    avg_duration DOUBLE PRECISION,
    num_trades INTEGER,
    UNIQUE(trade_date, boardid)
);

CREATE INDEX IF NOT EXISTS ix_bond_aggregates_date ON bond_aggregates(trade_date);

CREATE TABLE IF NOT EXISTS bond_analytics (
    id SERIAL PRIMARY KEY,
    secid VARCHAR(32) UNIQUE NOT NULL,
    boardid VARCHAR(16),
    effective_yield DOUBLE PRECISION,
    duration DOUBLE PRECISION,
    zspread_bp DOUBLE PRECISION,
    gspread_bp DOUBLE PRECISION,
    bei DOUBLE PRECISION,
    cbr_rate DOUBLE PRECISION,
    yield_to_offer DOUBLE PRECISION,
    yield_last_coupon DOUBLE PRECISION,
    price DOUBLE PRECISION,
    updated_at DATE
);

CREATE EXTENSION IF NOT EXISTS pg_trgm;
