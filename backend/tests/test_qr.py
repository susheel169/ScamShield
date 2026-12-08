import io
import qrcode
import pytest
from app.detection.pipeline import analyze
from tests.test_images import fixture_image, config


def qr_image(payload):
    output = io.BytesIO()
    qrcode.make(payload).save(output, format="PNG")
    return output.getvalue()


@pytest.mark.parametrize(
    "payload,verdict,expected",
    [
        ("https://127.0.0.1/path", "suspicious", "Decoded website host"),
        ("upi://pay?pa=shopper@upi&cu=INR", "no_significant_signs", "s•••@u•••"),
        ("Send your OTP immediately", "high", "Decoded text"),
        ("WIFI:T:WPA;S:sample;;", "insufficient", "non-web"),
    ],
)
def test_real_qr(payload, verdict, expected):
    r = analyze("qr", config(), data=qr_image(payload), mime="image/png")
    assert r.verdict == verdict and any(expected in v for v in r.display)
    assert r.preview


def test_no_symbol_and_ocr_detection():
    r = analyze("qr", config(), data=fixture_image(), mime="image/png")
    assert r.verdict == "insufficient" and r.quality == "unavailable"
    r = analyze(
        "screenshot",
        config(),
        data=fixture_image("Send your OTP immediately"),
        mime="image/png",
    )
    assert r.verdict == "high" and "text.secret" in {s.code for s in r.findings}
