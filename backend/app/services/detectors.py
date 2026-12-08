"""Compatible Phase 1 extension types and strict URL entry validator. The current pipelines live in app.detection."""

from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlsplit
import ipaddress
import re

from app.schemas import Module, Risk


@dataclass(frozen=True)
class Signal:
    rule_code: str
    explanation_key: str
    feature_code: str
    position: int | None = None


@dataclass(frozen=True)
class Assessment:
    risk: Risk
    signals: tuple[Signal, ...]


class Detector(Protocol):
    module: Module
    engine_key: str
    version: str

    def assess(self, content: str, /) -> Assessment: ...


def parse_web_host(value: str) -> str:
    """Lexical validation only; this function performs no DNS or network I/O."""
    if len(value) > 2048 or any(ord(c) <= 32 or ord(c) == 127 or c == chr(92) for c in value):
        raise ValueError("Enter an HTTP or HTTPS website address.")
    parts = urlsplit(value)
    if (
        parts.scheme not in {"http", "https"}
        or not parts.hostname
        or parts.username is not None
        or parts.password is not None
    ):
        raise ValueError("Enter a website address without credentials.")
    _ = parts.port  # validates the range
    host = parts.hostname.rstrip(".").encode("idna").decode("ascii").lower()
    try:
        ipaddress.ip_address(host)
    except ValueError:
        if "." not in host or host.endswith((".local", ".localhost", ".internal", ".test")):
            raise ValueError("Use a public hostname.") from None
        labels = host.split(".")
        label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
        if (
            len(host) > 253
            or not all(re.fullmatch(label, x) for x in labels)
            or not re.fullmatch("[a-z][a-z0-9-]*", labels[-1])
        ):
            raise ValueError("Enter a valid hostname.")
    else:
        raise ValueError("Use a public hostname instead of an IP literal.")
    return host
