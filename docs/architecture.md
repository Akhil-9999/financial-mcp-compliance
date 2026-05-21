# Architecture

## Two paired components

The project is one repository with two components that share a tool layer:

1. **The Financial Data MCP server** — an MCP server exposing financial data
   tools to any MCP client, behind OAuth 2.0 authentication and RBAC.
2. **The compliance agent** — a LangGraph agent that consumes those tools to
   review financial scenarios against a compliance rule book.

They are "paired" because they are built on one shared, RBAC-enforced tool
registry (`src/finmcp/tools/registry.py`). The MCP server publishes that
registry over the MCP protocol; the agent reaches it in-process through a
gateway that enforces the identical scopes.

```
                         ┌──────────────────────────────────┐
   external MCP client ─>│  FastAPI app  (server/app.py)     │
   (Claude Desktop, IDE) │   POST /oauth/token  (OAuth 2.0)  │
                         │   /mcp  ── MCP transport ─────────┼─┐
                         └──────────────────────────────────┘ │
                                                               ▼
   compliance agent ──> ToolGateway ──────────────>  shared tool registry
   (LangGraph)          (RBAC enforced)              (8 financial tools)
                                                          │
                                                          ▼
                                              provider: mock | yfinance
```

## The tool layer

Eight financial tools are defined once in `src/finmcp/tools/`:

- Market data: `get_stock_quote`, `get_price_history`
- Reference data: `get_company_profile`, `search_symbols`
- Fundamentals: `get_company_financials`, `get_dividend_history`
- Compliance: `list_restricted_securities`, `get_position_limits`

Each tool is a `ToolSpec` carrying the callable, a required RBAC scope, and
**two** descriptions — `naive` and `precise`. Keeping both in the codebase makes
the description quality auditable and lets the eval measure its effect directly.

Tools read from a `FinancialDataProvider`. Two implementations exist: a
deterministic `MockProvider` (offline, used for tests and evals) and a
`YFinanceProvider` (live market data). The provider is selected by the
`DATA_PROVIDER` setting.

## Authentication and authorization

`POST /oauth/token` implements the OAuth 2.0 client-credentials grant and
returns a signed JWT. Each registered client maps to a role; each role maps to a
set of scopes (`src/finmcp/auth/rbac.py`):

| Role               | Scopes                                                   |
|--------------------|----------------------------------------------------------|
| readonly           | market_data:read                                         |
| analyst            | market_data, reference_data, fundamentals                |
| compliance_officer | all, including compliance:read                           |
| service_agent      | all (the compliance agent's service account)             |

Every tool declares the scope it requires. On the HTTP transport the auth
middleware validates the bearer token and binds the resulting `Principal` to the
request context; the tool wrapper then checks the scope. The agent's
`ToolGateway` performs the same check against its service-account principal.

## The compliance agent

The agent is a LangGraph `StateGraph` with four nodes:

1. **plan** — Claude is shown the question and the tool catalog (precise
   descriptions) and selects which tools to call. A deterministic heuristic
   planner is the fallback if the model output is unparseable.
2. **act** — the planned tool calls run through the RBAC `ToolGateway`.
3. **filter** — the relevance filter prunes the tool observations to a token
   budget (see below).
4. **assess** — Claude reasons over the filtered evidence and the compliance
   rule book and returns a structured verdict.

The entire graph is traced to LangSmith when `LANGCHAIN_TRACING_V2=true`.

## The relevance filter

Tool observations are verbose, and a compliance review calls several tools. Step
-level LangSmith traces showed the assessment prompt growing large enough to
risk context overflow. The relevance filter (`agent/relevance_filter.py`) is the
fix: it flattens observations into atomic facts, scores each by lexical
relevance to the question and the active rules, and keeps the highest-scoring
facts within a token budget. It is deterministic, so the savings are
reproducible — see `docs/context-overflow-postmortem.md` and
`eval/relevance_filter_benchmark.py`.

## Evaluation

- `eval/tool_selection_eval.py` measures tool-selection accuracy with naive vs.
  precise descriptions; the CI gate requires precise to clear an accuracy floor
  and beat naive by a margin.
- `eval/relevance_filter_benchmark.py` measures the filter's token reduction; it
  is deterministic and gates CI directly.

## Configuration

All behavior is environment-driven (`.env.example`): the Claude model, the data
provider, JWT settings, and the relevance filter's token budget. The provider
abstraction plus the deterministic mock keeps the whole system runnable and
testable offline.
