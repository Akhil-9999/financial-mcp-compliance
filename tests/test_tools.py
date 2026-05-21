"""Tests for the financial tools and the tool registry."""

from __future__ import annotations

import pytest

from finmcp.tools import TOOL_REGISTRY, all_tools, get_tool
from finmcp.tools import financial_tools as ft


def test_registry_contains_eight_tools() -> None:
    assert len(TOOL_REGISTRY) == 8


def test_every_tool_has_distinct_descriptions() -> None:
    for spec in all_tools():
        assert spec.naive_description
        assert spec.precise_description
        assert spec.precise_description != spec.naive_description


def test_precise_descriptions_include_disambiguation() -> None:
    # Every precise description tells the agent when NOT to use the tool.
    for spec in all_tools():
        assert "not" in spec.precise_description.lower()


def test_every_tool_declares_a_scope() -> None:
    for spec in all_tools():
        assert ":" in spec.required_scope


def test_get_stock_quote_tool() -> None:
    result = ft.get_stock_quote("AAPL")
    assert result["symbol"] == "AAPL"
    assert result["price"] > 0


def test_get_company_financials_tool() -> None:
    result = ft.get_company_financials("AAPL")
    assert result["revenue"] > 0
    assert result["fiscal_year"] == 2024


def test_list_restricted_securities_tool() -> None:
    result = ft.list_restricted_securities()
    assert result["count"] >= 1
    assert any(r["symbol"] == "TSLA" for r in result["restricted_securities"])


def test_get_position_limits_tool() -> None:
    result = ft.get_position_limits("Growth Fund")
    assert result["max_single_position_pct"] > 0
    assert result["max_sector_pct"] > 0


def test_get_position_limits_unknown_fund_raises() -> None:
    with pytest.raises(ValueError):
        ft.get_position_limits("Nonexistent Fund")


def test_search_symbols_tool() -> None:
    result = ft.search_symbols("nvidia")
    assert result["matches"]
    assert result["matches"][0]["symbol"] == "NVDA"


def test_get_tool_returns_spec() -> None:
    assert get_tool("get_stock_quote").name == "get_stock_quote"


def test_get_tool_unknown_raises() -> None:
    with pytest.raises(KeyError):
        get_tool("not_a_tool")
