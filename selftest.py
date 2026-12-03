"""Self-test helpers for the PDF Searchable Tool."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
OUTPUT_DIR = BASE / "output"
_FONT_PATH = "C:/Windows/Fonts/arial.ttf"


def _package_version(name):
    import importlib

    module = importlib.import_module(name)
    version = getattr(module, "__version__", None)
    return version if version else "imported"


def _check_output_dir():
    OUTPUT_DIR.mkdir(exist_ok=True)
    probe = OUTPUT_DIR / ".selftest_probe"
    probe.write_text("ok")
    probe.unlink()
    return "writable"


def _check_ocr():
    from PIL import Image, ImageDraw
    from rapidocr_onnxruntime import RapidOCR

    image = Image.new("RGB", (600, 120), "white")
    ImageDraw.Draw(image).text((20, 40), "HELLO 123", fill="black")
    probe = OUTPUT_DIR / ".selftest_img.png"
    image.save(probe)
    try:
        engine = RapidOCR()
        result, _ = engine(str(probe))
        text = " ".join(item[1] for item in (result or []))
        return f"recognized '{text.strip()}'"
    finally:
        try:
            probe.unlink()
        except OSError:
            pass


def run_selftest():
    """Run all checks and return a list of result dicts."""
    results = []

    def add(name, fn):
        start = time.perf_counter()
        try:
            detail = fn()
            results.append(
                {
                    "name": name,
                    "ok": True,
                    "detail": str(detail),
                    "ms": (time.perf_counter() - start) * 1000,
                }
            )
        except Exception as exc:
            results.append(
                {
                    "name": name,
                    "ok": False,
                    "detail": f"{type(exc).__name__}: {exc}",
                    "ms": (time.perf_counter() - start) * 1000,
                }
            )

    add(
        "Python",
        lambda: f"{sys.version_info.major}.{sys.version_info.minor}."
        f"{sys.version_info.micro}",
    )
    for package in (
        "nicegui",
        "pypdfium2",
        "pypdf",
        "reportlab",
        "PIL",
        "onnxruntime",
        "wordninja",
    ):
        add(f"Package {package}", lambda p=package: _package_version(p))
    add("Font Arial", lambda: f"found ({os.path.getsize(_FONT_PATH)} bytes)")
    add("Output dir", _check_output_dir)
    add("Worker count", lambda: max(1, min(2, os.cpu_count() or 2)))
    add("OCR engine (benchmark)", _check_ocr)
    return results
