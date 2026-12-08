"""Routes user-supplied material through bounded, offline-first checks."""

import re
import unicodedata
from .contracts import Analysis
from .email_content import extract_email
from .enrichment import enrich
from .images import image_data, extract_text
from .messages import inspect_text, recruitment
from .payments import inspect_payment, VPA, masked
from .statistical import apply_model
from .urls import embedded, inspect_url


def safe_excerpt(text):
    text = "".join(c if unicodedata.category(c)[0] != "C" else " " for c in text[:300])
    text = VPA.sub(lambda m: masked(m.group()), text)
    text = re.sub(r"\d{4,}", "••••", text)
    return " ".join(text.split())[:180]


def address(value, case, indicator):
    parsed = inspect_url(value, case, indicator)
    if parsed:
        apply_model("url", value.strip(), case)
    return parsed


def content(text, case, indicator, *, job=False, sms=False):
    if not text.strip():
        return
    if text.strip().lower().startswith("upi:") or VPA.fullmatch(text.strip()):
        inspect_payment(text, case)
        return
    inspect_text(text, case)
    inspect_payment(text, case)
    for match in re.finditer(
        r"(?:upi\s*(?:id|address)|vpa)\s*[:=-]?\s*(" + VPA.pattern + r")", text, re.I
    ):
        case.display.append("Payment destination: " + masked(match.group(1)))
    if job:
        recruitment(text, case)
    if sms:
        apply_model("sms", text, case)
    for url in embedded(text):
        address(url, case, indicator)


def qr_payload(text, case, indicator):
    if re.match(r"(?i)^https?://", text):
        p = address(text, case, indicator)
        if p:
            case.display.append("Decoded website host: " + p.host[:253])
    elif text.lower().startswith("upi:") or VPA.fullmatch(text):
        inspect_payment(text, case)
    elif re.match(r"(?i)^[a-z][a-z0-9+.-]{0,24}:", text):
        case.display.append("Decoded a non-web payload. Its contents are hidden.")
        case.check(
            "QR payload type",
            "limited",
            "Application actions, contact cards and configuration payloads are unsupported.",
        )
    else:
        case.display.append("Decoded text: " + safe_excerpt(text))
        content(text, case, indicator, job=True)


def analyze(
    module, config, *, text="", data=None, mime="", external=False, indicator=None
):
    case = Analysis(module)
    if module == "url":
        parsed = address(text, case, indicator)
        enrich(parsed, case, external, config)
    elif module in {"qr", "screenshot"}:
        decoded = image_data(module, data or b"", mime, case)
        if decoded and module == "screenshot":
            words = extract_text(decoded["raster"], config, case)
            if words:
                case.display.append("OCR excerpt: " + safe_excerpt(words))
                content(words, case, indicator, job=True)
        elif decoded:
            case.limit(
                "QR decoding reads the payload. It cannot authenticate a code or its issuer."
            )
            items = decoded["payloads"]
            case.check(
                "Local QR decoding",
                "checked" if items and not decoded["omitted"] else "limited",
                f"ZXing-C++ decoded {len(items)} supported text payload(s)."
                + (
                    " Other or oversized symbols were omitted."
                    if decoded["omitted"]
                    else ""
                ),
            )
            for value in items:
                qr_payload(value, case, indicator)
        case.display = list(dict.fromkeys(case.display))
    elif module in {"message", "email", "job", "upi"}:
        if module == "email":
            text = extract_email(data if data is not None else text.encode(), case)
        content(text, case, indicator, job=module == "job", sms=module == "message")
    else:
        raise ValueError("Unsupported module")
    return case.finish()
