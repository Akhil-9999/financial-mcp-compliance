"""Tests for the evaluation harness logic (no model calls)."""

from __future__ import annotations

from eval.relevance_filter_benchmark import run_benchmark
from eval.tool_selection_eval import (
    build_catalog,
    check_gate,
    compute_accuracy,
    load_queries,
    parse_tool_choice,
)

from finmcp.agent.relevance_filter import RelevanceFilter


# ---- tool-selection eval -------------------------------------------------- #
def test_compute_accuracy() -> None:
    assert compute_accuracy([{"correct": True}, {"correct": False}]) == 0.5
    assert compute_accuracy([]) == 0.0


def test_check_gate_passes_on_strong_improvement() -> None:
    assert check_gate(naive_accuracy=0.65, precise_accuracy=0.91).passed


def test_check_gate_fails_below_accuracy_floor() -> None:
    outcome = check_gate(naive_accuracy=0.55, precise_accuracy=0.70)
    assert not outcome.passed
    assert outcome.reasons


def test_check_gate_fails_without_improvement() -> None:
    # Precise clears the floor but does not beat naive by the required margin.
    assert not check_gate(naive_accuracy=0.85, precise_accuracy=0.88).passed


def test_parse_tool_choice_exact_match() -> None:
    assert parse_tool_choice("get_stock_quote") == "get_stock_quote"


def test_parse_tool_choice_embedded_in_sentence() -> None:
    assert parse_tool_choice("Use get_dividend_history here.") == "get_dividend_history"


def test_parse_tool_choice_no_match() -> None:
    assert parse_tool_choice("i am not sure") == ""


def test_catalogs_differ_between_variants() -> None:
    assert build_catalog(precise=True) != build_catalog(precise=False)


def test_query_set_is_labelled() -> None:
    queries = load_queries()
    assert len(queries) >= 20
    assert all(q["query"] and q["expected_tool"] for q in queries)


# ---- relevance-filter benchmark ------------------------------------------ #
def test_relevance_benchmark_reduces_tokens() -> None:
    report = run_benchmark(RelevanceFilter(token_budget=420, min_score=0.0))
    assert report["overall_reduction_pct"] > 0
    assert report["passed"]
    assert report["total_tokens_after"] < report["total_tokens_before"]
