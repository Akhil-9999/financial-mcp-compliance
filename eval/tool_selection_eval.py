"""Tool-selection accuracy evaluation: naive vs. precise tool descriptions.

For every query in ``eval_queries.json`` the model is asked to pick the single
best tool, once with vague (``naive``) descriptions and once with the
``precise`` descriptions. The accuracy gap quantifies how much description
quality drives agent tool selection.

CI gate: the precise variant must clear an accuracy floor AND beat the naive
variant by a minimum margin. Requires ANTHROPIC_API_KEY; skips cleanly without it.
"""

from __future__ import annotations

import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from finmcp.config import get_settings
from finmcp.tools import TOOL_REGISTRY, all_tools

EVAL_DIR = Path(__file__).resolve().parent
QUERIES_PATH = EVAL_DIR / "eval_queries.json"
RESULTS_DIR = EVAL_DIR.parent / "eval_results"

# CI gate thresholds.
PRECISE_MIN_ACCURACY = 0.80
MIN_IMPROVEMENT = 0.10


# --------------------------------------------------------------------------- #
# Pure helpers (unit-tested without any API calls)
# --------------------------------------------------------------------------- #
def load_queries(path: Path = QUERIES_PATH) -> list[dict]:
    """Load the labelled tool-selection query set."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return data["queries"] if isinstance(data, dict) else data


def build_catalog(precise: bool) -> str:
    """Render the tool catalog with either precise or naive descriptions."""
    return "\n".join(
        f"- {spec.name}: {spec.description(precise=precise)}" for spec in all_tools()
    )


def parse_tool_choice(response_text: str) -> str:
    """Extract a known tool name from a model response, or '' if none."""
    text = response_text.strip().lower()
    for name in TOOL_REGISTRY:  # exact match first
        if text == name:
            return name
    hits = [name for name in TOOL_REGISTRY if name in text]
    return hits[0] if len(hits) == 1 else (hits[0] if hits else "")


def compute_accuracy(results: list[dict]) -> float:
    """Fraction of results where the predicted tool matched the expected tool."""
    if not results:
        return 0.0
    correct = sum(1 for r in results if r["correct"])
    return round(correct / len(results), 4)


@dataclass
class GateOutcome:
    """Whether the eval cleared the CI gate, with reasons."""

    passed: bool
    reasons: list[str]


def check_gate(naive_accuracy: float, precise_accuracy: float) -> GateOutcome:
    """Apply the CI gate to the two accuracy figures."""
    reasons: list[str] = []
    if precise_accuracy < PRECISE_MIN_ACCURACY:
        reasons.append(
            f"precise accuracy {precise_accuracy:.0%} below floor {PRECISE_MIN_ACCURACY:.0%}"
        )
    improvement = round(precise_accuracy - naive_accuracy, 4)
    if improvement < MIN_IMPROVEMENT:
        reasons.append(
            f"improvement {improvement:+.0%} below required {MIN_IMPROVEMENT:.0%}"
        )
    return GateOutcome(passed=not reasons, reasons=reasons)


# --------------------------------------------------------------------------- #
# Model-backed evaluation
# --------------------------------------------------------------------------- #
def _select_tool(llm, query: str, catalog: str) -> str:
    """Ask the model to pick one tool for ``query`` from ``catalog``."""
    from langchain_core.messages import HumanMessage, SystemMessage

    system = SystemMessage(
        content=(
            "You route a user question to exactly one tool. Reply with ONLY the "
            "tool's name — no punctuation, no explanation."
        )
    )
    human = HumanMessage(content=f"Tools:\n{catalog}\n\nQuestion: {query}\n\nTool name:")
    response = llm.invoke([system, human])
    content = response.content if isinstance(response.content, str) else str(response.content)
    return parse_tool_choice(content)


def run_variant(llm, queries: list[dict], precise: bool) -> dict:
    """Run the full query set under one description variant."""
    catalog = build_catalog(precise=precise)
    label = "precise" if precise else "naive"
    results: list[dict] = []
    for i, item in enumerate(queries, start=1):
        predicted = _select_tool(llm, item["query"], catalog)
        correct = predicted == item["expected_tool"]
        results.append(
            {
                "query": item["query"],
                "expected": item["expected_tool"],
                "predicted": predicted,
                "correct": correct,
            }
        )
        print(f"  [{label}] {i}/{len(queries)} {'OK ' if correct else 'MISS'} {item['query'][:54]}")
    accuracy = compute_accuracy(results)
    return {"variant": label, "accuracy": accuracy, "total": len(results), "results": results}


def main() -> int:
    settings = get_settings()
    if not settings.anthropic_api_key:
        print("ANTHROPIC_API_KEY not set — skipping the tool-selection eval.")
        return 0

    from langchain_anthropic import ChatAnthropic

    llm = ChatAnthropic(
        model=settings.anthropic_model,
        api_key=settings.anthropic_api_key,
        temperature=0.0,
        max_tokens=20,
    )
    queries = load_queries()
    print(f"Tool-selection eval over {len(queries)} queries...\n")

    started = time.perf_counter()
    naive = run_variant(llm, queries, precise=False)
    precise = run_variant(llm, queries, precise=True)
    gate = check_gate(naive["accuracy"], precise["accuracy"])

    print("\n" + "=" * 60)
    print("  TOOL-SELECTION ACCURACY")
    print("=" * 60)
    print(f"  naive descriptions   : {naive['accuracy']:.1%}  ({naive['total']} queries)")
    print(f"  precise descriptions : {precise['accuracy']:.1%}  ({precise['total']} queries)")
    print(f"  improvement          : {precise['accuracy'] - naive['accuracy']:+.1%}")
    print("-" * 60)
    print(f"  GATE: {'PASSED' if gate.passed else 'FAILED — ' + '; '.join(gate.reasons)}")
    print("=" * 60)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "passed": gate.passed,
        "duration_seconds": round(time.perf_counter() - started, 1),
        "naive": naive,
        "precise": precise,
        "improvement": round(precise["accuracy"] - naive["accuracy"], 4),
    }
    (RESULTS_DIR / "tool_selection_results.json").write_text(
        json.dumps(payload, indent=2), encoding="utf-8"
    )
    return 0 if gate.passed else 1


if __name__ == "__main__":
    sys.exit(main())
