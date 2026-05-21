"""Financial data tool implementations.

Each function has a clean, typed signature (so the MCP SDK can derive an input
schema) and returns a JSON-serializable ``dict``. RBAC is enforced by the
callers (the MCP server and the agent tool gateway), not here, so these stay
pure data functions.
"""

from __future__ import annotations

from finmcp.compliance import get_rulebook
from finmcp.providers import get_provider


def get_stock_quote(symbol: str) -> dict:
    """Return the latest price quote for one ticker symbol."""
    return get_provider().get_quote(symbol).model_dump()


def get_price_history(symbol: str, period: str = "1y") -> dict:
    """Return historical daily OHLCV bars for a ticker over a period."""
    return get_provider().get_price_history(symbol, period).model_dump()


def get_company_profile(symbol: str) -> dict:
    """Return descriptive reference data (sector, industry, etc.) for a ticker."""
    return get_provider().get_company_profile(symbol).model_dump()


def get_company_financials(symbol: str) -> dict:
    """Return summary annual financial-statement figures for a ticker."""
    return get_provider().get_financials(symbol).model_dump()


def get_dividend_history(symbol: str) -> dict:
    """Return the dividend payment history and trailing yield for a ticker."""
    return get_provider().get_dividends(symbol).model_dump()


def search_symbols(query: str) -> dict:
    """Resolve a company name or partial ticker into matching symbols."""
    matches = get_provider().search_symbols(query)
    return {"query": query, "matches": [m.model_dump() for m in matches]}


def list_restricted_securities() -> dict:
    """Return the firm's restricted securities list."""
    rulebook = get_rulebook()
    return {
        "restricted_securities": [r.model_dump() for r in rulebook.restricted_securities],
        "count": len(rulebook.restricted_securities),
    }


def get_position_limits(fund: str) -> dict:
    """Return the concentration limits for a named fund."""
    rulebook = get_rulebook()
    limit = rulebook.position_limit_for(fund)
    if limit is None:
        known = ", ".join(rulebook.fund_names())
        raise ValueError(f"No position limits configured for fund '{fund}'. Known funds: {known}.")
    return limit.model_dump()
