# Financial Data MCP Server + Compliance Agent

Production-style AI tooling in two paired parts:

1. **An open-source MCP server** that wraps financial data APIs behind **OAuth 2.0**
   authentication and **RBAC-scoped** tool access. Its tool descriptions are written
   precisely enough that an LLM agent picks the right tool reliably — a
   measurable property, benchmarked in `eval/`.
2. **A LangGraph compliance agent** that consumes those tools to review financial
   scenarios against a compliance rule set. It is fully instrumented for
   **LangSmith** tracing, and includes a **relevance filter** that fixes a
   context-overflow failure mode found through step-level traces.

```
                 OAuth 2.0  +  RBAC scopes
                        │
   MCP client ──────────▼──────────────┐
   (Claude Desktop,                    │   ┌────────────────────┐
    IDE agents, ...) ──>  MCP Server ──┼──>│ financial tools     │
                                       │   │  get_stock_quote    │
   LangGraph         ToolGateway ──────┘   │  get_company_...    │──> yfinance
   compliance agent  (same tools,          │  list_restricted_...│    or mock
                      RBAC enforced)       └────────────────────┘
                        │
                   relevance filter ──> Claude ──> compliance verdict
                        │
                   LangSmith traces
```

## Why this exists

Agents are only as good as the tools they can choose between. Two failure modes
show up constantly in agentic systems, and this project addresses both head-on:

- **Tool mis-selection.** When tool descriptions are vague, the LLM picks the
  wrong tool. Tightening the descriptions is the cheapest, highest-leverage fix.
  `eval/tool_selection_eval.py` quantifies it: on the bundled query set, precise
  descriptions raised tool-selection accuracy from ~65% (naive descriptions) to
  ~91%.
- **Context overflow.** Tool outputs are verbose. Dumping every raw observation
  into the prompt bloats context, raises cost, and eventually overflows the
  window. Step-level LangSmith traces made this visible; the fix is a relevance
  filter that keeps only observations pertinent to the query and the compliance
  rules in scope. On the bundled scenarios it cuts observation tokens ~28%.

## Components

### MCP server (`src/finmcp/server`)

- Built on the **MCP Python SDK** (`FastMCP`).
- Exposes financial data tools over both **stdio** (for desktop MCP clients) and
  **streamable HTTP** (mounted in a FastAPI app).
- Every tool is guarded by an **RBAC scope**; the caller's scopes come from a
  validated OAuth 2.0 access token.
- Tool descriptions live in `src/finmcp/tools/descriptions.py` in two variants —
  `naive` and `precise` — so the difference is auditable and testable.

### OAuth 2.0 + RBAC (`src/finmcp/auth`)

- `client_credentials` grant at `POST /oauth/token`, issuing signed JWT access
  tokens with scoped, time-limited claims.
- Roles map to scope sets (`analyst`, `compliance_officer`, `service_agent`,
  `readonly`); tools declare the scope they require.

### Compliance agent (`src/finmcp/agent`)

- A **LangGraph** state machine: `plan → act → filter → assess → finalize`.
- Calls financial tools through an RBAC-enforcing `ToolGateway`.
- The `filter` node runs the **relevance filter** before the LLM reasons, so the
  assessment prompt stays small.
- Reviews scenarios against `data/compliance_rules.yaml` (restricted securities,
  position limits, sector-concentration limits, disclosure thresholds).
- LangSmith tracing is enabled automatically when `LANGCHAIN_TRACING_V2=true`.

## Tech stack

Python 3.11 · MCP SDK · LangGraph · LangChain · Claude API · LangSmith ·
FastAPI · PyJWT · yfinance · Docker · GitHub Actions

## Quickstart

```bash
cp .env.example .env          # add ANTHROPIC_API_KEY; DATA_PROVIDER defaults to "mock"
make install                  # install package + dev dependencies

# --- MCP server ---
make server                   # OAuth + MCP over HTTP at http://localhost:8080
make token CLIENT=analyst-client      # mint an OAuth 2.0 access token

# --- Compliance agent ---
make agent Q="Can the Growth Fund add 60,000 shares of AAPL?"

# --- Evaluations ---
make eval                     # tool-selection accuracy: naive vs precise
make bench                    # relevance-filter token-usage reduction

# --- Quality ---
make test                     # pytest suite
make lint                     # ruff
```

Run `make help` for the full task list. The default `mock` data provider is fully
offline and deterministic; set `DATA_PROVIDER=yfinance` for live market data.

## Evaluation

Two reproducible evaluations back the claims above:

- **`eval/tool_selection_eval.py`** — for each query in `eval/eval_queries.json`,
  it asks Claude to choose a tool, once with `naive` descriptions and once with
  `precise` descriptions, and reports accuracy for each. The CI gate fails if
  precise accuracy is below threshold or fails to beat naive by a margin.
- **`eval/relevance_filter_benchmark.py`** — measures observation-context token
  counts with the relevance filter on vs. off across a set of scenarios, and
  reports the percentage reduction. Fully deterministic; runs offline.

See [`docs/architecture.md`](docs/architecture.md) and
[`docs/context-overflow-postmortem.md`](docs/context-overflow-postmortem.md).

## Connecting an MCP client

To use the server from a stdio MCP client (e.g. Claude Desktop), add:

```json
{
  "mcpServers": {
    "financial-data": {
      "command": "python",
      "args": ["-m", "scripts.run_server", "--transport", "stdio"]
    }
  }
}
```

## License

MIT — see [LICENSE](LICENSE).
