"""CLI: run the Financial Data MCP server.

  python -m scripts.run_server --transport stdio            # for desktop MCP clients
  python -m scripts.run_server --transport streamable-http  # raw HTTP transport

The OAuth-protected HTTP deployment is served instead by the FastAPI app
(`uvicorn finmcp.server.app:app`); this script runs the MCP transport directly.
On stdio there is no HTTP layer to carry a bearer token, so a local-dev
principal is bound for the process.
"""

from __future__ import annotations

import argparse
import logging
import sys

from finmcp.auth.oauth import local_dev_principal
from finmcp.auth.principal import set_current_principal
from finmcp.auth.rbac import known_roles
from finmcp.config import get_settings
from finmcp.server.mcp_server import build_mcp_server


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Financial Data MCP server.")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
        help="MCP transport to expose (default: stdio).",
    )
    parser.add_argument(
        "--role",
        default="service_agent",
        choices=known_roles(),
        help="Local-dev role bound for the stdio transport (default: service_agent).",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    mcp = build_mcp_server()

    if args.transport == "stdio":
        set_current_principal(local_dev_principal(args.role))
        logging.info("Starting MCP server on stdio (role=%s)", args.role)
        mcp.run(transport="stdio")
    else:
        settings = get_settings()
        logging.info(
            "Starting MCP server on streamable-http %s:%s",
            settings.mcp_server_host,
            settings.mcp_server_port,
        )
        mcp.run(transport="streamable-http")
    return 0


if __name__ == "__main__":
    sys.exit(main())
