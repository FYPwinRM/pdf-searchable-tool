"""Make a scanned PDF searchable by adding an invisible OCR text layer."""
from __future__ import annotations

import os
import re
import tempfile
import threading
import unicodedata
from pathlib import Path

import pypdfium2 as pdfium
from pypdf import PdfReader, PdfWriter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

try:
    import wordninja

    _WORDCOST = wordninja.DEFAULT_LANGUAGE_MODEL._wordcost
except Exception:
    wordninja = None
    _WORDCOST = None

_engine_local = threading.local()
_FONT_PATH = r"C:/Windows/Fonts/arial.ttf"
_FONT_NAME = "ArialOcr"
_font_registered = False
_font_lock = threading.Lock()


class JobCancelled(Exception):
    """Raised inside make_searchable when the user cancels the job."""


def _get_engine():
    engine = getattr(_engine_local, "engine", None)
    if engine is None:
        from rapidocr_onnxruntime import RapidOCR

        engine = RapidOCR()
        _engine_local.engine = engine
    return engine


def _register_font():
    global _font_registered
    with _font_lock:
        if not _font_registered:
            pdfmetrics.registerFont(TTFont(_FONT_NAME, _FONT_PATH))
            _font_registered = True
    return pdfmetrics.getFont(_FONT_NAME)


def _regex_spacing(text):
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    text = re.sub(r"([A-Za-z])(\d{2,})", r"\1 \2", text)
    text = re.sub(r"(\d{2,})([A-Za-z])", r"\1 \2", text)
    text = re.sub(r"([a-z])(\d)", r"\1 \2", text)
    text = re.sub(r"(\d)([a-z])", r"\1 \2", text)
    text = re.sub(r"(\d)([A-Z])", r"\1 \2", text)
    text = re.sub(r"([A-Za-z0-9%]),([A-Za-z0-9])", r"\1, \2", text)
    text = re.sub(r"(?<![A-Z])([.,;:?!])([A-Za-z])", r"\1 \2", text)
    text = re.sub(r"([A-Za-z]):([0-9])", r"\1: \2", text)
    text = re.sub(r"([)])([A-Za-z(])", r"\1 \2", text)
    text = re.sub(r"([.\]])([\[(])", r"\1 \2", text)
    return text


def _wordninja_parts(word):
    if wordninja is None or _WORDCOST is None:
        return None
    parts = wordninja.split(word.lower())
    if len(parts) < 2 or any(len(p) < 2 for p in parts[1:-1]):
        return None
    if not all(p in _WORDCOST for p in parts):
        return None
    return parts


def _restore_case(parts, original):
    joined = " ".join(parts)
    if original.isupper():
        return joined.upper()
    if original[0].isupper():
        return joined[0].upper() + joined[1:]
    return joined


def _split_glued(text, vocab, vocab_count):
    out = []
    for tok in text.split():
        key = re.sub(r"[^A-Za-z0-9]+$", "", re.sub(r"^[^A-Za-z0-9]+", "", tok)).lower()
        if key and tok[0].isupper() and key in _WORDCOST:
            out.append(tok)
            continue
        if key and tok.isupper() and vocab_count.get(key, 0) >= 2:
            out.append(tok)
            continue
        if re.fullmatch(r"[A-Za-z]{6,}", tok):
            parts = _wordninja_parts(tok)
            if parts:
                tok = _restore_case(parts, tok)
        else:
            def run_repl(m):
                run = m.group(0)
                if run[0].isupper() and run.lower() in _WORDCOST:
                    return run
                if run.isupper() and vocab_count.get(run.lower(), 0) >= 2:
                    return run
                parts = _wordninja_parts(run)
                return _restore_case(parts, run) if parts else run

            tok = re.sub(r"[A-Za-z]{6,}", run_repl, tok)
        out.append(tok)
    return " ".join(out)


def _sanitize(text, vocab, vocab_count):
    if _WORDCOST is not None:
        text = _split_glued(text, vocab, vocab_count)
    text = re.sub(r"\bHONGKONG\b", "HONG KONG", text)
    text = re.sub(r"\bHongkong\b", "Hong Kong", text)
    text = re.sub(r"\bIfeq ui\b", "If equi", text)
    text = re.sub(r"\bIIand\b", "II and", text)
    text = re.sub(r"\bIIl\b", "III", text)
    text = re.sub(r"\batleast\b", "at least", text)
    text = re.sub(r"\bPlatium\b", "Platinum", text)
    text = re.sub(r"\bi Phone\b", "iPhone", text)
    text = re.sub(r"(Table I)\.([A-Z])", r"\1. \2", text)
    font = _register_font()
    char_to_glyph = font.face.charToGlyph
    cleaned = []
    for ch in text:
        if char_to_glyph.get(ord(ch)) is not None:
            cleaned.append(ch)
            continue
        nfkc = unicodedata.normalize("NFKC", ch)
        if nfkc != ch and char_to_glyph.get(ord(nfkc)) is not None:
            cleaned.append(nfkc)
    return "".join(cleaned)


def _existing_text_boxes(page):
    boxes = []
    try:
        form_ref = page["/Resources"]["/XObject"]["/Fm0"]
        form = form_ref.get_object()
        bbox = [float(v) for v in form["/BBox"]]
        corners = [
            (bbox[0], bbox[1]),
            (bbox[2], bbox[1]),
            (bbox[0], bbox[3]),
            (bbox[2], bbox[3]),
        ]
    except Exception:
        return boxes
    data = page.get_contents().get_data()
    m = re.search(
        rb"([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+cm\s+/GS0\s+gs\s+/Fm0\s+Do",
        data,
    )
    if not m:
        return boxes
    a, b, c, d, e, f = (float(x) for x in m.groups())
    pts = [(a * x + c * y + e, b * x + d * y + f) for x, y in corners]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    boxes.append((min(xs), min(ys), max(xs), max(ys)))
    return boxes


def _intersects(ax0, ay0, ax1, ay1, bx0, by0, bx1, by1, pad=3.0):
    return not (ax1 + pad < bx0 or bx1 + pad < ax0 or ay1 + pad < by0 or by1 + pad < ay0)


def make_searchable(src, dst, progress_cb=None, log_cb=None, fix_spacing=True, scale=3.0, cancel_event=None):
    """OCR every page of `src` and write a copy with an invisible text layer to `dst`."""

    def log(msg):
        if log_cb:
            log_cb(msg)

    def progress(done, total):
        if progress_cb:
            progress_cb(done, total)

    def check_cancelled():
        if cancel_event is not None and cancel_event.is_set():
            raise JobCancelled()

    pdf = pdfium.PdfDocument(src)
    page_count = len(pdf)
    log(f"Loaded {Path(src).name}: {page_count} page(s)")

    workdir = tempfile.mkdtemp(prefix="pdfsearch_")
    try:
        meta = []
        for i in range(page_count):
            check_cancelled()
            page = pdf[i]
            w_pt, h_pt = page.get_size()
            pil = page.render(scale=scale).to_pil()
            png = os.path.join(workdir, f"page_{i}.png")
            pil.save(png)
            meta.append({"w_pt": w_pt, "h_pt": h_pt, "w_px": pil.width, "h_px": pil.height})
            progress(i + 1, page_count * 2 + 1)

        engine = _get_engine()
        ocr_pages = []
        for i in range(page_count):
            check_cancelled()
            result, _ = engine(os.path.join(workdir, f"page_{i}.png"))
            lines = []
            if result:
                for box, text, score in result:
                    xs = [p[0] for p in box]
                    ys = [p[1] for p in box]
                    lines.append(
                        {
                            "text": text,
                            "score": float(score),
                            "x": float(min(xs)),
                            "y": float(min(ys)),
                            "w": float(max(xs) - min(xs)),
                            "h": float(max(ys) - min(ys)),
                        }
                    )
            ocr_pages.append(lines)
            log(f"OCR page {i + 1}/{page_count}: {len(lines)} line(s)")
            progress(page_count + i + 1, page_count * 2 + 1)

        all_lines = [_regex_spacing(l["text"]) for page in ocr_pages for l in page]
        vocab = set()
        vocab_count = {}
        if fix_spacing:
            for text in all_lines:
                for tok in text.split():
                    k = re.sub(r"[^A-Za-z0-9]+$", "", re.sub(r"^[^A-Za-z0-9]+", "", tok)).lower()
                    if k:
                        vocab.add(k)
                        vocab_count[k] = vocab_count.get(k, 0) + 1

        _register_font()
        overlay = canvas.Canvas(os.path.join(workdir, "overlay.pdf"))
        overlay.setPageCompression(1)

        reader = PdfReader(src)
        per_page = []
        for i, page in enumerate(reader.pages):
            check_cancelled()
            meta_i = meta[i]
            w_pt, h_pt = meta_i["w_pt"], meta_i["h_pt"]
            ppp = meta_i["w_px"] / w_pt
            existing = _existing_text_boxes(page)
            try:
                existing_text_chars = len(page.extract_text() or "")
            except Exception:
                existing_text_chars = 0

            overlay.setPageSize((w_pt, h_pt))
            overlay._code.append("3 Tr")
            kept = 0
            if existing_text_chars < 300:
                for line in ocr_pages[i]:
                    x0_px, y0_px = line["x"], line["y"]
                    x1_px, y1_px = line["x"] + line["w"], line["y"] + line["h"]
                    x0 = x0_px / ppp
                    x1 = x1_px / ppp
                    y1 = h_pt - y0_px / ppp
                    y0 = h_pt - y1_px / ppp
                    if any(
                        _intersects(x0, y0, x1, y1, bx0, by0, bx1, by1)
                        for bx0, by0, bx1, by1 in existing
                    ):
                        continue
                    text = _sanitize(_regex_spacing(line["text"].strip()), vocab, vocab_count)
                    if not text:
                        continue
                    size = max(4.0, min(10.5, (y1 - y0) * 0.92))
                    baseline = y0 + (y1 - y0) * 0.16
                    overlay.setFont(_FONT_NAME, size)
                    overlay.drawString(x0, baseline, text)
                    kept += 1
            overlay.showPage()
            per_page.append({"kept": kept, "existing_text": existing_text_chars})
            log(
                f"Text layer page {i + 1}: {kept} line(s) "
                + ("(already searchable)" if existing_text_chars >= 300 else "")
            )

        overlay.save()

        check_cancelled()

        overlay_reader = PdfReader(os.path.join(workdir, "overlay.pdf"))
        writer = PdfWriter()
        for i, page in enumerate(reader.pages):
            if per_page[i]["kept"] > 0:
                page.merge_page(overlay_reader.pages[i])
            writer.add_page(page)
        with open(dst, "wb") as f:
            writer.write(f)
        progress(page_count * 2 + 1, page_count * 2 + 1)
        total_kept = sum(p["kept"] for p in per_page)
        log(f"Saved {Path(dst).name} ({total_kept} text line(s) added)")
        return {"pages": page_count, "lines_added": total_kept, "output": dst}
    finally:
        pdf.close()
        for p in Path(workdir).glob("*"):
            try:
                p.unlink()
            except OSError:
                pass
        try:
            Path(workdir).rmdir()
        except OSError:
            pass
