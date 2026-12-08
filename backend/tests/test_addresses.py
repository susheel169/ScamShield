import socket
import pytest
from app.detection.contracts import Analysis
from app.detection.urls import parse, inspect_url, digest_url
from app.detection import providers
from app.detection.enrichment import enrich
from types import SimpleNamespace
from pydantic import SecretStr


def test_offline_public_suffix_and_url_signals(monkeypatch):
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *a, **k: pytest.fail("Unexpected resolution")
    )
    case = Analysis("url")
    a = inspect_url("https://user@paypal.account.review.example.co.uk/login", case)
    assert a.domain == "example.co.uk"
    assert {
        "url.userinfo",
        "url.brand",
        "url.depth",
        "url.sensitive_path",
    } <= case.signals.keys()
    assert case.finish().verdict == "suspicious"
    assert digest_url("https://EXAMPLE.org:443/a#top") == digest_url(
        "https://example.org/a"
    )
    assert digest_url("https://example.org/a?b=c") != digest_url(
        "https://example.org/a"
    )
    assert parse("https://alice.github.io/test").domain == "alice.github.io"


@pytest.mark.parametrize(
    "value,code",
    [
        ("https://127.0.0.1/a", "url.ip"),
        ("file:///local", "url.scheme"),
        ("https://xn--bcher-kva.de/", "url.idn"),
        ("https://example.com/%2520", "url.encoding"),
    ],
)
def test_url_features(value, code):
    case = Analysis("url")
    inspect_url(value, case)
    assert code in case.signals


def test_external_failures_and_restrictions(monkeypatch):
    cfg = SimpleNamespace(rdap_enabled=True, webrisk_key=SecretStr("fixture"))
    case = Analysis("url")
    address = inspect_url("https://example.com", case)

    def unavailable(*args):
        raise OSError()

    enrich(address, case, True, cfg, unavailable)
    assert case.finish().quality == "partial"

    def forbidden(*args):
        pytest.fail("Unexpected provider access")

    enrich(parse("https://127.0.0.1"), case, True, cfg, forbidden)
    enrich(address, case, False, cfg, forbidden)
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **k: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))
        ],
    )
    with pytest.raises(ValueError):
        providers.fetch("rdap", "example.com", "", "")
