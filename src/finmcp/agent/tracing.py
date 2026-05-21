"""LangSmith tracing setup.

LangChain and LangGraph emit traces to LangSmith automatically when
``LANGCHAIN_TRACING_V2=true`` and ``LANGCHAIN_API_KEY`` are present in the
environment. This module just validates and reports that configuration, and
re-exports ``traceable`` for explicitly tracing non-LangChain functions (the
relevance filter and the tool gateway).
"""

from __future__ import annotations

import logging
import os

from langsmith import traceable

logger = logging.getLogger(__name__)

DEFAULT_PROJECT = "financial-compliance-agent"
_TRUTHY = {"1", "true", "yes", "on"}


def configure_tracing() -> bool:
    """Validate LangSmith configuration and return whether tracing is active.

    Step-level traces of this agent are what surfaced the context-overflow
    failure mode that the relevance filter fixes (see
    ``docs/context-overflow-postmortem.md``).
    """
    tracing_on = os.environ.get("LANGCHAIN_TRACING_V2", "").strip().lower() in _TRUTHY
    has_key = bool(os.environ.get("LANGCHAIN_API_KEY", "").strip())

    if tracing_on and has_key:
        os.environ.setdefault("LANGCHAIN_PROJECT", DEFAULT_PROJECT)
        logger.info("LangSmith tracing ENABLED (project=%s)", os.environ["LANGCHAIN_PROJECT"])
        return True
    if tracing_on and not has_key:
        logger.warning("LANGCHAIN_TRACING_V2 is set but LANGCHAIN_API_KEY is missing; tracing off.")
    else:
        logger.info("LangSmith tracing disabled (set LANGCHAIN_TRACING_V2=true + LANGCHAIN_API_KEY).")
    return False


__all__ = ["configure_tracing", "traceable"]
