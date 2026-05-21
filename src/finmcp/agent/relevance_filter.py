"""Relevance filter — the fix for the agent's context-overflow failure mode.

Tool observations are verbose. Feeding every raw field into the assessment
prompt bloats the context window, raises cost, and (with enough tool calls)
overflows the model's limit. Step-level LangSmith traces made this visible.

This filter flattens tool observations into atomic "facts", scores each fact for
lexical relevance to the query and the active compliance rules, and keeps only
the facts that clear a relevance threshold and fit a token budget. The dropped
facts are overwhelmingly boilerplate the assessment never needed.

The filter is fully deterministic — no model calls — so its token savings are
reproducible (see ``eval/relevance_filter_benchmark.py``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Common words that carry no retrieval signal.
_STOPWORD_TEXT = (
    "a an the of for to in on at is are be by with and or as it its this that "
    "can could would should may might will from into about over under what which "
    "who whom how when where why do does did has have had"
)
_STOPWORDS: frozenset[str] = frozenset(_STOPWORD_TEXT.split())


def estimate_tokens(text: str) -> int:
    """Approximate the token count of ``text`` (~4 characters per token)."""
    return max(0, (len(text) + 3) // 4) if text else 0


def _terms(text: str) -> set[str]:
    """Extract lowercase, de-stopworded content terms from ``text``."""
    raw = re.split(r"[^a-z0-9]+", text.lower())
    return {w for w in raw if len(w) > 1 and w not in _STOPWORDS}


@dataclass
class Fact:
    """One atomic, leaf-level fact extracted from a tool observation."""

    index: int
    tool: str
    path: str
    text: str
    score: float = 0.0


@dataclass
class FilterResult:
    """The outcome of one relevance-filter pass."""

    query: str
    kept: list[Fact] = field(default_factory=list)
    dropped: list[Fact] = field(default_factory=list)
    context: str = ""
    unfiltered_context: str = ""
    tokens_before: int = 0
    tokens_after: int = 0

    @property
    def reduction_pct(self) -> float:
        """Percentage token reduction versus the unfiltered context."""
        if self.tokens_before == 0:
            return 0.0
        return round((self.tokens_before - self.tokens_after) / self.tokens_before * 100, 1)

    def summary(self) -> dict:
        """A compact, serializable summary of the pass."""
        return {
            "tokens_before": self.tokens_before,
            "tokens_after": self.tokens_after,
            "reduction_pct": self.reduction_pct,
            "facts_kept": len(self.kept),
            "facts_dropped": len(self.dropped),
        }


class RelevanceFilter:
    """Scores and prunes tool observations down to a query-relevant context.

    Facts are ranked by relevance and kept until the token budget is exhausted,
    so the budget is the primary trimming mechanism. ``min_score`` is an optional
    hard floor for stricter filtering.

    Args:
        token_budget: Maximum estimated tokens of context to keep.
        min_score: Minimum normalized relevance score (0-1) for a fact to
            survive. 0.0 disables the floor, leaving the budget as the only
            trimmer.
    """

    def __init__(self, token_budget: int = 420, min_score: float = 0.0) -> None:
        self.token_budget = token_budget
        self.min_score = min_score

    def flatten(self, observations: list[dict]) -> list[Fact]:
        """Flatten tool observations into a flat list of leaf facts.

        Each observation is a dict shaped ``{"tool": str, "result": <json>}``.
        """
        facts: list[Fact] = []
        for obs in observations:
            tool = str(obs.get("tool", "tool"))
            self._walk(tool, tool, obs.get("result"), facts)
        return facts

    def _walk(self, tool: str, path: str, value: object, facts: list[Fact]) -> None:
        if isinstance(value, dict):
            for key, sub in value.items():
                self._walk(tool, f"{path}.{key}", sub, facts)
        elif isinstance(value, list):
            for i, item in enumerate(value):
                self._walk(tool, f"{path}[{i}]", item, facts)
        else:
            facts.append(
                Fact(index=len(facts), tool=tool, path=path, text=f"{path} = {value}")
            )

    def _score(self, facts: list[Fact], query_terms: set[str]) -> None:
        """Score facts by lexical overlap with the query, normalized to 0-1."""
        for fact in facts:
            fact_terms = _terms(fact.text)
            if not fact_terms:
                fact.score = 0.0
                continue
            overlap = len(fact_terms & query_terms)
            # Normalize by sqrt(size) so verbose facts are not unfairly favored.
            fact.score = overlap / (len(fact_terms) ** 0.5)
        peak = max((f.score for f in facts), default=0.0)
        if peak > 0:
            for fact in facts:
                fact.score = round(fact.score / peak, 4)

    def apply(
        self,
        query: str,
        observations: list[dict],
        extra_terms: tuple[str, ...] = (),
    ) -> FilterResult:
        """Filter ``observations`` down to the facts relevant to ``query``.

        Args:
            query: The user's compliance question.
            observations: Raw tool results to filter.
            extra_terms: Extra relevance terms (e.g. compliance-rule keywords).
        """
        facts = self.flatten(observations)
        result = FilterResult(query=query)
        if not facts:
            return result

        query_terms = _terms(query) | {t.lower() for t in extra_terms}
        self._score(facts, query_terms)

        result.unfiltered_context = "\n".join(f.text for f in facts)
        result.tokens_before = estimate_tokens(result.unfiltered_context)

        # Greedily keep the highest-scoring facts within the token budget.
        used = 0
        for fact in sorted(facts, key=lambda f: f.score, reverse=True):
            cost = estimate_tokens(fact.text) + 1  # +1 for the joining newline
            if fact.score >= self.min_score and used + cost <= self.token_budget:
                result.kept.append(fact)
                used += cost
            else:
                result.dropped.append(fact)

        # Present kept facts in their original (tool-grouped) order.
        result.kept.sort(key=lambda f: f.index)
        result.context = "\n".join(f.text for f in result.kept)
        result.tokens_after = estimate_tokens(result.context)
        return result
