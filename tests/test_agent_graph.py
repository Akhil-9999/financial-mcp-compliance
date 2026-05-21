"""End-to-end tests for the LangGraph compliance agent.

The Claude model is replaced with a deterministic fake, so the full
plan -> act -> filter -> assess graph is exercised offline.
"""

from __future__ import annotations

import json

import pytest

from finmcp.agent.graph import ComplianceAgent
from finmcp.auth.oauth import local_dev_principal


class _FakeMessage:
    def __init__(self, content: str) -> None:
        self.content = content


class _FakeLLM:
    """Returns a canned plan or verdict depending on the prompt it receives."""

    def __init__(self, plan_response: str, verdict_response: str) -> None:
        self.plan_response = plan_response
        self.verdict_response = verdict_response

    def invoke(self, messages):
        prompt = " ".join(str(getattr(m, "content", m)) for m in messages)
        if "JSON plan" in prompt:
            return _FakeMessage(self.plan_response)
        return _FakeMessage(self.verdict_response)


PLAN = json.dumps(
    {
        "tool_calls": [
            {"tool": "get_stock_quote", "arguments": {"symbol": "AAPL"}},
            {"tool": "list_restricted_securities", "arguments": {}},
            {"tool": "get_position_limits", "arguments": {"fund": "Growth Fund"}},
        ]
    }
)
VERDICT = json.dumps(
    {
        "status": "compliant",
        "rationale": "AAPL is not restricted and the position stays within limits.",
        "violations": [],
        "citations": ["RULE-001", "RULE-002"],
    }
)


def _agent(plan: str = PLAN, verdict: str = VERDICT) -> ComplianceAgent:
    return ComplianceAgent(
        principal=local_dev_principal("service_agent"),
        llm=_FakeLLM(plan, verdict),
    )


def test_agent_runs_full_graph() -> None:
    report = _agent().review("Can the Growth Fund add 60,000 shares of AAPL?")
    assert report.status == "compliant"
    assert report.steps == ["plan", "act", "filter", "assess"]


def test_agent_executes_planned_tools() -> None:
    report = _agent().review("Review AAPL for the Growth Fund.")
    tools = {call["tool"] for call in report.tool_calls}
    assert "get_stock_quote" in tools
    assert "list_restricted_securities" in tools


def test_agent_records_relevance_filter_stats() -> None:
    report = _agent().review("Check AAPL compliance for the Growth Fund.")
    assert "tokens_before" in report.token_stats
    assert "reduction_pct" in report.token_stats


def test_agent_falls_back_to_heuristic_plan() -> None:
    # An unparseable planner response must not break the run.
    report = _agent(plan="this is not json").review("Is AAPL acceptable for the Growth Fund?")
    assert report.steps == ["plan", "act", "filter", "assess"]
    assert report.tool_calls  # heuristic planner still produced calls


def test_agent_normalizes_invalid_verdict_status() -> None:
    report = _agent(verdict=json.dumps({"status": "banana", "rationale": "x"})).review(
        "Check AAPL for the Growth Fund."
    )
    assert report.status == "needs_review"


def test_agent_rejects_empty_query() -> None:
    with pytest.raises(ValueError):
        _agent().review("   ")
