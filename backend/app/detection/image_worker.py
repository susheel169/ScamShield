"""Disposable image decoder. Only re-encoded raster data leaves this process."""

import base64
import io
import json
import sys
import warnings
from PIL import Image, ImageOps, PngImagePlugin

FILE_LIMIT = 5 * 1024**2
PIXELS = 8_000_000


def encoded(frame, fmt):
    out = io.BytesIO()
    frame.save(out, fmt)
    return base64.b64encode(out.getvalue()).decode("ascii")


def decode(data, mime):
    expected = {"image/png": "PNG", "image/jpeg": "JPEG"}.get(mime)
    if not expected or not data or len(data) > FILE_LIMIT:
        raise ValueError("size")
    Image.MAX_IMAGE_PIXELS = PIXELS
    PngImagePlugin.MAX_TEXT_CHUNK = 64 * 1024
    PngImagePlugin.MAX_TEXT_MEMORY = 128 * 1024
    warnings.simplefilter("error", Image.DecompressionBombWarning)
    with Image.open(io.BytesIO(data), formats=[expected]) as probe:
        w, h = probe.size
        if w * h > PIXELS or max(w, h) > 8192 or getattr(probe, "n_frames", 1) != 1:
            raise ValueError("dimensions")
        probe.verify()
    with Image.open(io.BytesIO(data), formats=[expected]) as source:
        source.load()
        upright = ImageOps.exif_transpose(source).convert("RGBA")
        canvas = Image.new("RGB", upright.size, "white")
        canvas.paste(upright, mask=upright.getchannel("A"))
    return canvas


def process(data, mime, task):
    frame = decode(data, mime)
    thumb = frame.copy()
    thumb.thumbnail((420, 280))
    result = {"preview": "data:image/jpeg;base64," + encoded(thumb, "JPEG")}
    frame.thumbnail((2000, 2000))
    gray = ImageOps.grayscale(frame)
    if task == "screenshot":
        if max(gray.size) < 1100:
            scale = min(2, 1100 / max(gray.size))
            gray = gray.resize(
                (max(1, int(gray.width * scale)), max(1, int(gray.height * scale))),
                Image.Resampling.LANCZOS,
            )
        result["raster"] = encoded(ImageOps.autocontrast(gray), "PNG")
    elif task == "qr":
        import zxingcpp

        symbols = zxingcpp.read_barcodes(gray, formats=zxingcpp.BarcodeFormat.QRCode)
        payloads = []
        omitted = len(symbols) > 3
        for symbol in symbols[:3]:
            try:
                raw = symbol.bytes
                if len(raw) > 4096:
                    raise ValueError()
                value = raw.decode("utf-8").strip()
                if not value or any(ord(c) < 32 and c not in "\r\n\t" for c in value):
                    raise ValueError()
                payloads.append(value)
            except (ValueError, UnicodeError):
                omitted = True
        result.update(payloads=payloads, omitted=omitted)
    return result


if __name__ == "__main__":
    try:
        if sys.platform.startswith("linux"):
            import resource

            resource.setrlimit(resource.RLIMIT_AS, (512 * 1024**2, 512 * 1024**2))
        print(
            json.dumps(
                process(sys.stdin.buffer.read(FILE_LIMIT + 1), sys.argv[2], sys.argv[1])
            )
        )
    except (
        ValueError,
        OSError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        SyntaxError,
        EOFError,
    ):
        sys.exit(3)
    except Exception:
        sys.exit(4)
