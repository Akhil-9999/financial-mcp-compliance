"""Authentication and authorization: OAuth 2.0, JWTs, principals, and RBAC."""

from finmcp.auth.oauth import (
    DEFAULT_CLIENTS,
    OAuthError,
    OAuthService,
    TokenError,
    TokenResponse,
    get_oauth_service,
    local_dev_principal,
)
from finmcp.auth.principal import (
    Principal,
    get_current_principal,
    principal_context,
    set_current_principal,
)
from finmcp.auth.rbac import (
    ALL_SCOPES,
    ROLE_SCOPES,
    AuthorizationError,
    check_scope,
    known_roles,
    scopes_for_role,
)

__all__ = [
    "ALL_SCOPES",
    "ROLE_SCOPES",
    "AuthorizationError",
    "DEFAULT_CLIENTS",
    "OAuthError",
    "OAuthService",
    "Principal",
    "TokenError",
    "TokenResponse",
    "check_scope",
    "get_current_principal",
    "get_oauth_service",
    "known_roles",
    "local_dev_principal",
    "principal_context",
    "scopes_for_role",
    "set_current_principal",
]
