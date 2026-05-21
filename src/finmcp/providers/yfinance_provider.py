"""Live financial data provider backed by yfinance.

yfinance scrapes a public data source and its responses are best-effort, so
every call is defensive: missing fields fall back to sane defaults and any
upstream failure is re-raised as a :class:`ProviderError`.
"""

from __future__ import annotations

import logging

from finmcp.providers.base import FinancialDataProvider, ProviderError, SymbolNotFoundError
from finmcp.providers.models import (
    Candle,
    CompanyProfile,
    DividendHistory,
    DividendRecord,
    Financials,
    PriceHistory,
    Quote,
    SymbolMatch,
)

logger = logging.getLogger(__name__)


class YFinanceProvider(FinancialDataProvider):
    """Fetches market data from Yahoo Finance via the ``yfinance`` library."""

    name = "yfinance"

    def __init__(self) -> None:
        try:
            import yfinance  # noqa: F401
        except ImportError as exc:  # pragma: no cover - dependency guard
            raise ProviderError("yfinance is not installed; `pip install yfinance`.") from exc

    def _ticker(self, symbol: str):
        import yfinance as yf

        sym = symbol.strip().upper()
        if not sym:
            raise ProviderError("Symbol must not be empty.")
        return sym, yf.Ticker(sym)

    @staticmethod
    def _info(ticker) -> dict:
        try:
            return ticker.info or {}
        except Exception as exc:  # noqa: BLE001 - yfinance raises broadly
            raise ProviderError(f"yfinance lookup failed: {exc}") from exc

    def get_quote(self, symbol: str) -> Quote:
        sym, ticker = self._ticker(symbol)
        info = self._info(ticker)
        price = info.get("currentPrice") or info.get("regularMarketPrice")
        if price is None:
            raise SymbolNotFoundError(f"No quote available for '{symbol}'.")
        prev = info.get("previousClose") or price
        return Quote(
            symbol=sym,
            price=float(price),
            currency=info.get("currency", "USD"),
            change=round(float(price) - float(prev), 4),
            change_percent=round((float(price) - float(prev)) / float(prev) * 100, 4) if prev else 0.0,
            volume=int(info.get("regularMarketVolume") or info.get("volume") or 0),
            market_cap=info.get("marketCap"),
            as_of=str(info.get("regularMarketTime", "")) or "latest",
        )

    def get_price_history(self, symbol: str, period: str) -> PriceHistory:
        period = self.validate_period(period)
        sym, ticker = self._ticker(symbol)
        try:
            frame = ticker.history(period=period)
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(f"yfinance history failed for '{symbol}': {exc}") from exc
        if frame is None or frame.empty:
            raise SymbolNotFoundError(f"No price history for '{symbol}'.")
        candles = [
            Candle(
                date=str(idx.date()),
                open=round(float(row["Open"]), 2),
                high=round(float(row["High"]), 2),
                low=round(float(row["Low"]), 2),
                close=round(float(row["Close"]), 2),
                volume=int(row["Volume"]),
            )
            for idx, row in frame.iterrows()
        ]
        return PriceHistory(symbol=sym, period=period, candles=candles)

    def get_company_profile(self, symbol: str) -> CompanyProfile:
        sym, ticker = self._ticker(symbol)
        info = self._info(ticker)
        if not info.get("longName") and not info.get("shortName"):
            raise SymbolNotFoundError(f"No company profile for '{symbol}'.")
        return CompanyProfile(
            symbol=sym,
            name=info.get("longName") or info.get("shortName") or sym,
            sector=info.get("sector", "Unknown"),
            industry=info.get("industry", "Unknown"),
            exchange=info.get("exchange", "Unknown"),
            country=info.get("country", "US"),
            employees=info.get("fullTimeEmployees"),
            description=(info.get("longBusinessSummary") or "")[:600],
        )

    def get_financials(self, symbol: str) -> Financials:
        sym, ticker = self._ticker(symbol)
        info = self._info(ticker)
        revenue = float(info.get("totalRevenue") or 0.0)
        net_income = float(info.get("netIncomeToCommon") or 0.0)
        margin = round(net_income / revenue * 100, 2) if revenue else None

        # lastFiscalYearEnd is a unix timestamp; derive the calendar year from it.
        fiscal_year = 0
        fy_end = info.get("lastFiscalYearEnd")
        if fy_end:
            from datetime import UTC, datetime

            fiscal_year = datetime.fromtimestamp(int(fy_end), tz=UTC).year

        return Financials(
            symbol=sym,
            fiscal_year=fiscal_year,
            revenue=revenue,
            net_income=net_income,
            total_assets=float(info.get("totalAssets") or 0.0),
            total_liabilities=float(info.get("totalDebt") or 0.0),
            eps=float(info.get("trailingEps") or 0.0),
            profit_margin=margin,
        )

    def get_dividends(self, symbol: str) -> DividendHistory:
        sym, ticker = self._ticker(symbol)
        try:
            series = ticker.dividends
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(f"yfinance dividends failed for '{symbol}': {exc}") from exc
        records = [
            DividendRecord(ex_date=str(idx.date()), amount=round(float(amount), 4))
            for idx, amount in series.items()
        ]
        info = self._info(ticker)
        dividend_yield = info.get("dividendYield")
        return DividendHistory(
            symbol=sym,
            records=records[-12:],  # most recent twelve payments
            trailing_yield_percent=round(float(dividend_yield) * 100, 2) if dividend_yield else 0.0,
        )

    def search_symbols(self, query: str) -> list[SymbolMatch]:
        # yfinance has no first-class search; treat the query as a candidate ticker.
        q = query.strip().upper()
        if not q:
            return []
        try:
            profile = self.get_company_profile(q)
        except (SymbolNotFoundError, ProviderError):
            return []
        return [SymbolMatch(symbol=profile.symbol, name=profile.name, exchange=profile.exchange)]
