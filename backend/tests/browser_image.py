"""Generate synthetic browser fixtures in memory using the test dependencies."""

import base64
import sys
from .test_images import fixture_image
from .test_qr import qr_image

if __name__ == "__main__":
    blob = (
        qr_image("upi://pay?pa=sample@upi&cu=INR")
        if sys.argv[1] == "qr"
        else fixture_image("Send your OTP immediately")
    )
    sys.stdout.write(base64.b64encode(blob).decode("ascii"))
