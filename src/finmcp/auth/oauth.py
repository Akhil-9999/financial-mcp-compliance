"""OAuth 2.0 client-credentials authentication with signed JWT access tokens."""

from __future__ import annotations

import secrets
import time
import uuid
from dataclasses import dataclass
from functools import lru_cache

import jwt
from pydantic import BaseModel

from finmcp.auth.principal import Principal
from finmcp.auth.rbac import scopes_for_role
from finmcp.config import Settings, get_settings


class OAuthError(Exception):
    """Raised when client credentials or the grant request are invalid."""


class TokenError(Exception):
    """Raised when an access token is missing, malformed, or expired."""


@dataclass(frozen=True)
class OAuthClient:
    """A registered OAuth 2.0 client (machine identity)."""

    client_id: str
    client_secret: str
    subject: str
    role: str


class TokenResponse(BaseModel):
    """An OAuth 2.0 token endpoint response."""

    access_token: str
    token_type: str = "Bearer"
    expires_in: int
    scope: str


# Demo client registry. In production this would be a database of clients with
# hashed secrets; here the secrets are clearly dev-only placeholders.
DEFAULT_CLIENTS: dict[str, OAuthClient] = {
    client.client_id: client
    for client in (
        OAuthClient("readonly-client", "readonly-secret", "svc:readonly", "readonly"),
        OAuthClient("analyst-client", "analyst-secret", "svc:analyst", "analyst"),
        OAuthClient("compliance-client", "compliance-secret", "svc:compliance", "compliance_officer"),
        OAuthClient("agent-client", "agent-secret", "svc:compliance-agent", "service_agent"),
    )
}


class OAuthService:
    """Issues and validates OAuth 2.0 client-credentials access tokens."""

    def __init__(
        self,
        settings: Settings | None = None,
        clients: dict[str, OAuthClient] | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.clients = clients if clients is not None else DEFAULT_CLIENTS

    def issue_token(
        self,
        client_id: str,
        client_secret: str,
        grant_type: str = "client_credentials",
    ) -> TokenResponse:
        """Issue an access token for valid client credentials.

        Raises:
            OAuthError: On an unsupported grant type or invalid credentials.
        """
        if grant_type != "client_credentials":
            raise OAuthError(f"Unsupported grant_type '{grant_type}'.")

        client = self.clients.get(client_id)
        # Constant-time secret comparison; still reject unknown clients.
        secret_ok = client is not None and secrets.compare_digest(
            client.client_secret, client_secret
        )
        if client is None or not secret_ok:
            raise OAuthError("Invalid client credentials.")

        scopes = scopes_for_role(client.role)
        scope_str = " ".join(sorted(scopes))
        now = int(time.time())
        ttl = self.settings.access_token_ttl_seconds
        payload = {
            "iss": self.settings.jwt_issuer,
            "sub": client.subject,
            "role": client.role,
            "scope": scope_str,
            "iat": now,
            "exp": now + ttl,
            "jti": uuid.uuid4().hex,
        }
        token = jwt.encode(payload, self.settings.jwt_secret, algorithm="HS256")
        return TokenResponse(access_token=token, expires_in=ttl, scope=scope_str)

    def validate_token(self, token: str) -> Principal:
        """Decode and verify an access token, returning its :class:`Principal`.

        Raises:
            TokenError: If the token is missing, malformed, or expired.
        """
        if not token:
            raise TokenError("No access token provided.")
        try:
            claims = jwt.decode(
                token,
                self.settings.jwt_secret,
                algorithms=["HS256"],
                issuer=self.settings.jwt_issuer,
            )
        except jwt.PyJWTError as exc:
            raise TokenError(f"Invalid or expired token: {exc}") from exc

        return Principal(
            subject=str(claims.get("sub", "unknown")),
            role=str(claims.get("role", "unknown")),
            scopes=frozenset(str(claims.get("scope", "")).split()),
        )


@lru_cache
def get_oauth_service() -> OAuthService:
    """Return a cached :class:`OAuthService`."""
    return OAuthService()


def local_dev_principal(role: str = "service_agent") -> Principal:
    """Build a Principal for trusted local transports (e.g. the stdio MCP server).

    The stdio transport has no HTTP layer to carry a bearer token, so it runs
    under a configured local identity rather than an OAuth-issued one.
    """
    return Principal(subject="local-dev", role=role, scopes=scopes_for_role(role))
