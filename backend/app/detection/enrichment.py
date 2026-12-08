import json
import os
import subprocess
import sys
from urllib.parse import urlsplit
from app.core.config import ROOT
from .contracts import Analysis


def child_env():
    permitted = (
        "PATH",
        "SystemRoot",
        "WINDIR",
        "TEMP",
        "TMP",
        "TMPDIR",
        "LANG",
        "LC_ALL",
        "SSL_CERT_FILE",
        "TESSDATA_PREFIX",
    )
    return {k: os.environ[k] for k in permitted if k in os.environ}


def request(provider, address, key):
    proc = subprocess.run(
        [sys.executable, "-m", "app.detection.providers"],
        cwd=ROOT / "backend",
        input=json.dumps(
            {
                "provider": provider,
                "domain": address.domain,
                "url": address.canonical if provider == "webrisk" else "",
                "key": key if provider == "webrisk" else "",
            }
        ).encode(),
        capture_output=True,
        timeout=5,
        check=True,
        env=child_env(),
    )
    return json.loads(proc.stdout)


def enrich(address, result: Analysis, enabled, config, lookup=request):
    if not enabled:
        result.check(
            "External lookups", "off", "External lookup consent was not given."
        )
        return
    if not address or not address.public_name or address.credentials:
        result.check(
            "External lookups",
            "limited",
            "Only public named HTTP(S) destinations without embedded credentials are eligible.",
        )
        return
    for provider, label, configured in [
        ("rdap", "Registry date", config.rdap_enabled),
        (
            "webrisk",
            "Google Web Risk",
            bool(config.webrisk_key and config.webrisk_key.get_secret_value()),
        ),
    ]:
        if not configured:
            result.check(label, "off", "This provider is not configured.")
            continue
        if provider == "rdap" and address.domain.rsplit(".", 1)[-1] not in {
            "com",
            "net",
        }:
            result.check(
                label, "limited", "This release supports the .com and .net registries."
            )
            continue
        if provider == "webrisk" and urlsplit(address.canonical).query:
            result.check(
                label,
                "limited",
                "URLs with query parameters are kept offline for privacy.",
            )
            continue
        try:
            data = lookup(
                provider,
                address,
                config.webrisk_key.get_secret_value() if config.webrisk_key else "",
            )
            if provider == "rdap":
                result.check(
                    label,
                    "checked",
                    "Registry registration date: "
                    + data["date"]
                    + ". Age alone does not establish trust.",
                )
            else:
                result.check(
                    label,
                    "checked",
                    "Google returned a listed threat."
                    if data["match"]
                    else "No match in the two requested Web Risk lists.",
                )
                if data["match"]:
                    result.add(
                        "external.webrisk",
                        "External reputation",
                        "reputation",
                        "critical",
                        "External threat listing",
                        "Google Web Risk identified the submitted URL on a requested threat list.",
                        "Provider returned a malware or social-engineering match.",
                        "Avoid the destination and use the official service.",
                        detector="webrisk",
                        source_kind="reputation",
                        source="Google Web Risk Lookup",
                        version="v1",
                    )
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            result.check(
                label,
                "unavailable",
                "The provider did not return a usable response within the limit.",
            )
