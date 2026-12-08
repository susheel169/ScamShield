"""Single-origin container entry point. No migration or elevated credential at startup."""

import ipaddress
import os
import re
import logging
import uvicorn


def proxy_networks(raw):
    result = []
    for value in raw.split(","):
        if not value.strip():
            continue
        network = ipaddress.ip_network(value.strip(), strict=False)
        if network.prefixlen == 0:
            raise ValueError("Configure only the known ingress peers.")
        result.append(
            str(network.network_address) if network.num_addresses == 1 else str(network)
        )
    return result


def configure(environ):
    if environ.get("SCAMSHIELD_ENV") != "production":
        raise ValueError("The container requires production settings.")
    if environ.get("SCAMSHIELD_DB_USER") != "scamshield_runtime":
        raise ValueError("Use the restricted runtime database login.")
    primary = environ.get("RENDER_EXTERNAL_HOSTNAME", "").strip()
    domains = [
        s.strip().lower()
        for s in (primary + "," + environ.get("SCAMSHIELD_PUBLIC_HOSTS", "")).split(",")
        if s.strip()
    ]
    label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    if not domains or any(
        len(d) > 253 or not re.fullmatch(label + r"(?:\." + label + r")+", d)
        for d in domains
    ):
        raise ValueError("An exact public hostname is required.")
    domains = list(dict.fromkeys(domains))
    environ["SCAMSHIELD_HOSTS"] = ",".join(domains)
    environ["SCAMSHIELD_ORIGINS"] = ",".join("https://" + d for d in domains)
    port = int(environ.get("PORT", "10000"))
    if not 1 <= port <= 65535:
        raise ValueError("Invalid listener port.")
    return port, proxy_networks(environ.get("SCAMSHIELD_TRUSTED_PROXY_IPS", ""))


def main():
    try:
        port, peers = configure(os.environ)
        from app.core.config import settings

        settings()
    except (ValueError, TypeError):
        raise SystemExit(
            "Invalid production configuration. Check the public hostname, port, restricted database credentials, TLS and secret settings."
        ) from None
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=port,
        workers=1,
        proxy_headers=bool(peers),
        forwarded_allow_ips=peers,
        access_log=False,
        server_header=False,
        timeout_keep_alive=5,
    )


if __name__ == "__main__":
    main()
