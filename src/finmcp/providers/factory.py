"""Provider factory: selects the financial data backend from configuration."""

from __future__ import annotations

from functools import lru_cache

from finmcp.config import Settings, get_settings
from finmcp.providers.base import FinancialDataProvider, ProviderError
from finmcp.providers.mock_provider import MockProvider


@lru_cache(maxsize=2)
def _build(kind: str) -> FinancialDataProvider:
    if kind == "mock":
        return MockProvider()
    if kind == "yfinance":
        # Imported lazily so the heavy yfinance dependency is only loaded if used.
        from finmcp.providers.yfinance_provider import YFinanceProvider

        return YFinanceProvider()
    raise ProviderError(f"Unknown DATA_PROVIDER '{kind}'. Use 'mock' or 'yfinance'.")


def get_provider(settings: Settings | None = None) -> FinancialDataProvider:
    """Return the configured financial data provider (cached per kind)."""
    settings = settings or get_settings()
    return _build(settings.data_provider.strip().lower())
