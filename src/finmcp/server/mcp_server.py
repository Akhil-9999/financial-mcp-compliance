"""The Financial Data MCP server.

Builds a FastMCP server from the shared tool registry. Each tool is wrapped with
an RBAC check that reads the current principal (set by the OAuth layer on HTTP,
or the local-dev identity on stdio) and enforces the tool's required scope.
"""

from __future__ import annotations

import functools
import logging

from mcp.server.fastmcp import FastMCP

from finmcp.auth.principal import get_current_principal
from finmcp.auth.rbac import check_scope
from finmcp.tools import ToolSpec, all_tools

logger = logging.getLogger(__name__)

SERVER_NAME = "financial-data"
SERVER_INSTRUCTIONS = (
    "Financial data tools (quotes, history, fundamentals, dividends, reference "
    "data) plus compliance reference tools. Every tool requires an OAuth 2.0 "
    "access token whose role grants the tool's RBAC scope."
)


def _rbac_wrapped(spec: ToolSpec):
    """Wrap a tool callable with an RBAC scope check.

    ``functools.wraps`` preserves the wrapped function's signature and
    annotations so the MCP SDK can still derive a correct input schema.
    """

    @functools.wraps(spec.fn)
    def wrapper(*args, **kwargs):
        principal = get_current_principal()
        check_scope(principal, spec.required_scope)  # raises AuthorizationError if denied
        logger.info(
            "tool=%s principal=%s role=%s",
            spec.name,
            principal.subject if principal else "<none>",
            principal.role if principal else "<none>",
        )
        return spec.fn(*args, **kwargs)

    return wrapper


def build_mcp_server() -> FastMCP:
    """Construct the FastMCP server with every registered financial tool."""
    mcp = FastMCP(SERVER_NAME, instructions=SERVER_INSTRUCTIONS)
    for spec in all_tools():
        # Precise descriptions are used as the MCP tool descriptions; this is
        # what gives connected agents reliable tool selection.
        mcp.add_tool(_rbac_wrapped(spec), spec.name, spec.precise_description)
    logger.info("MCP server '%s' built with %d tools", SERVER_NAME, len(all_tools()))
    return mcp
