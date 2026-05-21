"""Tests for the compliance rule book."""

from __future__ import annotations

from finmcp.compliance import get_rulebook, load_rulebook


def test_rulebook_loads() -> None:
    rulebook = get_rulebook()
    assert rulebook.rules
    assert rulebook.restricted_securities
    assert rulebook.position_limits


def test_is_restricted_detects_listed_security() -> None:
    rulebook = get_rulebook()
    restriction = rulebook.is_restricted("TSLA")
    assert restriction is not None
    assert restriction.reason


def test_is_restricted_is_case_insensitive() -> None:
    assert get_rulebook().is_restricted("tsla") is not None


def test_is_restricted_returns_none_for_unlisted() -> None:
    assert get_rulebook().is_restricted("AAPL") is None


def test_position_limit_lookup() -> None:
    limit = get_rulebook().position_limit_for("Growth Fund")
    assert limit is not None
    assert limit.max_single_position_pct > 0


def test_position_limit_unknown_fund() -> None:
    assert get_rulebook().position_limit_for("Imaginary Fund") is None


def test_fund_names_listed() -> None:
    names = get_rulebook().fund_names()
    assert "Growth Fund" in names
    assert "ESG Fund" in names


def test_rules_have_well_formed_ids() -> None:
    for rule in get_rulebook().rules:
        assert rule.id.startswith("RULE-")
        assert rule.title and rule.text


def test_load_rulebook_returns_fresh_instance() -> None:
    # load_rulebook bypasses the cache and re-reads the YAML.
    assert load_rulebook().rules
