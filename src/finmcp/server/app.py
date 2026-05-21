"""FastAPI application: the OAuth 2.0 endpoints and the mounted MCP transport.

Layout:
  POST /oauth/token   -> OAuth 2.0 client-credentials token endpoint
  GET  /healthz       -> health probe
  GET  /              -> service banner
  /mcp                -> MCP streamable-HTTP transport (bearer-token protected)

The auth middleware validates the bearer token on MCP requests and binds the
resulting Principal to the request context, where the tools' RBAC checks read it.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import FastAPI, Form, HTTPException, Request, status
from fastapi.responses import JSONResponse

from finmcp import __version__
from finmcp.auth.oauth import OAuthError, TokenError, TokenResponse, get_oauth_service
from finmcp.auth.principal import reset_current_principal, set_current_principal
from finmcp.server.mcp_server import build_mcp_server

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
logger = logging.getLogger("finmcp.server")

# Build the MCP server and its streamable-HTTP ASGI app once at import time.
_mcp = build_mcp_server()
_mcp_app = _mcp.streamable_http_app()


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Run the MCP streamable-HTTP session manager for the app's lifetime."""
    async with _mcp.session_manager.run():
        logger.info("MCP transport ready at /mcp")
        yield


def _extract_bearer(request: Request) -> str:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        return ""
    return header[7:].strip()


def create_app() -> FastAPI:
    """Application factory."""
    app = FastAPI(
        title="Financial Data MCP Server",
        description="OAuth 2.0 + RBAC-scoped MCP server wrapping financial data APIs.",
        version=__version__,
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def authenticate_mcp(request: Request, call_next):
        """Validate the OAuth bearer token on MCP requests; bind the Principal."""
        if not request.url.path.startswith("/mcp"):
            return await call_next(request)

        token = _extract_bearer(request)
        try:
            principal = get_oauth_service().validate_token(token)
        except TokenError as exc:
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"detail": str(exc)},
                headers={"WWW-Authenticate": "Bearer"},
            )
        reset_token = set_current_principal(principal)
        try:
            return await call_next(request)
        finally:
            reset_current_principal(reset_token)

    @app.post("/oauth/token", response_model=TokenResponse, tags=["oauth"])
    def issue_token(
        grant_type: Annotated[str, Form()],
        client_id: Annotated[str, Form()],
        client_secret: Annotated[str, Form()],
    ) -> TokenResponse:
        """OAuth 2.0 token endpoint (client-credentials grant)."""
        try:
            return get_oauth_service().issue_token(client_id, client_secret, grant_type)
        except OAuthError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    @app.get("/healthz", tags=["system"])
    def healthz() -> dict:
        """Health probe."""
        return {"status": "ok", "version": __version__}

    @app.get("/", tags=["system"])
    def root() -> dict:
        """Service banner."""
        return {
            "service": "Financial Data MCP Server",
            "version": __version__,
            "token_endpoint": "/oauth/token",
            "mcp_endpoint": "/mcp",
        }

    # Mounted last so the explicit routes above take precedence. The MCP
    # streamable-HTTP sub-app serves its endpoint at /mcp.
    app.mount("/", _mcp_app)
    return app


app = create_app()
