"""RBAC-enforcing tool gateway used by the compliance agent.

The agent reaches the financial tools through this gateway rather than calling
them directly. The gateway shares the exact tool registry the MCP server
exposes and enforces the same RBAC scopes against the agent's service-account
principal — so the agent is bound by the same authorization model as any
external MCP client.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from finmcp.agent.tracing import traceable
from finmcp.auth.principal import Principal, principal_context
from finmcp.auth.rbac import AuthorizationError, check_scope
from finmcp.tools import TOOL_REGISTRY, ToolSpec, all_tools

logger = logging.getLogger(__name__)


@dataclass
class ToolInvocation:
    """The result of one gateway tool call."""

    tool: str
    arguments: dict
    ok: bool
    result: dict | None = None
    error: str | None = None

    def as_observation(self) -> dict:
        """Render this invocation as an observation for the relevance filter."""
        return {
            "tool": self.tool,
            "arguments": self.arguments,
            "ok": self.ok,
            "result": self.result if self.ok else {"error": self.error},
        }


@dataclass
class ToolGateway:
    """Invokes financial tools on behalf of a principal, enforcing RBAC."""

    principal: Principal
    calls: list[ToolInvocation] = field(default_factory=list)

    def available_tools(self) -> list[ToolSpec]:
        """Return the tools the gateway's principal is authorized to use."""
        return [spec for spec in all_tools() if self.principal.has_scope(spec.required_scope)]

    @traceable(name="tool_gateway.invoke")
    def invoke(self, tool_name: str, arguments: dict | None = None) -> ToolInvocation:
        """Invoke a tool by name with RBAC enforcement.

        Always returns a :class:`ToolInvocation`; failures (unknown tool, RBAC
        denial, tool error) are captured rather than raised so the agent graph
        can reason about them.
        """
        args = dict(arguments or {})
        spec = TOOL_REGISTRY.get(tool_name)
        if spec is None:
            return self._record(ToolInvocation(tool_name, args, ok=False, error=f"Unknown tool '{tool_name}'."))

        try:
            check_scope(self.principal, spec.required_scope)
        except AuthorizationError as exc:
            logger.warning("RBAC denied tool '%s': %s", tool_name, exc)
            return self._record(ToolInvocation(tool_name, args, ok=False, error=str(exc)))

        try:
            # Bind the principal so any tool that re-checks RBAC sees it too.
            with principal_context(self.principal):
                result = spec.fn(**args)
            return self._record(ToolInvocation(tool_name, args, ok=True, result=result))
        except Exception as exc:  # noqa: BLE001 - capture every tool failure as data
            logger.warning("Tool '%s' failed: %s", tool_name, exc)
            return self._record(
                ToolInvocation(tool_name, args, ok=False, error=f"{type(exc).__name__}: {exc}")
            )

    def _record(self, invocation: ToolInvocation) -> ToolInvocation:
        self.calls.append(invocation)
        return invocation
