"""CLI: run the LangGraph compliance agent on a query.

  python -m scripts.run_agent "Can the Growth Fund add 60,000 shares of AAPL?"

Requires ANTHROPIC_API_KEY. Prints the compliance verdict, the tools the agent
called, and the relevance-filter token accounting.
"""

from __future__ import annotations

import json
import sys

from finmcp.agent.graph import ComplianceAgent
from finmcp.config import get_settings


def main() -> int:
    query = " ".join(sys.argv[1:]).strip()
    if not query:
        print('Usage: python -m scripts.run_agent "<compliance question>"', file=sys.stderr)
        return 1
    if not get_settings().anthropic_api_key:
        print("ANTHROPIC_API_KEY is not set; the compliance agent needs it.", file=sys.stderr)
        return 1

    print(f"Reviewing: {query}\n")
    agent = ComplianceAgent()
    report = agent.review(query)

    print("=" * 68)
    print(f"  VERDICT: {report.status.upper()}")
    print("=" * 68)
    print(f"  Rationale: {report.rationale}")
    if report.violations:
        print(f"  Violations: {', '.join(report.violations)}")
    if report.citations:
        print(f"  Citations: {', '.join(report.citations)}")
    print(f"  Tools called: {', '.join(c['tool'] for c in report.tool_calls) or 'none'}")
    print(f"  Pipeline steps: {' -> '.join(report.steps)}")
    if report.token_stats:
        print(f"  Relevance filter: {json.dumps(report.token_stats)}")
    print("=" * 68)
    return 0


if __name__ == "__main__":
    sys.exit(main())
