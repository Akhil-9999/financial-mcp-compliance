"""Tests for the relevance filter (the context-overflow fix)."""

from __future__ import annotations

from finmcp.agent.relevance_filter import FilterResult, RelevanceFilter, estimate_tokens

OBSERVATIONS = [
    {
        "tool": "get_stock_quote",
        "result": {"symbol": "AAPL", "price": 212.45, "volume": 48213900, "currency": "USD"},
    },
    {
        "tool": "get_company_financials",
        "result": {
            "symbol": "AAPL",
            "revenue": 391035000000,
            "net_income": 93736000000,
            "eps": 6.08,
            "fiscal_year": 2024,
        },
    },
]


def test_estimate_tokens() -> None:
    assert estimate_tokens("") == 0
    assert estimate_tokens("abcd") == 1
    assert estimate_tokens("a" * 40) == 10


def test_flatten_produces_leaf_facts() -> None:
    facts = RelevanceFilter().flatten(OBSERVATIONS)
    assert facts
    assert any("price" in f.text for f in facts)
    assert any("revenue" in f.text for f in facts)


def test_apply_returns_filter_result() -> None:
    result = RelevanceFilter(token_budget=10_000).apply("AAPL stock price", OBSERVATIONS)
    assert isinstance(result, FilterResult)
    assert result.tokens_before > 0


def test_generous_budget_keeps_everything() -> None:
    result = RelevanceFilter(token_budget=10_000, min_score=0.0).apply("AAPL price", OBSERVATIONS)
    assert result.tokens_after == result.tokens_before
    assert not result.dropped


def test_tight_budget_trims_context() -> None:
    result = RelevanceFilter(token_budget=12, min_score=0.0).apply("AAPL price", OBSERVATIONS)
    assert result.tokens_after <= result.tokens_before
    assert result.reduction_pct > 0
    assert result.dropped


def test_relevant_facts_survive_trimming() -> None:
    # With a tight budget, the query-relevant 'price' fact should be kept.
    result = RelevanceFilter(token_budget=14, min_score=0.0).apply("price", OBSERVATIONS)
    assert any("price" in f.text for f in result.kept)


def test_min_score_floor_drops_irrelevant_facts() -> None:
    result = RelevanceFilter(token_budget=10_000, min_score=0.5).apply("price", OBSERVATIONS)
    assert result.dropped  # zero-overlap facts fall below the floor


def test_empty_observations_yield_no_reduction() -> None:
    result = RelevanceFilter().apply("anything", [])
    assert result.tokens_before == 0
    assert result.reduction_pct == 0.0


def test_summary_shape() -> None:
    summary = RelevanceFilter(token_budget=12).apply("AAPL price", OBSERVATIONS).summary()
    assert set(summary) == {
        "tokens_before",
        "tokens_after",
        "reduction_pct",
        "facts_kept",
        "facts_dropped",
    }
