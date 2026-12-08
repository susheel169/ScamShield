import pytest
from app.detection.contracts import Analysis
from app.detection.messages import inspect_text, recruitment
from app.detection.payments import inspect_payment
from app.detection.email_content import extract_email


@pytest.mark.parametrize(
    "text,code",
    [
        ("Please send your OTP now.", "text.secret"),
        ("कृपया ओटीपी भेजें।", "text.secret"),
        ("మీ ఓటీపీ పంపండి", "text.secret"),
        ("KYC not updated; account will be blocked", "text.kyc"),
        ("Parcel delivery pending, pay the outstanding charge.", "text.parcel"),
        ("Electricity disconnect notice", "text.power"),
        ("Invest with guaranteed returns today", "text.invest"),
        ("Lottery prize, pay the fee", "text.prize"),
    ],
)
def test_contextual_signals(text, code):
    c = Analysis("message")
    inspect_text(text, c)
    assert code in c.signals


def test_education_and_recruitment():
    c = Analysis("job")
    inspect_text("Never share your OTP", c)
    recruitment("No interview fee. Send your resume to HR.", c)
    assert not c.signals
    recruitment(
        "Guaranteed job; refundable security deposit required before joining.", c
    )
    assert c.finish().risk == "high"


def test_safe_payment():
    c = Analysis("upi")
    inspect_payment("upi://pay?pa=example@bank&am=10.00&cu=INR", c)
    assert c.finish().risk == "low" and "example@bank" not in str(c.display)
    inspect_payment("upi://pay?pa=a@bank&pa=b@bank", c)
    assert "upi.structure" in c.signals
    inspect_payment("Enter your UPI PIN to receive your refund", c)
    assert c.finish().risk == "high"


def test_mime_and_authentication():
    raw = b"From: PayPal <team@example.org>\nReply-To: billing@example.net\nAuthentication-Results: supplied; spf=pass\nContent-Type: text/html\n\n<p>Review your order</p><script>private-marker</script>"
    c = Analysis("email")
    body = extract_email(raw, c)
    assert "private-marker" not in body and "Review your order" in body
    assert {"email.reply", "email.brand"} <= c.signals.keys()
    assert c.checks["Email authentication"].status == "limited"
