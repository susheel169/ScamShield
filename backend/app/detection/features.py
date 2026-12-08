"""Training and serving share these feature definitions. No user-derived feature cache."""

from collections import Counter
import hashlib
import math
import re
from urllib.parse import urlsplit
from .messages import normalize
from .urls import KEYWORDS, parse

DIM = 8192
URL_FEATURES = (
    "length",
    "host_length",
    "path_length",
    "query_length",
    "subdomains",
    "host_digits",
    "host_hyphens",
    "path_segments",
    "query_fields",
    "percent_escapes",
    "numeric_host",
    "userinfo",
    "nonstandard_port",
    "idn",
    "action_words",
    "host_entropy",
    "longest_label",
)


def template(text):
    s = normalize(text)
    s = re.sub(r"(?:https?://|www\.)\S+", " webaddress ", s)
    s = re.sub(r"\b[\w.+-]+@[\w.-]+\.\w+\b", " mailaddress ", s)
    s = re.sub(r"\d+", " number ", s)
    return " ".join(re.findall(r"\w+|[£$₹€]", s))


def sms_counts(text):
    s = template(text)[:900]
    words = s.split()
    grams = Counter("w:" + v for v in words)
    grams.update("b:" + a + " " + b for a, b in zip(words, words[1:]))
    for n in (3, 4):
        grams.update("c:" + s[i : i + n] for i in range(len(s) - n + 1))
    counts = Counter()
    for term, n in grams.items():
        index = (
            int.from_bytes(
                hashlib.blake2s(term.encode(), digest_size=4).digest(), "little"
            )
            % DIM
        )
        counts[index] += n
    return counts


def url_numbers(value):
    a = parse(value)
    p = urlsplit(value)
    host = a.host
    freq = Counter(host)
    entropy = -sum((v / len(host)) * math.log2(v / len(host)) for v in freq.values())
    return [
        math.log1p(len(value)),
        math.log1p(len(host)),
        math.log1p(len(p.path)),
        math.log1p(len(p.query)),
        min(a.subdomains, 10),
        sum(c.isdigit() for c in host) / len(host),
        min(host.count("-"), 10),
        min(sum(bool(x) for x in p.path.split("/")), 20),
        min(len(p.query.split("&")) if p.query else 0, 20),
        min(value.count("%"), 20),
        int(a.ip),
        int(a.credentials),
        int(a.port is not None and a.port not in (80, 443)),
        int("xn--" in host),
        int(bool(KEYWORDS.search(p.path + "?" + p.query))),
        entropy,
        math.log1p(max(map(len, host.split(".")))),
    ]
