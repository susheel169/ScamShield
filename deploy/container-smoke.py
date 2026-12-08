"""Run inside the built image as its default non-root user (see the CI workflow)."""

from io import BytesIO
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path.cwd()))
from app.core.config import ROOT
from app.detection.pipeline import analyze


def main():
    assert os.getuid() != 0 and (ROOT / "frontend/dist/index.html").is_file()
    assert not (ROOT / ".env").exists()
    langs = subprocess.check_output(
        ["tesseract", "--list-langs"], text=True
    ).splitlines()
    assert {"eng", "hin", "tel"} <= set(langs)
    canvas = Image.new("RGB", (900, 140), "white")
    ImageDraw.Draw(canvas).text(
        (15, 22),
        "Please share your OTP now",
        font=ImageFont.load_default(size=46),
        fill="black",
    )
    img = BytesIO()
    canvas.save(img, format="PNG")
    cfg = SimpleNamespace(
        tesseract_path="tesseract",
        ocr_languages="eng",
        rdap_enabled=False,
        webrisk_key=None,
    )
    result = analyze("screenshot", cfg, data=img.getvalue(), mime="image/png")
    assert result.verdict == "high" and any(
        item.code == "text.secret" for item in result.findings
    )
    for module, input_text in (
        ("url", "https://example.org/help"),
        ("message", "Today's meeting is at three."),
    ):
        report = analyze(module, cfg, text=input_text)
        assert report.quality == "complete", report.quality
    print(
        "Non-root image, built SPA, installed languages, local models and OCR verified."
    )


if __name__ == "__main__":
    main()
