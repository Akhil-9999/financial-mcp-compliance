"""Tests for OAuth 2.0 token issuance and validation."""

from __future__ import annotations

import pytest

from finmcp.auth.oauth import OAuthError, OAuthService, TokenError
from finmcp.config import Settings


def test_issue_and_validate_round_trip() -> None:
    service = OAuthService()
    token = service.issue_token("analyst-client", "analyst-secret")
    assert token.token_type == "Bearer"
    assert token.expires_in > 0

    principal = service.validate_token(token.access_token)
    assert principal.role == "analyst"
    assert "market_data:read" in principal.scopes


def test_compliance_client_gets_compliance_scope() -> None:
    service = OAuthService()
    token = service.issue_token("compliance-client", "compliance-secret")
    principal = service.validate_token(token.access_token)
    assert "compliance:read" in principal.scopes


def test_issue_token_wrong_secret_rejected() -> None:
    with pytest.raises(OAuthError):
        OAuthService().issue_token("analyst-client", "wrong-secret")


def test_issue_token_unknown_client_rejected() -> None:
    with pytest.raises(OAuthError):
        OAuthService().issue_token("ghost-client", "whatever")


def test_unsupported_grant_type_rejected() -> None:
    with pytest.raises(OAuthError):
        OAuthService().issue_token("analyst-client", "analyst-secret", grant_type="password")


def test_validate_malformed_token_rejected() -> None:
    with pytest.raises(TokenError):
        OAuthService().validate_token("this.is.not.a.jwt")


def test_validate_empty_token_rejected() -> None:
    with pytest.raises(TokenError):
        OAuthService().validate_token("")


def test_token_signed_with_other_secret_rejected() -> None:
    issuer = OAuthService(settings=Settings(jwt_secret="secret-one"))
    verifier = OAuthService(settings=Settings(jwt_secret="secret-two"))
    token = issuer.issue_token("analyst-client", "analyst-secret")
    with pytest.raises(TokenError):
        verifier.validate_token(token.access_token)
