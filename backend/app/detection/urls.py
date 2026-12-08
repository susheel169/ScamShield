"""Offline address inspection. Parsing a URL never triggers a lookup."""

from dataclasses import dataclass
from hashlib import sha256
import ipaddress
import re
import unicodedata
from urllib.parse import unquote, urlsplit, urlunsplit

import idna
import tldextract

from .contracts import Analysis

suffixes = tldextract.TLDExtract(
    suffix_list_urls=(), cache_dir=None, include_psl_private_domains=True
)
BRANDS = {
    "sbi": {"sbi.co.in", "bank.sbi", "sbi.bank.in"},
    "hdfc": {"hdfcbank.com", "hdfc.bank.in"},
    "icici": {"icicibank.com", "icici.bank.in"},
    "paypal": {"paypal.com"},
    "microsoft": {"microsoft.com", "live.com", "microsoftonline.com"},
    "google": {"google.com", "google.co.in"},
    "amazon": {"amazon.com", "amazon.in"},
}
ACTION = "Use the organisation's official app or an independently located address."
TOKENS = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>\x22\x27]{1,2048}")
KEYWORDS = re.compile(
    r"(?:^|[/_.?&=\-])(login|verify|password|kyc|payment|refund|signin)(?:$|[/_.?&=\-])",
    re.I,
)


@dataclass(frozen=True)
class Address:
    scheme: str
    host: str
    domain: str
    unicode_host: str
    canonical: str
    ip: bool
    public_name: bool
    credentials: bool
    port: int | None
    subdomains: int


def parse(value: str) -> Address:
    if (
        not value
        or len(value) > 4096
        or any(ord(c) < 33 or ord(c) == 127 or c == "\\" for c in value)
    ):
        raise ValueError("Invalid address")
    p = urlsplit(value)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ValueError("HTTP address required")
    raw = p.hostname.rstrip(".")
    try:
        literal = ipaddress.ip_address(raw)
        host = literal.compressed
        is_ip = True
    except ValueError:
        host = idna.encode(raw, uts46=True, std3_rules=True).decode().lower()
        is_ip = False
        if re.fullmatch(
            r"(?:0x[0-9a-f]+|[0-9]+)(?:\.(?:0x[0-9a-f]+|[0-9]+)){0,3}", host
        ):
            is_ip = True
    ext = suffixes(host) if not is_ip else None
    domain = ext.top_domain_under_public_suffix if ext else ""
    public = (
        bool(domain)
        and not is_ip
        and not host.endswith(
            (".local", ".internal", ".localhost", ".test", ".invalid", ".onion")
        )
    )
    credentials = p.username is not None or p.password is not None
    port = p.port
    authority = "[" + host + "]" if ":" in host else host
    if port is not None and port != {"https": 443, "http": 80}[p.scheme]:
        authority += ":" + str(port)
    if credentials:
        authority = p.netloc.rsplit("@", 1)[0] + "@" + authority
    canonical = urlunsplit((p.scheme, authority, p.path or "/", p.query, ""))
    return Address(
        p.scheme,
        host,
        domain,
        idna.decode(host) if not is_ip else host,
        canonical,
        is_ip,
        public,
        credentials,
        port,
        len(ext.subdomain.split(".")) if ext and ext.subdomain else 0,
    )


def digest_url(value: str) -> str:
    return sha256(parse(value).canonical.encode()).hexdigest()


def embedded(text):
    return list(
        dict.fromkeys(
            ("https://" + v if v.lower().startswith("www.") else v)
            for v in (m.group().rstrip(".,;:!)]}") for m in TOKENS.finditer(text))
        )
    )[:8]


def inspect_url(value: str, result: Analysis, indicator=None) -> Address | None:
    value = value.strip()

    def emit(code, severity, title, why, fact, action=ACTION):
        result.add(
            code,
            "Address structure",
            "address",
            severity,
            title,
            why,
            fact,
            action,
            detector="url",
        )

    scheme = re.match(r"^([A-Za-z][A-Za-z0-9+.-]{0,24}):", value)
    if scheme and scheme.group(1).lower() not in {"http", "https"}:
        emit(
            "url.scheme",
            "caution",
            "Non-web scheme",
            "This input could invoke an application-specific action.",
            "The scheme is outside HTTP and HTTPS.",
            "Inspect the destination without opening the link.",
        )
        result.check(
            "URL structure", "limited", "No web destination could be assessed."
        )
        return None
    try:
        a = parse(value)
    except (ValueError, UnicodeError):
        result.check(
            "URL structure",
            "limited",
            "The supplied string could not be parsed as an HTTP(S) address.",
        )
        return None
    result.assessable = True
    result.check(
        "URL structure",
        "checked",
        "Parsed offline with the bundled public suffix list.",
    )
    if a.credentials:
        emit(
            "url.userinfo",
            "strong",
            "Embedded identity field",
            "Text before the @ can disguise the real destination.",
            "The address contains a user-information component.",
        )
    if a.ip:
        emit(
            "url.ip",
            "caution",
            "Numeric destination",
            "An IP address provides little recognisable identity context.",
            "The hostname is an IP literal or numeric host form.",
        )
    if a.subdomains >= 3:
        emit(
            "url.depth",
            "caution",
            "Deeply nested hostname",
            "Extra labels can make the controlling domain hard to identify.",
            f"{a.subdomains} labels precede the registrable domain.",
        )
    if a.port and a.port not in (80, 443):
        emit(
            "url.port",
            "info",
            "Nonstandard port",
            "A custom port can be legitimate but merits checking.",
            "An explicit nonstandard port is present.",
        )
    if len(value) > 180:
        emit(
            "url.length",
            "info",
            "Long address",
            "Long campaign or sign-in links can conceal their destination.",
            f"Address length is {len(value)} characters.",
        )
    if (
        re.search(r"%25[\da-fA-F]{2}", value)
        or len(re.findall(r"%[\da-fA-F]{2}", value)) >= 5
    ):
        emit(
            "url.encoding",
            "caution",
            "Multiple encoded components",
            "Encoding can conceal readable URL components.",
            "Several percent-escapes or nested percent encoding were observed.",
        )
    if "xn--" in a.host:
        emit(
            "url.idn",
            "info",
            "Internationalised hostname",
            "Internationalised names can be legitimate. Compare the registered spelling.",
            "The DNS form contains a Punycode label.",
        )
    scripts = {
        unicodedata.name(ch, "").split(" ")[0] for ch in a.unicode_host if ch.isalpha()
    }
    if "LATIN" in scripts and scripts.intersection({"CYRILLIC", "GREEK"}):
        emit(
            "url.script",
            "strong",
            "Mixed-script hostname",
            "Visually similar characters from different scripts can obscure the spelling.",
            "Latin and Greek or Cyrillic letters appear in the decoded hostname.",
        )
    labelwords = set(re.findall(r"[a-z0-9]+", a.unicode_host.lower()))
    for brand, owned in BRANDS.items():
        if any(a.host == d or a.host.endswith("." + d) for d in owned):
            continue
        if brand in labelwords or any(
            label
            in {brand + "login", brand + "verify", brand + "support", brand + "bank"}
            for label in labelwords
        ):
            emit(
                "url.brand",
                "strong",
                "Brand and domain differ",
                "The hostname includes a tracked brand outside its recognised domain list.",
                "A tracked brand token occurs on a different registrable domain.",
            )
            break
    if KEYWORDS.search(
        unquote(urlsplit(value).path + "?" + urlsplit(value).query)[:4096]
    ):
        emit(
            "url.sensitive_path",
            "info",
            "Account or payment wording",
            "A sign-in or payment word is contextual evidence only.",
            "The path or query contains account or payment wording.",
        )
    if not a.public_name:
        result.limit(
            "Private, numeric or unrecognised destinations receive offline checks only."
        )
    if indicator:
        indicator(a, result)
    return a
