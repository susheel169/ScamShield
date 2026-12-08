import io
from types import SimpleNamespace
import pytest
from PIL import Image, ImageDraw, ImageFont
from app.detection.contracts import Analysis
from app.detection.images import image_data, extract_text, InvalidImage


def fixture_image(text="", fmt="PNG"):
    frame = Image.new("RGB", (760, 110), "white")
    ImageDraw.Draw(frame).text(
        (12, 28), text, font=ImageFont.load_default(size=36), fill="black"
    )
    out = io.BytesIO()
    frame.save(out, fmt)
    return out.getvalue()


def config(executable=None):
    from app.core.config import settings

    executable = executable or settings().tesseract_path
    return SimpleNamespace(tesseract_path=executable, ocr_languages="eng")


def test_real_ocr():
    case = Analysis("screenshot")
    data = image_data(
        "screenshot", fixture_image("Send your OTP immediately"), "image/png", case
    )
    assert "otp" in extract_text(data["raster"], config(), case).lower()
    assert case.signals["ocr.read"].confidence > 0.45
    assert case.preview.startswith("data:image/jpeg;base64,")


def test_blank_and_missing_ocr():
    case = Analysis("screenshot")
    data = image_data("screenshot", fixture_image(fmt="JPEG"), "image/jpeg", case)
    assert not extract_text(data["raster"], config(), case)
    assert case.checks["Local OCR"].status == "limited"
    case = Analysis("screenshot")
    assert not extract_text(
        data["raster"], config("missing-scamshield-tesseract"), case
    )
    assert case.checks["Local OCR"].status == "unavailable"


@pytest.mark.parametrize(
    "blob,mime",
    [
        (b"not an image", "image/png"),
        (fixture_image(), "image/jpeg"),
        (fixture_image()[:58], "image/png"),
    ],
)
def test_true_format_and_corruption(blob, mime):
    with pytest.raises(InvalidImage):
        image_data("screenshot", blob, mime, Analysis("screenshot"))
