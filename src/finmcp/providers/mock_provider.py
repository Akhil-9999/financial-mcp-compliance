"""Deterministic, offline mock financial data provider.

Backed by ``data/mock_market_data.json``. Price history is synthesized with a
seeded RNG so the same symbol+period always yields the same series — important
for reproducible tests and the relevance-filter benchmark.
"""

from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path

from finmcp.config import DATA_DIR
from finmcp.providers.base import FinancialDataProvider, SymbolNotFoundError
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

# Approximate number of trading days per supported period.
_PERIOD_DAYS = {"1mo": 21, "3mo": 63, "6mo": 126, "1y": 252, "2y": 504, "5y": 1260}


class MockProvider(FinancialDataProvider):
    """Serves illustrative market data from a bundled JSON fixture."""

    name = "mock"

    def __init__(self, data_path: Path | None = None) -> None:
        path = Path(data_path) if data_path else DATA_DIR / "mock_market_data.json"
        raw = json.loads(path.read_text(encoding="utf-8"))
        self._as_of: str = raw["as_of"]
        self._securities: dict[str, dict] = raw["securities"]

    def _record(self, symbol: str) -> tuple[str, dict]:
        sym = symbol.strip().upper()
        if sym not in self._securities:
            known = ", ".join(sorted(self._securities))
            raise SymbolNotFoundError(f"Unknown symbol '{symbol}'. Known symbols: {known}.")
        return sym, self._securities[sym]

    def get_quote(self, symbol: str) -> Quote:
        sym, r = self._record(symbol)
        return Quote(
            symbol=sym,
            price=r["price"],
            change=r["change"],
            change_percent=r["change_percent"],
            volume=r["volume"],
            market_cap=r["market_cap"],
            as_of=self._as_of,
        )

    def get_price_history(self, symbol: str, period: str) -> PriceHistory:
        period = self.validate_period(period)
        sym, r = self._record(symbol)
        n = _PERIOD_DAYS[period]
        rng = random.Random(f"{sym}:{period}")  # deterministic per symbol+period

        # Random-walk backward from the current price, then reverse to chronological.
        prices = [float(r["price"])]
        for _ in range(n - 1):
            prices.append(prices[-1] * (1.0 + rng.uniform(-0.02, 0.02)))
        prices.reverse()

        end = date.fromisoformat(self._as_of)
        candles: list[Candle] = []
        for i, close in enumerate(prices):
            bar_date = end - timedelta(days=(n - 1 - i))
            open_ = close * (1.0 + rng.uniform(-0.006, 0.006))
            high = max(open_, close) * (1.0 + rng.uniform(0.0, 0.01))
            low = min(open_, close) * (1.0 - rng.uniform(0.0, 0.01))
            volume = int(r["volume"] * rng.uniform(0.6, 1.4))
            candles.append(
                Candle(
                    date=bar_date.isoformat(),
                    open=round(open_, 2),
                    high=round(high, 2),
                    low=round(low, 2),
                    close=round(close, 2),
                    volume=volume,
                )
            )
        return PriceHistory(symbol=sym, period=period, candles=candles)

    def get_company_profile(self, symbol: str) -> CompanyProfile:
        sym, r = self._record(symbol)
        return CompanyProfile(
            symbol=sym,
            name=r["name"],
            sector=r["sector"],
            industry=r["industry"],
            exchange=r["exchange"],
            employees=r.get("employees"),
            description=r.get("description", ""),
        )

    def get_financials(self, symbol: str) -> Financials:
        sym, r = self._record(symbol)
        revenue = float(r["revenue"])
        net_income = float(r["net_income"])
        margin = round(net_income / revenue * 100, 2) if revenue else None
        return Financials(
            symbol=sym,
            fiscal_year=r["fiscal_year"],
            revenue=revenue,
            net_income=net_income,
            total_assets=float(r["total_assets"]),
            total_liabilities=float(r["total_liabilities"]),
            eps=float(r["eps"]),
            profit_margin=margin,
        )

    def get_dividends(self, symbol: str) -> DividendHistory:
        sym, r = self._record(symbol)
        records = [DividendRecord(ex_date=d["ex_date"], amount=d["amount"]) for d in r.get("dividends", [])]
        annual = sum(d.amount for d in records)
        yield_pct = round(annual / r["price"] * 100, 2) if records and r["price"] else 0.0
        return DividendHistory(symbol=sym, records=records, trailing_yield_percent=yield_pct)

    def search_symbols(self, query: str) -> list[SymbolMatch]:
        q = query.strip().lower()
        if not q:
            return []
        matches: list[SymbolMatch] = []
        for sym, r in sorted(self._securities.items()):
            if q in sym.lower() or q in r["name"].lower():
                matches.append(SymbolMatch(symbol=sym, name=r["name"], exchange=r["exchange"]))
        return matches
