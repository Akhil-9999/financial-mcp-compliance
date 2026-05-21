"""Relevance-filter token-usage benchmark.

Reproduces the context-overflow fix: it gathers the (deliberately over-fetched)
tool observations a compliance review collects, then measures the observation
context size with the relevance filter OFF vs. ON. Fully deterministic — uses
the mock data provider and no model calls — so the reported reduction is stable.

CI gate: the overall token reduction must clear MIN_REDUCTION_PCT.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from finmcp.agent.relevance_filter import RelevanceFilter
from finmcp.compliance import get_rulebook
from finmcp.config import get_settings
from finmcp.tools import financial_tools as ft

RESULTS_DIR = Path(__file__).resolve().parent.parent / "eval_results"
MIN_REDUCTION_PCT = 15.0

# Each scenario is a compliance question plus the evidence-gathering tool calls a
# compliance agent makes. Reviews pull full quotes, profiles, financials, and
# dividend histories even though only a few fields bear on the question — the
# verbose remainder is exactly what the relevance filter prunes.
SCENARIOS: list[dict] = [
    {
        "query": "Can the Growth Fund add 60,000 shares of AAPL without breaching its position limits?",
        "calls": [
            ("get_stock_quote", {"symbol": "AAPL"}),
            ("get_company_profile", {"symbol": "AAPL"}),
            ("get_company_financials", {"symbol": "AAPL"}),
            ("get_dividend_history", {"symbol": "AAPL"}),
            ("list_restricted_securities", {}),
            ("get_position_limits", {"fund": "Growth Fund"}),
        ],
    },
    {
        "query": "Is it compliant for the ESG Fund to hold a position in TSLA?",
        "calls": [
            ("get_stock_quote", {"symbol": "TSLA"}),
            ("get_company_profile", {"symbol": "TSLA"}),
            ("get_company_financials", {"symbol": "TSLA"}),
            ("get_dividend_history", {"symbol": "TSLA"}),
            ("list_restricted_securities", {}),
            ("get_position_limits", {"fund": "ESG Fund"}),
        ],
    },
    {
        "query": "Does increasing the Balanced Fund's NVDA stake risk breaching the sector concentration limit?",
        "calls": [
            ("get_stock_quote", {"symbol": "NVDA"}),
            ("get_company_profile", {"symbol": "NVDA"}),
            ("get_company_financials", {"symbol": "NVDA"}),
            ("get_dividend_history", {"symbol": "NVDA"}),
            ("list_restricted_securities", {}),
            ("get_position_limits", {"fund": "Balanced Fund"}),
        ],
    },
    {
        "query": "Review whether the Income Fund may initiate a new position in XOM.",
        "calls": [
            ("get_stock_quote", {"symbol": "XOM"}),
            ("get_company_profile", {"symbol": "XOM"}),
            ("get_company_financials", {"symbol": "XOM"}),
            ("get_dividend_history", {"symbol": "XOM"}),
            ("list_restricted_securities", {}),
            ("get_position_limits", {"fund": "Income Fund"}),
        ],
    },
]


def gather_observations(calls: list[tuple[str, dict]]) -> list[dict]:
    """Execute the scenario's tool calls and collect their raw observations."""
    observations: list[dict] = []
    for tool_name, args in calls:
        fn = getattr(ft, tool_name)
        try:
            result = fn(**args)
        except Exception as exc:  # noqa: BLE001 - record failures as observations
            result = {"error": f"{type(exc).__name__}: {exc}"}
        observations.append({"tool": tool_name, "result": result})
    return observations


def _rule_terms() -> tuple[str, ...]:
    """Compliance-rule keywords fed to the filter as extra relevance terms."""
    rulebook = get_rulebook()
    return tuple(
        word
        for rule in rulebook.rules
        for word in re.split(r"[^a-zA-Z]+", rule.title)
        if len(word) > 2
    )


def run_benchmark(relevance_filter: RelevanceFilter) -> dict:
    """Run every scenario and aggregate the token reduction."""
    rule_terms = _rule_terms()
    rows: list[dict] = []
    total_before = total_after = 0

    for scenario in SCENARIOS:
        observations = gather_observations(scenario["calls"])
        result = relevance_filter.apply(scenario["query"], observations, extra_terms=rule_terms)
        total_before += result.tokens_before
        total_after += result.tokens_after
        rows.append(
            {
                "query": scenario["query"],
                "tokens_before": result.tokens_before,
                "tokens_after": result.tokens_after,
                "reduction_pct": result.reduction_pct,
                "facts_kept": len(result.kept),
                "facts_dropped": len(result.dropped),
            }
        )

    overall = round((total_before - total_after) / total_before * 100, 1) if total_before else 0.0
    return {
        "scenarios": rows,
        "total_tokens_before": total_before,
        "total_tokens_after": total_after,
        "overall_reduction_pct": overall,
        "passed": overall >= MIN_REDUCTION_PCT,
    }


def main() -> int:
    settings = get_settings()
    relevance_filter = RelevanceFilter(
        token_budget=settings.relevance_token_budget,
        min_score=settings.relevance_min_score,
    )
    report = run_benchmark(relevance_filter)

    print("\n" + "=" * 68)
    print("  RELEVANCE-FILTER TOKEN-USAGE BENCHMARK")
    print("=" * 68)
    print(f"  {'SCENARIO':<40}{'BEFORE':>8}{'AFTER':>8}{'CUT':>10}")
    print("-" * 68)
    for row in report["scenarios"]:
        print(
            f"  {row['query'][:38]:<40}{row['tokens_before']:>8}"
            f"{row['tokens_after']:>8}{row['reduction_pct']:>9.1f}%"
        )
    print("-" * 68)
    print(
        f"  {'OVERALL':<40}{report['total_tokens_before']:>8}"
        f"{report['total_tokens_after']:>8}{report['overall_reduction_pct']:>9.1f}%"
    )
    print("=" * 68)
    verdict = "PASSED" if report["passed"] else f"FAILED — below {MIN_REDUCTION_PCT}%"
    print(f"  GATE: {verdict}")
    print("=" * 68 + "\n")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "relevance_filter_results.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
