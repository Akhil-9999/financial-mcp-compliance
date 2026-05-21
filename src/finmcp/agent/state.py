"""LangGraph state schema and the agent's final report model."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TypedDict


class ComplianceState(TypedDict, total=False):
    """Mutable state threaded through the LangGraph compliance graph.

    Nodes return partial updates; ``total=False`` keeps those partial dicts
    type-correct.
    """

    query: str
    plan: list[dict]               # planned tool calls: [{tool, arguments}]
    observations: list[dict]       # raw tool results from the act node
    filtered_context: str          # relevance-filtered context for the LLM
    token_stats: dict              # relevance-filter token accounting
    verdict: dict                  # compliance verdict from the assess node
    steps: list[str]               # ordered names of executed nodes


@dataclass
class ComplianceReport:
    """The agent's final, serializable output."""

    query: str
    status: str                                  # compliant | violation | needs_review
    rationale: str
    violations: list[str] = field(default_factory=list)
    citations: list[str] = field(default_factory=list)
    tool_calls: list[dict] = field(default_factory=list)
    token_stats: dict = field(default_factory=dict)
    steps: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        """Return a JSON-serializable representation of the report."""
        return {
            "query": self.query,
            "status": self.status,
            "rationale": self.rationale,
            "violations": self.violations,
            "citations": self.citations,
            "tool_calls": self.tool_calls,
            "token_stats": self.token_stats,
            "steps": self.steps,
        }
