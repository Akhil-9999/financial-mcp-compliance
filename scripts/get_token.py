"""CLI: mint an OAuth 2.0 access token for a registered demo client.

  python -m scripts.get_token                 # defaults to analyst-client
  python -m scripts.get_token compliance-client

The token is signed with the same JWT secret the MCP server validates against,
so it can be used as a bearer token on the /mcp HTTP transport.
"""

from __future__ import annotations

import sys

from finmcp.auth.oauth import DEFAULT_CLIENTS, OAuthError, get_oauth_service
from finmcp.auth.rbac import scopes_for_role


def main() -> int:
    client_id = sys.argv[1] if len(sys.argv) > 1 else "analyst-client"
    client = DEFAULT_CLIENTS.get(client_id)
    if client is None:
        print(f"Unknown client '{client_id}'. Registered demo clients:", file=sys.stderr)
        for cid, c in DEFAULT_CLIENTS.items():
            print(f"  {cid}  (role: {c.role})", file=sys.stderr)
        return 1

    try:
        token = get_oauth_service().issue_token(client.client_id, client.client_secret)
    except OAuthError as exc:
        print(f"Token issuance failed: {exc}", file=sys.stderr)
        return 1

    print(f"client_id   : {client.client_id}")
    print(f"role        : {client.role}")
    print(f"scopes      : {', '.join(sorted(scopes_for_role(client.role)))}")
    print(f"expires_in  : {token.expires_in}s")
    print(f"token_type  : {token.token_type}")
    print(f"access_token: {token.access_token}")
    print()
    print("Use it with:  Authorization: Bearer <access_token>")
    return 0


if __name__ == "__main__":
    sys.exit(main())
