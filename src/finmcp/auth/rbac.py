"""Role-based access control: roles, scopes, and enforcement."""

from __future__ import annotations

from finmcp.auth.principal import Principal

# ---- Scopes ----------------------------------------------------------------
SCOPE_MARKET_DATA = "market_data:read"
SCOPE_REFERENCE_DATA = "reference_data:read"
SCOPE_FUNDAMENTALS = "fundamentals:read"
SCOPE_COMPLIANCE = "compliance:read"

ALL_SCOPES: frozenset[str] = frozenset(
    {SCOPE_MARKET_DATA, SCOPE_REFERENCE_DATA, SCOPE_FUNDAMENTALS, SCOPE_COMPLIANCE}
)

# ---- Roles -> scope sets ---------------------------------------------------
ROLE_SCOPES: dict[str, frozenset[str]] = {
    # Market data only — e.g. a public price ticker.
    "readonly": frozenset({SCOPE_MARKET_DATA}),
    # A research analyst: prices, reference data, and fundamentals.
    "analyst": frozenset({SCOPE_MARKET_DATA, SCOPE_REFERENCE_DATA, SCOPE_FUNDAMENTALS}),
    # A compliance officer: everything, including the compliance scope.
    "compliance_officer": ALL_SCOPES,
    # The automated compliance agent's service account.
    "service_agent": ALL_SCOPES,
}


class AuthorizationError(Exception):
    """Raised when a principal lacks the scope required for an action."""


def scopes_for_role(role: str) -> frozenset[str]:
    """Return the scope set granted to ``role``.

    Raises:
        AuthorizationError: If ``role`` is not a known role.
    """
    if role not in ROLE_SCOPES:
        known = ", ".join(sorted(ROLE_SCOPES))
        raise AuthorizationError(f"Unknown role '{role}'. Known roles: {known}.")
    return ROLE_SCOPES[role]


def known_roles() -> list[str]:
    """Return all configured role names."""
    return sorted(ROLE_SCOPES)


def check_scope(principal: Principal | None, scope: str) -> None:
    """Assert that ``principal`` is present and holds ``scope``.

    Raises:
        AuthorizationError: If there is no principal or it lacks the scope.
    """
    if principal is None:
        raise AuthorizationError("Unauthenticated: a valid access token is required.")
    if not principal.has_scope(scope):
        raise AuthorizationError(
            f"Principal '{principal.subject}' (role '{principal.role}') is missing "
            f"the required scope '{scope}'."
        )
