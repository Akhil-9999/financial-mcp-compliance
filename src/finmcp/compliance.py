"""Compliance rule book.

Loads ``data/compliance_rules.yaml`` into typed models shared by the
compliance-scoped MCP tools and the LangGraph compliance agent.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel

from finmcp.config import DATA_DIR


class RestrictedSecurity(BaseModel):
    """A security the firm may not initiate or increase a position in."""

    symbol: str
    reason: str
    since: str


class PositionLimit(BaseModel):
    """Per-fund concentration limits."""

    fund: str
    max_single_position_pct: float
    max_sector_pct: float


class DisclosureThresholds(BaseModel):
    """Regulatory disclosure trigger thresholds."""

    beneficial_ownership_pct: float
    large_trader_volume: int


class ComplianceRule(BaseModel):
    """A single human-readable compliance rule."""

    id: str
    title: str
    text: str


class ComplianceRuleBook(BaseModel):
    """The full set of compliance rules and reference data."""

    restricted_securities: list[RestrictedSecurity]
    position_limits: list[PositionLimit]
    disclosure_thresholds: DisclosureThresholds
    rules: list[ComplianceRule]

    def is_restricted(self, symbol: str) -> RestrictedSecurity | None:
        """Return the restriction record for ``symbol``, or None if unrestricted."""
        sym = symbol.strip().upper()
        return next((r for r in self.restricted_securities if r.symbol.upper() == sym), None)

    def position_limit_for(self, fund: str) -> PositionLimit | None:
        """Return the position limits for ``fund`` (case-insensitive), or None."""
        name = fund.strip().lower()
        return next((p for p in self.position_limits if p.fund.lower() == name), None)

    def fund_names(self) -> list[str]:
        """Return the names of all funds with configured limits."""
        return [p.fund for p in self.position_limits]


def load_rulebook(path: Path | None = None) -> ComplianceRuleBook:
    """Load and validate the compliance rule book from YAML."""
    rules_path = Path(path) if path else DATA_DIR / "compliance_rules.yaml"
    raw = yaml.safe_load(rules_path.read_text(encoding="utf-8"))
    # Collapse YAML folded-scalar whitespace in rule text.
    for rule in raw.get("rules", []):
        rule["text"] = " ".join(rule["text"].split())
    return ComplianceRuleBook(**raw)


@lru_cache
def get_rulebook() -> ComplianceRuleBook:
    """Return a cached :class:`ComplianceRuleBook`."""
    return load_rulebook()
