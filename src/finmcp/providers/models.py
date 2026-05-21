"""Typed financial data models returned by providers and tools."""

from __future__ import annotations

from pydantic import BaseModel, Field


class Quote(BaseModel):
    """A point-in-time price quote for a security."""

    symbol: str
    price: float
    currency: str = "USD"
    change: float = Field(..., description="Absolute price change on the day.")
    change_percent: float = Field(..., description="Percentage price change on the day.")
    volume: int
    market_cap: float | None = None
    as_of: str = Field(..., description="ISO-8601 date the quote is valid for.")


class Candle(BaseModel):
    """A single OHLCV bar."""

    date: str
    open: float
    high: float
    low: float
    close: float
    volume: int


class PriceHistory(BaseModel):
    """A series of OHLCV bars for a security."""

    symbol: str
    period: str
    candles: list[Candle]


class CompanyProfile(BaseModel):
    """Reference / descriptive data about a company."""

    symbol: str
    name: str
    sector: str
    industry: str
    exchange: str
    country: str = "US"
    employees: int | None = None
    description: str = ""


class Financials(BaseModel):
    """Summary annual financial statement data."""

    symbol: str
    fiscal_year: int
    revenue: float
    net_income: float
    total_assets: float
    total_liabilities: float
    eps: float
    profit_margin: float | None = None


class DividendRecord(BaseModel):
    """A single dividend payment."""

    ex_date: str
    amount: float


class DividendHistory(BaseModel):
    """Dividend payment history for a security."""

    symbol: str
    records: list[DividendRecord]
    trailing_yield_percent: float | None = None


class SymbolMatch(BaseModel):
    """A symbol-search result."""

    symbol: str
    name: str
    exchange: str
