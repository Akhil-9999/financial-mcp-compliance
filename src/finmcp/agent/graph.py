"""The LangGraph compliance agent.

Graph:  plan -> act -> filter -> assess

  plan    Claude selects financial tools (from precise descriptions) to gather
          the evidence the question needs.
  act     The selected tools run through the RBAC-enforcing ToolGateway.
  filter  The relevance filter prunes verbose observations to a token budget —
          the fix for the context-overflow failure mode.
  assess  Claude reasons over the filtered evidence and the compliance rule
          book to produce a verdict.

The whole graph is traced to LangSmith when tracing is configured.
"""

from __future__ import annotations

import json
import logging
import re

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from finmcp.agent.relevance_filter import RelevanceFilter
from finmcp.agent.state import ComplianceReport, ComplianceState
from finmcp.agent.tool_gateway import ToolGateway
from finmcp.agent.tracing import configure_tracing, traceable
from finmcp.auth.oauth import local_dev_principal
from finmcp.auth.principal import Principal
from finmcp.compliance import ComplianceRuleBook, get_rulebook
from finmcp.config import Settings, get_settings
from finmcp.tools import TOOL_REGISTRY

logger = logging.getLogger(__name__)

MAX_TOOL_CALLS = 10
VALID_STATUSES = {"compliant", "violation", "needs_review"}


def build_llm(settings: Settings):
    """Construct the Claude chat model used by the planning and assessment nodes."""
    from langchain_anthropic import ChatAnthropic

    if not settings.anthropic_api_key:
        raise ValueError("ANTHROPIC_API_KEY is not set; cannot build the compliance agent LLM.")
    return ChatAnthropic(
        model=settings.anthropic_model,
        api_key=settings.anthropic_api_key,
        temperature=0.0,
        max_tokens=1500,
        timeout=60,
        max_retries=2,
    )


def _message_text(response: object) -> str:
    """Coerce an LLM response's content to plain text."""
    content = getattr(response, "content", response)
    if isinstance(content, str):
        return content
    if isinstance(content, list):  # Anthropic may return a list of content blocks
        parts = [b.get("text", "") if isinstance(b, dict) else str(b) for b in content]
        return "".join(parts)
    return str(content)


def _extract_json(text: str) -> dict:
    """Extract the first JSON object from an LLM response."""
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    candidate = fenced.group(1) if fenced else None
    if candidate is None:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            candidate = text[start : end + 1]
    if not candidate:
        raise ValueError("No JSON object found in the model response.")
    parsed = json.loads(candidate)
    if not isinstance(parsed, dict):
        raise ValueError("Expected a JSON object.")
    return parsed


class ComplianceAgent:
    """A LangGraph agent that reviews financial scenarios for compliance."""

    def __init__(
        self,
        principal: Principal | None = None,
        llm: object | None = None,
        settings: Settings | None = None,
        token_budget: int | None = None,
        min_score: float | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.principal = principal or local_dev_principal("service_agent")
        self.gateway = ToolGateway(self.principal)
        self.rulebook: ComplianceRuleBook = get_rulebook()
        self.llm = llm if llm is not None else build_llm(self.settings)
        self.filter = RelevanceFilter(
            token_budget=token_budget or self.settings.relevance_token_budget,
            min_score=min_score if min_score is not None else self.settings.relevance_min_score,
        )
        configure_tracing()
        self._graph = self._build_graph()

    # -- graph construction ---------------------------------------------------

    def _build_graph(self):
        graph = StateGraph(ComplianceState)
        graph.add_node("plan", self._plan_node)
        graph.add_node("act", self._act_node)
        graph.add_node("filter", self._filter_node)
        graph.add_node("assess", self._assess_node)
        graph.add_edge(START, "plan")
        graph.add_edge("plan", "act")
        graph.add_edge("act", "filter")
        graph.add_edge("filter", "assess")
        graph.add_edge("assess", END)
        return graph.compile()

    # -- nodes ----------------------------------------------------------------

    @traceable(name="agent.plan")
    def _plan_node(self, state: ComplianceState) -> dict:
        """Select which financial tools to call to answer the question."""
        query = state["query"]
        catalog = "\n".join(
            f"- {spec.name}({', '.join(spec.parameters)}): {spec.precise_description}"
            for spec in self.gateway.available_tools()
        )
        system = SystemMessage(
            content=(
                "You are the planning step of a financial compliance agent. Given a "
                "compliance question, choose the financial data tools that gather the "
                "evidence required to answer it. Respond with ONLY a JSON object: "
                '{"tool_calls": [{"tool": "<name>", "arguments": {<args>}}]}.'
            )
        )
        human = HumanMessage(
            content=f"Question:\n{query}\n\nAvailable tools:\n{catalog}\n\nReturn the JSON plan."
        )
        plan: list[dict] = []
        try:
            parsed = _extract_json(_message_text(self.llm.invoke([system, human])))
            for call in parsed.get("tool_calls", []):
                name = call.get("tool")
                if name in TOOL_REGISTRY and isinstance(call.get("arguments", {}), dict):
                    plan.append({"tool": name, "arguments": call.get("arguments", {})})
        except (ValueError, json.JSONDecodeError, AttributeError) as exc:
            logger.warning("Planner LLM output unparseable (%s); using heuristic plan.", exc)

        if not plan:
            plan = self._heuristic_plan(query)
        plan = plan[:MAX_TOOL_CALLS]
        logger.info("Planned %d tool call(s)", len(plan))
        return {"plan": plan, "steps": [*state.get("steps", []), "plan"]}

    @traceable(name="agent.act")
    def _act_node(self, state: ComplianceState) -> dict:
        """Execute the planned tool calls through the RBAC gateway."""
        observations = [
            self.gateway.invoke(call["tool"], call.get("arguments", {})).as_observation()
            for call in state.get("plan", [])
        ]
        return {"observations": observations, "steps": [*state.get("steps", []), "act"]}

    @traceable(name="agent.filter")
    def _filter_node(self, state: ComplianceState) -> dict:
        """Prune verbose observations to a relevant, budgeted context."""
        successful = [
            {"tool": o["tool"], "result": o["result"]}
            for o in state.get("observations", [])
            if o.get("ok")
        ]
        rule_terms = tuple(
            word
            for rule in self.rulebook.rules
            for word in re.split(r"[^a-zA-Z]+", rule.title)
            if len(word) > 2
        )
        result = self.filter.apply(state["query"], successful, extra_terms=rule_terms)
        logger.info(
            "Relevance filter: %d -> %d tokens (-%.1f%%)",
            result.tokens_before,
            result.tokens_after,
            result.reduction_pct,
        )
        return {
            "filtered_context": result.context,
            "token_stats": result.summary(),
            "steps": [*state.get("steps", []), "filter"],
        }

    @traceable(name="agent.assess")
    def _assess_node(self, state: ComplianceState) -> dict:
        """Reason over the filtered evidence and rule book to produce a verdict."""
        rules_text = "\n".join(
            f"{r.id} — {r.title}: {r.text}" for r in self.rulebook.rules
        )
        restricted = ", ".join(s.symbol for s in self.rulebook.restricted_securities) or "none"
        system = SystemMessage(
            content=(
                "You are a financial compliance reviewer. Decide whether the scenario "
                "in the question is compliant, using ONLY the evidence and rules "
                'provided. Respond with ONLY JSON: {"status": "compliant"|"violation"'
                '|"needs_review", "rationale": "<concise explanation>", "violations": '
                '["<rule ids or short descriptions>"], "citations": ["<rule ids used>"]}.'
            )
        )
        human = HumanMessage(
            content=(
                f"Compliance rules:\n{rules_text}\n\n"
                f"Restricted securities: {restricted}\n\n"
                f"Evidence (relevance-filtered):\n{state.get('filtered_context', '(none)')}\n\n"
                f"Question: {state['query']}\n\nReturn the JSON verdict."
            )
        )
        verdict = {"status": "needs_review", "rationale": "", "violations": [], "citations": []}
        try:
            parsed = _extract_json(_message_text(self.llm.invoke([system, human])))
            status = str(parsed.get("status", "needs_review")).strip().lower()
            verdict = {
                "status": status if status in VALID_STATUSES else "needs_review",
                "rationale": str(parsed.get("rationale", "")),
                "violations": list(parsed.get("violations", []) or []),
                "citations": list(parsed.get("citations", []) or []),
            }
        except (ValueError, json.JSONDecodeError, AttributeError) as exc:
            logger.warning("Assessment LLM output unparseable (%s).", exc)
            verdict["rationale"] = f"Could not parse a structured verdict: {exc}"
        return {"verdict": verdict, "steps": [*state.get("steps", []), "assess"]}

    # -- heuristic fallback planner ------------------------------------------

    def _heuristic_plan(self, query: str) -> list[dict]:
        """Deterministic fallback plan when the LLM planner output is unusable."""
        plan: list[dict] = []
        stop = {"NAV", "ETF", "AND", "THE", "FUND", "USD", "CEO", "SEC", "ESG"}
        symbols = [
            tok
            for tok in dict.fromkeys(re.findall(r"\b[A-Z]{2,5}\b", query))
            if tok not in stop
        ]
        for symbol in symbols[:3]:
            plan.append({"tool": "get_stock_quote", "arguments": {"symbol": symbol}})
            plan.append({"tool": "get_company_profile", "arguments": {"symbol": symbol}})
        if self.principal.has_scope("compliance:read"):
            plan.append({"tool": "list_restricted_securities", "arguments": {}})
            lowered = query.lower()
            for fund in self.rulebook.fund_names():
                if fund.lower() in lowered:
                    plan.append({"tool": "get_position_limits", "arguments": {"fund": fund}})
        return plan

    # -- public API -----------------------------------------------------------

    def review(self, query: str) -> ComplianceReport:
        """Run the full compliance review graph for ``query``."""
        if not query or not query.strip():
            raise ValueError("Query must not be empty.")
        final: ComplianceState = self._graph.invoke({"query": query.strip(), "steps": []})
        verdict = final.get("verdict", {})
        return ComplianceReport(
            query=query.strip(),
            status=verdict.get("status", "needs_review"),
            rationale=verdict.get("rationale", ""),
            violations=list(verdict.get("violations", [])),
            citations=list(verdict.get("citations", [])),
            tool_calls=[
                {"tool": o["tool"], "arguments": o["arguments"], "ok": o["ok"]}
                for o in final.get("observations", [])
            ],
            token_stats=final.get("token_stats", {}),
            steps=final.get("steps", []),
        )
