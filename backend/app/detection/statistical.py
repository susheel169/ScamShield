"""Data-only model inference. Never deserialize executable training objects."""

from functools import lru_cache
from hashlib import sha256
import json
import math
import re
from pathlib import Path
from .contracts import Analysis
from .features import DIM, URL_FEATURES, sms_counts, url_numbers
from .model_pins import PINS

ARTIFACTS = Path(__file__).resolve().parents[2] / "ml/artifacts"


def read_model(path, expected, kind):
    if path.stat().st_size > 1024 * 1024:
        raise ValueError("Model size limit")
    data = path.read_bytes()
    if sha256(data).hexdigest() != expected:
        raise ValueError("Artifact integrity mismatch")
    m = json.loads(data)
    n = DIM if kind == "sms" else len(URL_FEATURES)
    if m["kind"] != kind or m["format"] != 1 or m["version"] != "2026.12-v1":
        raise ValueError("Incompatible artifact")
    for key in ("coef", "idf") if kind == "sms" else ("coef", "mean", "scale"):
        if len(m[key]) != n or not all(
            isinstance(v, (int, float)) and math.isfinite(v) for v in m[key]
        ):
            raise ValueError("Invalid features")
    if kind == "url" and min(m["scale"]) <= 0:
        raise ValueError("Invalid scaling")
    if not math.isfinite(m["intercept"]):
        raise ValueError("Invalid intercept")
    return m


@lru_cache(maxsize=2)
def load(kind):
    return read_model(ARTIFACTS / (kind + ".json"), PINS[kind], kind)


def margin(kind, value, m):
    if kind == "url":
        return m["intercept"] + sum(
            c * (v - avg) / scale
            for c, v, avg, scale in zip(
                m["coef"], url_numbers(value), m["mean"], m["scale"]
            )
        )
    counts = sms_counts(value)
    weights = {i: (1 + math.log(n)) * m["idf"][i] for i, n in counts.items()}
    norm = math.sqrt(sum(v * v for v in weights.values())) or 1.0
    return m["intercept"] + sum(v * m["coef"][i] for i, v in weights.items()) / norm


def apply_model(kind, value, case: Analysis):
    title = "SMS spam model" if kind == "sms" else "URL phishing model"
    if kind == "sms":
        letters = [c for c in value if c.isalpha()]
        mixed = re.search(
            r"\b(?:bhejo|batao|turant|pampu|pampandi|cheppandi|ventane|abhi|paise)\b",
            value,
            re.I,
        )
        if (
            len(letters) < 10
            or sum(c.isascii() for c in letters) / len(letters) < 0.85
            or mixed
        ):
            case.check(
                title,
                "off",
                "The message is too short or outside the English SMS model's coverage.",
            )
            return
    try:
        m = load(kind)
        positive = margin(kind, value, m) >= 0
    except (OSError, KeyError, ValueError, TypeError, OverflowError):
        case.check(
            title,
            "unavailable",
            "The local model or its integrity check was unavailable.",
        )
        return
    labels = (
        ("spam", "ordinary SMS")
        if kind == "sms"
        else ("phishing-like", "legitimate-like")
    )
    case.check(
        title,
        "checked",
        f"Model {m['version']} classified the features as {labels[0] if positive else labels[1]}.",
    )
    if positive:
        case.add(
            "model." + kind,
            "Statistical signal",
            "bulk" if kind == "sms" else "address",
            "info",
            "Bulk-message language" if kind == "sms" else "Phishing-like URL features",
            "The learned text pattern resembles labelled SMS spam."
            if kind == "sms"
            else "The lexical features resemble phishing URLs in the training corpus.",
            "A linear classifier crossed its zero-margin decision threshold.",
            "Use independent context and the rule findings before acting.",
            source_kind="model",
            source="UCI SMS Spam Collection" if kind == "sms" else "UCI PhiUSIIL",
            detector=kind + "-linear",
            version=m["version"],
        )
    case.limit(
        "Spam is a separate label from fraud."
        if kind == "sms"
        else "The URL model sees address structure only. Dataset collection patterns can influence its prediction."
    )
