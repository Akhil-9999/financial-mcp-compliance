"""Tests for the mock financial data provider."""

from __future__ import annotations

import pytest

from finmcp.providers.base import ProviderError, SymbolNotFoundError
from finmcp.providers.mock_provider import MockProvider


@pytest.fixture
def provider() -> MockProvider:
    return MockProvider()


def test_get_quote(provider: MockProvider) -> None:
    quote = provider.get_quote("AAPL")
    assert quote.symbol == "AAPL"
    assert quote.price > 0
    assert quote.market_cap and quote.market_cap > 0


def test_get_quote_is_case_insensitive(provider: MockProvider) -> None:
    assert provider.get_quote("aapl").symbol == "AAPL"


def test_get_quote_unknown_symbol_raises(provider: MockProvider) -> None:
    with pytest.raises(SymbolNotFoundError):
        provider.get_quote("ZZZZ")


def test_price_history_length_matches_period(provider: MockProvider) -> None:
    history = provider.get_price_history("AAPL", "1mo")
    assert history.candles
    assert len(history.candles) == 21


def test_price_history_is_deterministic(provider: MockProvider) -> None:
    first = provider.get_price_history("AAPL", "3mo")
    second = provider.get_price_history("AAPL", "3mo")
    assert [c.close for c in first.candles] == [c.close for c in second.candles]


def test_price_history_rejects_bad_period(provider: MockProvider) -> None:
    with pytest.raises(ProviderError):
        provider.get_price_history("AAPL", "13mo")


def test_company_profile(provider: MockProvider) -> None:
    profile = provider.get_company_profile("MSFT")
    assert profile.sector == "Technology"
    assert profile.name == "Microsoft Corporation"


def test_financials_profit_margin(provider: MockProvider) -> None:
    financials = provider.get_financials("AAPL")
    assert financials.revenue > 0
    assert financials.profit_margin and financials.profit_margin > 0


def test_dividends_present_for_payer(provider: MockProvider) -> None:
    dividends = provider.get_dividends("AAPL")
    assert dividends.records
    assert dividends.trailing_yield_percent is not None


def test_dividends_empty_for_non_payer(provider: MockProvider) -> None:
    assert provider.get_dividends("TSLA").records == []


def test_search_symbols_by_name(provider: MockProvider) -> None:
    matches = provider.search_symbols("apple")
    assert any(m.symbol == "AAPL" for m in matches)


def test_search_symbols_empty_query(provider: MockProvider) -> None:
    assert provider.search_symbols("   ") == []
