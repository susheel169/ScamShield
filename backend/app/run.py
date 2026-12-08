import argparse
import json
import logging
import sys
import time
from urllib.request import build_opener, ProxyHandler
import uvicorn

from app.core.config import settings


def main():
    args = argparse.ArgumentParser(
        description="Start or verify the local ScamShield API"
    )
    args.add_argument("--wait-ready", action="store_true")
    if args.parse_args().wait_ready:
        opener = build_opener(ProxyHandler({}))
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            try:
                with opener.open(
                    f"http://127.0.0.1:{settings().backend_port}/api/v1/health/ready",
                    timeout=2,
                ) as resp:
                    if json.load(resp).get("status") == "ready":
                        return
            except (OSError, ValueError):
                pass
            time.sleep(0.3)
        sys.exit(
            "API readiness timed out. Check the database service, migration and backend port."
        )
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    # The supported loopback entry point never trusts a caller's forwarding headers.
    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=settings().backend_port,
        workers=1,
        access_log=False,
        proxy_headers=False,
        server_header=False,
    )


if __name__ == "__main__":
    main()
