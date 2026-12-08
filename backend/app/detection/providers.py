"""Private one-shot transport to two fixed HTTPS authorities with DNS pinning."""

import http.client
import ipaddress
import json
import socket
import ssl
import sys
from datetime import datetime, timezone
from urllib.parse import urlencode


def fetch(provider, domain, url, key):
    if provider == "rdap":
        zone = domain.rsplit(".", 1)[-1]
        if zone not in {"com", "net"} or not all(
            c.isascii() and (c.isalnum() or c in ".-") for c in domain
        ):
            raise ValueError("Unsupported registry")
        host = "rdap.verisign.com"
        path = f"/{zone}/v1/domain/{domain}"
        headers = {}
    elif provider == "webrisk":
        host = "webrisk.googleapis.com"
        path = "/v1/uris:search?" + urlencode(
            [
                ("threatTypes", "SOCIAL_ENGINEERING"),
                ("threatTypes", "MALWARE"),
                ("uri", url),
            ]
        )
        headers = {"X-Goog-Api-Key": key}
    else:
        raise ValueError("Unknown provider")
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    if not addresses or any(
        not ipaddress.ip_address(v[4][0]).is_global
        or ipaddress.ip_address(v[4][0]).is_multicast
        for v in addresses
    ):
        raise ValueError("Provider destination is not public")
    family, kind, proto, _, target = addresses[0]
    with socket.socket(family, kind, proto) as raw:
        raw.settimeout(2.5)
        raw.connect(target)
        with ssl.create_default_context().wrap_socket(raw, server_hostname=host) as tls:
            conn = http.client.HTTPSConnection(host, timeout=2.5)
            conn.sock = tls
            conn.request(
                "GET",
                path,
                headers={
                    "Accept": "application/json",
                    "User-Agent": "ScamShield/2.3",
                    **headers,
                },
            )
            reply = conn.getresponse()
            if reply.status != 200:
                raise ValueError("Provider unavailable")
            body = reply.read(65537)
            if len(body) > 65536:
                raise ValueError("Provider response exceeds limit")
            data = json.loads(body)
    if provider == "rdap":
        if str(data.get("ldhName", "")).lower() != domain:
            raise ValueError("Registry identity mismatch")
        event = next(
            e for e in data["events"] if e.get("eventAction") == "registration"
        )
        stamp = datetime.fromisoformat(event["eventDate"].replace("Z", "+00:00"))
        if (
            stamp.tzinfo is None
            or not 1970 <= stamp.year
            or stamp > datetime.now(timezone.utc)
        ):
            raise ValueError("Invalid date")
        return {"date": stamp.date().isoformat()}
    if data == {}:
        return {"match": False}
    types = data["threat"]["threatTypes"]
    if not isinstance(types, list) or not set(types).intersection(
        {"SOCIAL_ENGINEERING", "MALWARE"}
    ):
        raise ValueError("Unknown response")
    return {"match": True}


if __name__ == "__main__":
    try:
        data = json.load(sys.stdin)
        print(json.dumps(fetch(**data)))
    except Exception:
        sys.exit(2)
