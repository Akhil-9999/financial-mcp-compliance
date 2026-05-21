# Postmortem: compliance-agent context overflow

## Summary

The LangGraph compliance agent intermittently produced truncated or low-quality
verdicts on multi-entity questions. Step-level LangSmith traces showed the cause:
the assessment prompt was being flooded with raw tool output, crowding out the
model's reasoning budget and, on the largest questions, overflowing the context
window. The fix was a deterministic **relevance filter** inserted between
evidence gathering and assessment. It reduces observation-context tokens by
**~28%** on the benchmark scenarios and removes the overflow entirely.

## How it was found

LangSmith tracing is wired into the agent, so every run produces a step-level
trace: `plan → act → filter → assess`, with token counts on each step.

Inspecting traces for the failing runs showed a clear pattern:

- The `act` step returned six tool observations (quote, profile, financials,
  dividends, restricted list, position limits).
- Each observation was serialized in full and concatenated into the `assess`
  prompt. The `assess` input was dominated by data the verdict never used:
  multi-paragraph company descriptions, every historical dividend record,
  balance-sheet line items, employee counts, currency codes.
- On questions involving two or three securities, the `assess` input crossed the
  point where answer quality visibly degraded.

The trace made the waste obvious in a way that aggregate metrics did not: most
of the `assess` token budget was boilerplate.

## Root cause

The agent had no step between gathering observations and reasoning over them.
"Call tools, then put everything in the prompt" works for one small tool call
and fails predictably as the number and verbosity of tool calls grow. The
context window is a shared, finite resource, and nothing was managing it.

## The fix

A `filter` node was added to the graph, between `act` and `assess`
(`src/finmcp/agent/relevance_filter.py`). It:

1. Flattens every tool observation into atomic, leaf-level facts.
2. Scores each fact by lexical overlap with the question and the active
   compliance-rule keywords.
3. Keeps the highest-scoring facts up to a configurable token budget
   (`RELEVANCE_TOKEN_BUDGET`, default 420) and drops the rest.

The filter is deterministic — no model calls — so its behavior and its savings
are reproducible and unit-tested.

## Measured impact

`eval/relevance_filter_benchmark.py` runs four representative compliance reviews
and measures the observation-context size with the filter off vs. on:

| Scenario                                   | Before | After | Reduction |
|--------------------------------------------|-------:|------:|----------:|
| Growth Fund — add AAPL                      |    553 |   382 |     30.9% |
| ESG Fund — hold TSLA                        |    455 |   380 |     16.5% |
| Balanced Fund — increase NVDA               |    553 |   382 |     30.9% |
| Income Fund — initiate XOM                  |    549 |   378 |     31.1% |
| **Overall**                                 | **2110** | **1522** | **27.9%** |

Beyond the token reduction, capping the context with a hard budget means the
`assess` prompt size no longer scales with the number of tool calls, which is
what removed the overflow failure mode.

## Follow-ups

- Score facts with embeddings rather than lexical overlap for better recall on
  paraphrased questions.
- Make the token budget adaptive to the model's context window.
- Emit a LangSmith metric for `tokens_before/after` on every run so regressions
  in filter effectiveness are caught automatically.
