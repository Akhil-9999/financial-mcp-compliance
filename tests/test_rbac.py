"""Tests for RBAC enforcement and the agent tool gateway."""

from __future__ import annotations

import pytest

from finmcp.agent.tool_gateway import ToolGateway
from finmcp.auth.principal import Principal
from finmcp.auth.rbac import ALL_SCOPES, AuthorizationError, check_scope, scopes_for_role


def _principal(role: str) -> Principal:
    return Principal(subject=f"test:{role}", role=role, scopes=scopes_for_role(role))


def test_compliance_officer_has_all_scopes() -> None:
    assert scopes_for_role("compliance_officer") == ALL_SCOPES


def test_analyst_lacks_compliance_scope() -> None:
    assert "compliance:read" not in scopes_for_role("analyst")


def test_readonly_has_only_market_data() -> None:
    assert scopes_for_role("readonly") == frozenset({"market_data:read"})


def test_unknown_role_raises() -> None:
    with pytest.raises(AuthorizationError):
        scopes_for_role("wizard")


def test_check_scope_allows_holder() -> None:
    check_scope(_principal("compliance_officer"), "compliance:read")  # no raise


def test_check_scope_denies_non_holder() -> None:
    with pytest.raises(AuthorizationError):
        check_scope(_principal("readonly"), "compliance:read")


def test_check_scope_denies_missing_principal() -> None:
    with pytest.raises(AuthorizationError):
        check_scope(None, "market_data:read")


def test_gateway_invokes_authorized_tool() -> None:
    gateway = ToolGateway(_principal("service_agent"))
    invocation = gateway.invoke("get_stock_quote", {"symbol": "AAPL"})
    assert invocation.ok
    assert invocation.result["symbol"] == "AAPL"


def test_gateway_blocks_unauthorized_tool() -> None:
    gateway = ToolGateway(_principal("readonly"))
    invocation = gateway.invoke("list_restricted_securities", {})
    assert not invocation.ok
    assert "scope" in (invocation.error or "").lower()


def test_gateway_available_tools_respect_role() -> None:
    readonly_tools = ToolGateway(_principal("readonly")).available_tools()
    assert readonly_tools
    assert all(spec.required_scope == "market_data:read" for spec in readonly_tools)


def test_gateway_reports_unknown_tool() -> None:
    gateway = ToolGateway(_principal("service_agent"))
    invocation = gateway.invoke("does_not_exist", {})
    assert not invocation.ok
    assert "unknown tool" in (invocation.error or "").lower()


def test_gateway_captures_tool_errors() -> None:
    gateway = ToolGateway(_principal("service_agent"))
    invocation = gateway.invoke("get_position_limits", {"fund": "Ghost Fund"})
    assert not invocation.ok
    assert invocation.error
