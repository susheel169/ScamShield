import json
from hashlib import sha256
import pytest
from app.detection.contracts import Analysis
from app.detection.features import sms_counts, template
from app.detection.statistical import ARTIFACTS, apply_model, read_model


@pytest.mark.parametrize(
    "kind,value",
    [
        ("sms", "Take a free prize for the special mobile offer"),
        ("url", "https://example.org/recruitment"),
    ],
)
def test_release_inference(kind, value):
    case = Analysis("message" if kind == "sms" else "url")
    apply_model(kind, value, case)
    assert next(iter(case.checks.values())).status == "checked"
    evaluation = json.loads((ARTIFACTS / "evaluation.json").read_bytes())[kind]
    assert (
        evaluation["artifact_sha256"]
        == sha256((ARTIFACTS / (kind + ".json")).read_bytes()).hexdigest()
    )
    assert evaluation["inference_parity_cases"] == sum(
        evaluation["split_class_counts"]["test"]
    )


def test_modified_model_rejected(tmp_path):
    src = ARTIFACTS / "sms.json"
    path = tmp_path / "data.json"
    path.write_bytes(src.read_bytes() + b" ")
    with pytest.raises(ValueError, match="integrity"):
        read_model(path, sha256(src.read_bytes()).hexdigest(), "sms")


def test_model_missing_and_outside_language(monkeypatch):
    from app.detection import statistical

    def broken(_):
        raise OSError

    monkeypatch.setattr(statistical, "load", broken)
    c = Analysis("message")
    apply_model("sms", "An appointment confirmation message.", c)
    assert c.checks["SMS spam model"].status == "unavailable"
    c = Analysis("message")
    apply_model("sms", "మీ ఓటీపీని పంపండి", c)
    assert c.checks["SMS spam model"].status == "off"


def test_text_features_are_deterministic():
    assert template("Ticket 235 https://example.org/a") == template(
        "Ticket 982 https://example.net/b"
    )
    assert sms_counts("Ticket 235") == sms_counts("ticket 982")
