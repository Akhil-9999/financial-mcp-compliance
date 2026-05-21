"""The financial tool registry.

A single source of truth pairing each tool's callable with its RBAC scope and
both description variants. The MCP server, the agent tool gateway, and the
tool-selection eval all read from this registry.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from finmcp.tools import financial_tools as ft
from finmcp.tools.descriptions import NAIVE_DESCRIPTIONS, PRECISE_DESCRIPTIONS


@dataclass(frozen=True)
class ToolSpec:
    """Metadata for one financial tool."""

    name: str
    fn: Callable[..., dict]
    required_scope: str
    parameters: tuple[str, ...]
    naive_description: str
    precise_description: str

    def description(self, precise: bool = True) -> str:
        """Return the precise or naive description."""
        return self.precise_description if precise else self.naive_description


# (name, callable, required RBAC scope, parameter names)
_TOOL_DEFINITIONS: list[tuple[str, Callable[..., dict], str, tuple[str, ...]]] = [
    ("get_stock_quote", ft.get_stock_quote, "market_data:read", ("symbol",)),
    ("get_price_history", ft.get_price_history, "market_data:read", ("symbol", "period")),
    ("get_company_profile", ft.get_company_profile, "reference_data:read", ("symbol",)),
    ("get_company_financials", ft.get_company_financials, "fundamentals:read", ("symbol",)),
    ("get_dividend_history", ft.get_dividend_history, "fundamentals:read", ("symbol",)),
    ("search_symbols", ft.search_symbols, "reference_data:read", ("query",)),
    ("list_restricted_securities", ft.list_restricted_securities, "compliance:read", ()),
    ("get_position_limits", ft.get_position_limits, "compliance:read", ("fund",)),
]


def build_registry() -> dict[str, ToolSpec]:
    """Construct the immutable name -> ToolSpec registry."""
    registry: dict[str, ToolSpec] = {}
    for name, fn, scope, params in _TOOL_DEFINITIONS:
        registry[name] = ToolSpec(
            name=name,
            fn=fn,
            required_scope=scope,
            parameters=params,
            naive_description=NAIVE_DESCRIPTIONS[name],
            precise_description=PRECISE_DESCRIPTIONS[name],
        )
    return registry


TOOL_REGISTRY: dict[str, ToolSpec] = build_registry()


def get_tool(name: str) -> ToolSpec:
    """Return the :class:`ToolSpec` for ``name`` or raise KeyError."""
    if name not in TOOL_REGISTRY:
        raise KeyError(f"Unknown tool '{name}'. Available: {', '.join(sorted(TOOL_REGISTRY))}.")
    return TOOL_REGISTRY[name]


def all_tools() -> list[ToolSpec]:
    """Return every registered tool, in stable name order."""
    return [TOOL_REGISTRY[name] for name in sorted(TOOL_REGISTRY)]
