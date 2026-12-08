import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from functools import lru_cache
from app.core.config import ROOT
from .enrichment import child_env


class InvalidImage(ValueError):
    pass


def image_data(task, data, mime, case):
    try:
        p = subprocess.run(
            [sys.executable, "-m", "app.detection.image_worker", task, mime],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=9,
            cwd=ROOT / "backend",
            env=child_env(),
        )
        if p.returncode == 3:
            raise InvalidImage(
                "Use a single valid PNG or JPEG under 5 MiB and 8 megapixels."
            )
        if p.returncode or len(p.stdout) > 8 * 1024**2:
            raise OSError()
        result = json.loads(p.stdout)
        case.preview = result["preview"]
        case.check(
            "Image validation",
            "checked",
            "Decoded one bounded raster image and discarded source metadata.",
        )
        return result
    except (subprocess.TimeoutExpired, OSError, KeyError, json.JSONDecodeError):
        case.check(
            "Image decoder",
            "unavailable",
            "The local decoder failed or exceeded its resource limit.",
        )
        return None


@lru_cache(maxsize=4)
def languages(executable):
    p = subprocess.run(
        [executable, "--list-langs"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=child_env(),
        check=True,
        timeout=3,
    )
    return set(p.stdout.decode(errors="replace").splitlines()[1:])


def extract_text(raster, config, case):
    case.limit(
        "OCR can omit or misread blurred text, handwriting, mixed scripts and small print."
    )
    try:
        requested = list(dict.fromkeys(config.ocr_languages.split("+")))
        if (
            not requested
            or len(requested) > 3
            or any(s not in {"eng", "hin", "tel"} for s in requested)
        ):
            raise ValueError()
        executable = config.tesseract_path
        if (
            os.name == "nt"
            and executable == "tesseract"
            and not shutil.which(executable)
        ):
            installed_path = (
                Path(os.environ.get("ProgramFiles", "C:/Program Files"))
                / "Tesseract-OCR/tesseract.exe"
            )
            if installed_path.is_file():
                executable = str(installed_path)
        installed = languages(executable)
        usable = [s for s in requested if s in installed]
        if not usable:
            raise ValueError()
        if len(usable) < len(requested):
            case.check(
                "OCR languages", "limited", "Some requested language packs are missing."
            )
        env = child_env()
        env["OMP_THREAD_LIMIT"] = "1"
        p = subprocess.run(
            [
                executable,
                "stdin",
                "stdout",
                "-l",
                "+".join(usable),
                "--psm",
                "6",
                "tsv",
            ],
            input=base64.b64decode(raster, validate=True),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=10,
            env=env,
            check=True,
        )
        if len(p.stdout) > 2 * 1024**2:
            raise ValueError()
    except (ValueError, OSError, subprocess.SubprocessError):
        case.check(
            "Local OCR",
            "unavailable",
            "Tesseract, its language pack or the bounded recognition run was unavailable.",
        )
        return ""
    tokens = []
    weighted = weight = 0
    last = None
    for line in p.stdout.decode("utf-8", errors="replace").splitlines()[1:]:
        fields = line.split("\t", 11)
        if len(fields) != 12 or fields[0] != "5":
            continue
        word = fields[11].strip()
        try:
            confidence = float(fields[10])
        except ValueError:
            continue
        if not word or not 0 <= confidence <= 100:
            continue
        group = tuple(fields[1:5])
        tokens.append(("\n" if last is not None and group != last else " ") + word)
        last = group
        weighted += confidence * len(word)
        weight += len(word)
        if weight >= 10000:
            break
    score = round(weighted / weight, 1) if weight else None
    if weight < 4 or score is None or score < 45:
        case.check(
            "Local OCR", "limited", "Too little legible text for a reliable reading."
        )
        return ""
    case.check(
        "Local OCR",
        "checked" if score >= 75 else "limited",
        f"Tesseract ({'+'.join(usable)}) read {len(tokens)} words. Mean character-weighted word confidence {score}/100.",
    )
    case.add(
        "ocr.read",
        "Text extraction",
        "extraction",
        "info",
        "Local text recognition",
        "The extracted text was passed to offline content checks.",
        "Character-weighted mean of Tesseract word confidences.",
        "Compare the extracted wording with the image.",
        detector="tesseract",
        source_kind="extraction",
        source="Local Tesseract TSV",
        version="tsv-v1",
        confidence=score / 100,
    )
    return "".join(tokens).strip()[:10000]
