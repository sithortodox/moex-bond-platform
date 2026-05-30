from pydantic import BaseModel, Field, model_validator
from datetime import date


class BondSearchParams(BaseModel):
    secid: str | None = None
    isin: str | None = None
    issuer_type: str | None = None
    bond_type: str | None = None
    listing_level: int | None = None
    currency: str | None = None
    coupon_percent_min: float | None = None
    coupon_percent_max: float | None = None
    yield_min: float | None = None
    yield_max: float | None = None
    duration_min: float | None = None
    duration_max: float | None = None
    matdate_from: date | None = None
    matdate_till: date | None = None
    offerdate_from: date | None = None
    offerdate_till: date | None = None
    rating: str | None = None
    is_qualified: bool | None = None
    hasdefault: bool | None = None
    q: str | None = None
    limit: int = Field(100, le=1000)
    offset: int = Field(0, ge=0)

    @model_validator(mode="after")
    def validate_ranges(self):
        if self.yield_min is not None and self.yield_max is not None:
            if self.yield_min > self.yield_max:
                raise ValueError("yield_min must be <= yield_max")
        if self.matdate_from and self.matdate_till:
            if self.matdate_from > self.matdate_till:
                raise ValueError("matdate_from must be <= matdate_till")
        if self.offerdate_from and self.offerdate_till:
            if self.offerdate_from > self.offerdate_till:
                raise ValueError("offerdate_from must be <= offerdate_till")
        if self.coupon_percent_min is not None and self.coupon_percent_max is not None:
            if self.coupon_percent_min > self.coupon_percent_max:
                raise ValueError("coupon_percent_min must be <= coupon_percent_max")
        if self.duration_min is not None and self.duration_max is not None:
            if self.duration_min > self.duration_max:
                raise ValueError("duration_min must be <= duration_max")
        return self


class BondResponse(BaseModel):
    secid: str
    isin: str | None = None
    shortname: str | None = None
    secname: str | None = None
    issuer_type: str | None = None
    bond_type: str | None = None
    bond_subtype: str | None = None
    listing_level: int | None = None
    coupon_period: int | None = None
    coupon_percent: float | None = None
    coupon_value: float | None = None
    coupon_date: str | None = None
    coupon_frequency: int | None = None
    facevalue: float | None = None
    currency: str | None = None
    matdate: str | None = None
    offerdate: str | None = None
    rating: str | None = None
    rating_source: str | None = None
    is_qualified: bool | None = None
    hasdefault: bool | None = None
    hastechdefault: bool | None = None
    daystoredemption: int | None = None
    regnumber: str | None = None
    issuedate: str | None = None
    emitter_id: int | None = None
    lotsize: int | None = None
    nkD: float | None = None
    nextcoupon: str | None = None
    yield_close: float | None = None
    duration: float | None = None
    close_price: float | None = None
    accint: float | None = None
    volume: int | None = None
    effective_yield: float | None = None
    zspread_bp: float | None = None
    gspread_bp: float | None = None
    bei: float | None = None
    cbr_rate: float | None = None
    yield_to_offer_analytics: float | None = None


class BondSearchResponse(BaseModel):
    total: int
    offset: int
    limit: int
    results: list[BondResponse]


class CollectorStatusResponse(BaseModel):
    running: bool
    task: str | None = None
    started_at: str | None = None
    progress: str = ""
    last_error: str | None = None
    db_stats: dict
