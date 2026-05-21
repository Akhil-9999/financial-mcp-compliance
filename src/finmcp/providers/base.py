"""Provider abstraction: the contract every financial data source implements."""

from __future__ import annotations

from abc import ABC, abstractmethod

from finmcp.providers.models import (
    CompanyProfile,
    DividendHistory,
    Financials,
    PriceHistory,
    Quote,
    SymbolMatch,
)

# Periods accepted by get_price_history, shared across providers.
VALID_PERIODS = ("1mo", "3mo", "6mo", "1y", "2y", "5y")


class ProviderError(Exception):
    """Raised when a data provider cannot satisfy a request."""


class SymbolNotFoundError(ProviderError):
    """Raised when a requested ticker symbol is unknown to the provider."""


class FinancialDataProvider(ABC):
    """Abstract financial data source.

    Concrete providers (mock, yfinance) implement these methods and return the
    typed models in :mod:`finmcp.providers.models`.
    """

    name: str = "abstract"

    @abstractmethod
    def get_quote(self, symbol: str) -> Quote:
        """Return the latest price quote for ``symbol``."""

    @abstractmethod
    def get_price_history(self, symbol: str, period: str) -> PriceHistory:
        """Return OHLCV history for ``symbol`` over ``period`` (see VALID_PERIODS)."""

    @abstractmethod
    def get_company_profile(self, symbol: str) -> CompanyProfile:
        """Return reference / descriptive data for ``symbol``."""

    @abstractmethod
    def get_financials(self, symbol: str) -> Financials:
        """Return summary annual financial-statement data for ``symbol``."""

    @abstractmethod
    def get_dividends(self, symbol: str) -> DividendHistory:
        """Return dividend payment history for ``symbol``."""

    @abstractmethod
    def search_symbols(self, query: str) -> list[SymbolMatch]:
        """Return symbols whose ticker or name matches ``query``."""

    @staticmethod
    def validate_period(period: str) -> str:
        """Normalize and validate a price-history period string."""
        normalized = period.strip().lower()
        if normalized not in VALID_PERIODS:
            raise ProviderError(
                f"Unsupported period '{period}'. Valid periods: {', '.join(VALID_PERIODS)}."
            )
        return normalized
