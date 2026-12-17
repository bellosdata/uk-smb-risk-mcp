"""Entrypoint supporting Apify Standby Mode (`Actor`) and local HTTP/stdio development."""

import asyncio
import logging
import os
import sys

import uvicorn

from uk_smb_risk_mcp.config import get_settings
from uk_smb_risk_mcp.server import create_asgi_app, create_mcp_server

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)


async def _run_standby_server() -> None:
    settings = get_settings()
    app = create_asgi_app()

    # If running inside Apify platform (APIFY_IS_AT_HOME=1), initialize Actor lifecycle
    if os.getenv("APIFY_IS_AT_HOME") == "1":
        from apify import Actor

        async with Actor:
            port = Actor.config.standby_port or Actor.config.port or settings.port
            logger.info("Starting UK SMB Risk MCP in Apify Standby Mode on port %s", port)
            config = uvicorn.Config(app, host="0.0.0.0", port=port, log_level="info")
            server = uvicorn.Server(config)
            await server.serve()
    else:
        logger.info("Starting UK SMB Risk MCP locally on http://%s:%s/mcp", settings.host, settings.port)
        config = uvicorn.Config(app, host=settings.host, port=settings.port, log_level="info")
        server = uvicorn.Server(config)
        await server.serve()


def main() -> None:
    if "--stdio" in sys.argv:
        mcp = create_mcp_server()
        mcp.run(transport="stdio")
        return

    asyncio.run(_run_standby_server())


if __name__ == "__main__":
    main()
