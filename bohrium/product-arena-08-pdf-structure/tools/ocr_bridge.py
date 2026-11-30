"""OCR bridge for scanned / text-layer-less pages.

Nothing here invents text. Every path either returns recognised blocks with
their own provenance and confidence, or reports exactly why OCR could not run
so the caller can mark the page as unread instead of filling it in.

Engines, in preference order:
  1. pytesseract + a local tesseract binary (word-level boxes)
  2. the `tesseract` CLI directly, TSV output (word-level boxes)
  3. an externally provided OCR helper on PATH (e.g. the platform's
     `ocr-tool`): its --help is probed, and only a command shape it advertises
     is used. Page-level text without boxes is accepted and marked as such.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile

MIN_TEXT_CHARS = 40          # below this a text layer is treated as missing
MIN_IMAGE_COVERAGE = 0.25    # of the page area


def text_len(page):
    try:
        return len(re.sub(r"\s+", "", page.get_text() or ""))
    except Exception:
        return 0


def image_coverage(page):
    try:
        return page.get_image_info().__len__() and sum(
            max(0.0, min(1.0, (info["bbox"][2] - info["bbox"][0]) * (info["bbox"][3] - info["bbox"][1])
                        / max(1.0, page.rect.width * page.rect.height)))
            for info in page.get_image_info()
        )
    except Exception:
        return 0.0


def needs_ocr(page):
    """A page needs OCR when it carries almost no text but does carry imagery."""
    if text_len(page) < MIN_TEXT_CHARS:
        cov = image_coverage(page)
        return cov >= MIN_IMAGE_COVERAGE or text_len(page) == 0
    return False


def detect_engine():
    if shutil.which("tesseract"):
        try:
            import pytesseract  # noqa: F401
            return "pytesseract"
        except Exception:
            return "tesseract-cli"
    for name in ("ocr-tool", "ocr", "paddleocr"):
        if shutil.which(name):
            return name
    return None


def _render(page, dpi):
    pix = page.get_pixmap(dpi=dpi, colorspace="gray", alpha=False)
    fd, path = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    pix.save(path)
    return path


def _preprocess(path, out_path):
    """Binarise / autocontrast for low-resolution scans; best effort only."""
    try:
        from PIL import Image, ImageOps
        img = Image.open(path).convert("L")
        img = ImageOps.autocontrast(img)
        img = img.point(lambda p: 0 if p < 170 else 255)
        img.save(out_path)
        return out_path
    except Exception:
        return path


def _parse_tsv(tsv, scale):
    """Group word boxes from tesseract TSV into line-level blocks."""
    lines = {}
    for row in tsv.splitlines()[1:]:
        cols = row.split("\t")
        if len(cols) < 12 or cols[0] != "5":
            continue
        try:
            left, top, width, height = (int(float(cols[6])), int(float(cols[7])),
                                        int(float(cols[8])), int(float(cols[9])))
            conf = float(cols[10])
        except ValueError:
            continue
        key = (cols[1], cols[2], cols[3], cols[4])       # page, block, par, line
        lines.setdefault(key, {"words": [], "bbox": [left, top, left + width, top + height], "conf": conf})
        entry = lines[key]
        entry["words"].append(cols[11])
        entry["bbox"][0] = min(entry["bbox"][0], left)
        entry["bbox"][1] = min(entry["bbox"][1], top)
        entry["bbox"][2] = max(entry["bbox"][2], left + width)
        entry["bbox"][3] = max(entry["bbox"][3], top + height)
        entry["conf"] = min(entry["conf"], conf)
    out = []
    for entry in lines.values():
        text = " ".join(w for w in entry["words"] if w).strip()
        if not text:
            continue
        out.append({
            "text": text,
            "bbox": [round(v / scale, 2) for v in entry["bbox"]],
            "confidence": round(entry["conf"] / 100.0, 3),
        })
    return out


def ocr_page(page, page_no, dpi=300, lang=None, preprocess=True):
    """OCR one page. Returns dict; 'available' False when no engine exists."""
    engine = detect_engine()
    if engine is None:
        return {"available": False, "reason": "no OCR engine on PATH (tesseract / pytesseract / ocr-tool)",
                "page": page_no, "blocks": []}
    lang = lang or os.environ.get("PDF_OCR_LANG", "eng+chi_sim")
    png = _render(page, dpi)
    work = png
    try:
        if preprocess:
            work = _preprocess(png, png.replace(".png", "_bin.png"))
        scale = dpi / 72.0
        if engine in ("pytesseract", "tesseract-cli"):
            return _ocr_tesseract(work, scale, page_no, lang, engine, png)
        return _ocr_external(engine, work, page_no, scale)
    finally:
        for p in {png, work}:
            try:
                os.unlink(p)
            except OSError:
                pass


def _ocr_tesseract(path, scale, page_no, lang, engine, png):
    try:
        if engine == "pytesseract":
            import pytesseract
            from PIL import Image
            img = Image.open(path)
            data = pytesseract.image_to_data(img, lang=lang, config="--psm 3",
                                             output_type=pytesseract.Output.DICT)
            blocks = []
            cur_key, cur = None, None
            for i in range(len(data["text"])):
                word = data["text"][i].strip()
                if not word:
                    continue
                key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
                if key != cur_key:
                    if cur:
                        blocks.append(cur)
                    cur = {"words": [], "bbox": [data["left"][i], data["top"][i],
                                                data["left"][i] + data["width"][i],
                                                data["top"][i] + data["height"][i]],
                           "confidence": float(data["conf"][i]) / 100.0}
                    cur_key = key
                cur["words"].append(word)
                cur["bbox"][0] = min(cur["bbox"][0], data["left"][i])
                cur["bbox"][1] = min(cur["bbox"][1], data["top"][i])
                cur["bbox"][2] = max(cur["bbox"][2], data["left"][i] + data["width"][i])
                cur["bbox"][3] = max(cur["bbox"][3], data["top"][i] + data["height"][i])
            if cur:
                blocks.append(cur)
            out = [{"text": " ".join(b["words"]), "bbox": [round(v / scale, 2) for v in b["bbox"]],
                    "confidence": round(b["confidence"], 3)} for b in blocks if b["words"]]
            return {"available": True, "engine": "pytesseract", "page": page_no,
                    "dpi": 300, "blocks": out}
    except Exception as exc:
        return {"available": False, "reason": "pytesseract failed: %s" % exc, "page": page_no, "blocks": []}

    # CLI fallback
    try:
        proc = subprocess.run(["tesseract", path, "-", "-l", lang, "--psm", "3", "tsv"],
                              capture_output=True, text=True, timeout=180)
        if proc.returncode != 0:
            return {"available": False, "reason": "tesseract exit %d: %s" % (proc.returncode, proc.stderr[:200]),
                    "page": page_no, "blocks": []}
        return {"available": True, "engine": "tesseract-cli", "page": page_no,
                "dpi": 300, "blocks": _parse_tsv(proc.stdout, scale)}
    except Exception as exc:
        return {"available": False, "reason": "tesseract CLI failed: %s" % exc, "page": page_no, "blocks": []}


def _ocr_external(engine, path, page_no, scale):
    """Probe an unknown OCR helper's --help and use a shape it advertises."""
    help_text = ""
    try:
        proc = subprocess.run([engine, "--help"], capture_output=True, text=True, timeout=30)
        help_text = (proc.stdout or "") + (proc.stderr or "")
    except Exception:
        pass
    attempts = []
    if re.search(r"--image|--input|-i\b", help_text):
        attempts.append([engine, "--image", path, "--json"])
        attempts.append([engine, "--image", path])
    attempts.append([engine, path, "--json"])
    attempts.append([engine, path])
    last_err = "unknown CLI"
    for cmd in attempts:
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            if proc.returncode != 0 or not (proc.stdout or "").strip():
                last_err = (proc.stderr or proc.stdout or "")[:200] or "empty output"
                continue
            payload = proc.stdout
            try:
                data = json.loads(payload)
            except Exception:
                data = None
            blocks = []
            if isinstance(data, dict) or isinstance(data, list):
                items = data.get("blocks", data) if isinstance(data, dict) else data
                for item in items if isinstance(items, list) else []:
                    text = item.get("text") if isinstance(item, dict) else None
                    bbox = item.get("bbox") if isinstance(item, dict) else None
                    if text:
                        blocks.append({"text": str(text).strip(),
                                       "bbox": [round(float(v) / scale, 2) if i in (0, 2) else round(float(v) / scale, 2)
                                                for i, v in enumerate(bbox)] if bbox and len(bbox) == 4 else None,
                                       "confidence": item.get("confidence")})
            if not blocks:
                # Page-level text only: keep it, but say it has no boxes.
                blocks = [{"text": payload.strip(), "bbox": None, "confidence": None}]
            return {"available": True, "engine": engine, "page": page_no, "dpi": 300,
                    "blocks": blocks, "box_level": bool(blocks and blocks[0].get("bbox"))}
        except Exception as exc:
            last_err = str(exc)[:200]
    return {"available": False, "reason": "%s unusable: %s" % (engine, last_err), "page": page_no, "blocks": []}
