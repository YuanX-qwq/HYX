"""Formula and special-character preservation.

Two jobs:
1. Rebuild inline superscripts / subscripts from span geometry so that
   x^2, a_{i,j} and 10^{-3} do not collapse into x2, ai,j, 10-3.
2. Recognise formula blocks (centred, math-font, symbol-dense, or numbered
   "(12)") and record them as structural elements with their original
   glyphs, their page/bbox, their equation number and any canvas glyphs that
   could not be decoded.

We deliberately do not attempt to understand the mathematics: a formula is
kept as a verbatim glyph string plus an optional linear LaTeX rendering.
When a faithful LaTeX form cannot be derived mechanically, latex is null
rather than a guess.
"""

from __future__ import annotations

import re
import unicodedata

# Characters that signal a mathematical line.
MATH_CHARS = set("=+-−±×÷·∑∏∫∬√≈≠≤≥<>∂∇∞%‰^_{}|→←↑↓⇒⇔∈∉⊂⊃∩∪∅°′″′⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿ")
GREEK = set("αβγδεζηθικλμνξοπρστυφχψωΓΔΘΛΞΠΣΥΦΧΨΩϵϑϕϖϱς")
MATH_FONT_HINTS = ("cmmi", "cmsy", "cmex", "msam", "msbm", "symbol", "stixmath",
                   "math", "euclid", "garamond-math")

# Ligatures and typographic characters seen in real PDFs.
LIGATURES = {
    "\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl",
    "\u00ad": "", "\u2010": "-", "\u2013": "-", "\u2014": "-",
    "\u2212": "-", "\u00a0": " ",
}

_SUPERSCRIPT_DIGITS = {"0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴",
                       "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹"}

# Words that mark a line as prose rather than a formula.
STOPWORDS = {"the", "of", "are", "is", "was", "were", "that", "this", "these",
             "for", "with", "and", "we", "our", "by", "in", "to", "as", "on",
             "at", "from", "it", "its", "has", "have", "be", "been", "not",
             "but", "which", "when", "where", "while", "can", "could", "should",
             "would", "will", "may", "than", "then", "there", "their", "they",
             "also", "such", "each", "both", "all", "more", "most", "only"}


def is_math_span(span):
    font = (span.get("font") or "").lower()
    if any(h in font for h in MATH_FONT_HINTS):
        return True
    text = span.get("text") or ""
    if not text:
        return False
    hits = sum(1 for ch in text if ch in MATH_CHARS or ch in GREEK)
    return hits / max(1, len(text)) > 0.28


def math_density(text):
    if not text:
        return 0.0
    hits = sum(1 for ch in text if ch in MATH_CHARS or ch in GREEK)
    return hits / len(text)


def line_text_with_scripts(line, max_script_chars=4):
    """Rebuild a line's text, marking real superscripts and subscripts.

    Only applied inside a mathematical context: in ordinary prose, a slightly
    smaller glyph is a font artefact, not a power. Inside a formula, a span is
    a script when it is clearly smaller than the dominant font *and* its
    baseline is visibly shifted, which is what separates O(n^2) from a line
    break in the middle of a sentence.
    """
    spans = line.get("spans") or []
    text = "".join(s.get("text", "") for s in spans)
    if not spans:
        return line.get("text", "")
    base = max((s.get("size") or 0) for s in spans)
    if base <= 0:
        return text
    math_context = any(is_math_span(s) for s in spans) or math_density(text) > 0.20
    if not math_context:
        return text
    base_span = next((s for s in spans if (s.get("size") or 0) >= base * 0.95), spans[0])
    base_y = (base_span.get("origin") or (0, base_span["bbox"][3]))[1]
    out, open_kind, buf = [], None, []

    def flush():
        nonlocal open_kind, buf
        if open_kind is not None:
            content = "".join(buf).strip()
            if content and len(content) <= max_script_chars:
                out.append("%s{%s}" % (open_kind, content))
            else:
                out.append("".join(buf))       # too long: keep it as plain text
        open_kind, buf = None, []

    guard = sum(len(s.get("text", "")) for s in spans if (s.get("size") or 0) < base * 0.70)
    if guard > 0.40 * max(1, len(text)):
        # A line that is mostly small glyphs is a formula set in mixed optical
        # sizes; marking every small run as a script would invent boundaries
        # the page does not have, so the raw glyph order is kept instead.
        return text

    for span in spans:
        chunk = span.get("text", "")
        size = span.get("size") or base
        flags = span.get("flags") or 0
        y = (span.get("origin") or (0, span["bbox"][3]))[1]
        # PDF superscript/subscript flags are authoritative; the geometric
        # fallback is deliberately strict so a font's small capitals are not
        # mistaken for a power.
        sup = bool(flags & 1) or (size < base * 0.70 and y < base_y - base * 0.28)
        # PyMuPDF has no subscript flag (bit 1 means italic), so a subscript is
        # only accepted on geometry, and only for a short run.
        sub = (size < base * 0.70 and y > base_y + base * 0.28)
        kind = "^" if sup else ("_" if sub else None)
        if kind and kind == open_kind:
            buf.append(chunk)
        else:
            flush()
            if kind:
                open_kind, buf = kind, [chunk]
            else:
                out.append(chunk)
    flush()
    return "".join(out)


def normalize_glyphs(text):
    """Expand ligatures and unify the minus sign; never drops a character."""
    for src, dst in LIGATURES.items():
        text = text.replace(src, dst)
    return text


def glyph_failures(text):
    """Characters a downstream reader cannot use, kept for honest reporting."""
    bad = []
    for ch in text:
        if ch in ("\ufffd", "\ufffe"):
            bad.append(ch)
        elif unicodedata.category(ch) in ("Co", "Cn", "Cs"):
            bad.append(ch)
    return bad


def equation_number(line):
    text = "".join(s.get("text", "") for s in (line.get("spans") or [])).strip()
    m = re.search(r"\((\d+(?:\.\d+)*|[A-Z]\.?\d+)\)\s*$", text)
    if m and math_density(text) > 0.05:
        return m.group(1)
    return None


def is_formula_line(line, column_width=None, body_size=None):
    """A display formula, not table text and not prose with one symbol.

    Requires either a genuine math font span, a high symbol density in a short
    line, or a numbered equation. Ordinary sentences that mention a variable
    fail all three, and table cells are filtered by the caller using their
    bounding boxes.
    """
    spans = line.get("spans") or []
    if not spans:
        return False
    text = "".join(s.get("text", "") for s in spans).strip()
    if len(text) < 3 or len(text) > 200:
        return False
    if equation_number(line) is not None and math_density(text) > 0.04:
        return True
    has_math_font = any(is_math_span(s) for s in spans)
    density = math_density(text)
    if has_math_font and density > 0.10:
        return True
    if density > 0.30 and len(text) < 90:
        return True
    if density > 0.18 and len(text) < 45:
        return True
    return False


def to_linear_latex(text):
    """Very conservative linear LaTeX conversion for simple display lines.

    Only produced when the whole line is plain ASCII maths with balanced
    braces and scripts; anything ambiguous returns None so that the caller
    reports "no faithful LaTeX" instead of inventing one.
    """
    if not text or len(text) > 160:
        return None
    if any(ord(ch) > 127 for ch in text.replace("−", "-")):
        return None
    cleaned = text.replace("−", "-")
    if cleaned.count("{") != cleaned.count("}"):
        return None
    if not re.fullmatch(r"[A-Za-z0-9\s\+\-\*/=<>(),.\^_{}\[\]|!:;']+", cleaned):
        return None
    # "_" or "^" with more than one following token needs real grouping.
    if re.search(r"[\^_]\s*[A-Za-z0-9]{2,}", cleaned):
        return None
    return cleaned


def _sanitize(text):
    """Replace undecodable control glyphs with U+FFFD and count them."""
    out, issues = [], 0
    for ch in text:
        if unicodedata.category(ch) == "Cc" and ch not in "\t\n":
            out.append("\ufffd")
            issues += 1
        else:
            out.append(ch)
    return "".join(out), issues


def _inside(bbox, boxes):
    for b in boxes:
        if bbox[1] >= b[1] - 2 and bbox[3] <= b[3] + 2 and bbox[0] >= b[0] - 4 and bbox[2] <= b[2] + 4:
            return True
    return False


def collect(line_items, page_no, body_size, exclude_boxes=(), content_width=None):
    """Return formula elements for one page.

    Display equations are distinguished from prose that merely mentions a
    symbol by three independent signals: an equation number, at least two
    genuine math-font spans in one line, or a short symbol-dense line centred
    inside the text block. Lines inside table / figure boxes are skipped, so
    "3x3, 64" in a table cell never becomes a formula.
    """
    out = []
    for line in line_items:
        if _inside(line["bbox"], exclude_boxes):
            continue
        spans = line.get("spans") or []
        if not spans:
            continue
        raw = "".join(s.get("text", "") for s in spans)
        text = line_text_with_scripts(line)
        number = equation_number(line)
        density = math_density(text)
        if len(text.strip()) < 4 or text.strip().endswith("-"):
            continue
        if "@" in text or "http" in text.lower():
            continue
        tokens = re.findall(r"[A-Za-z]{2,}", text)
        if sum(1 for t in tokens if t.lower() in STOPWORDS) >= 2:
            continue                     # a sentence that happens to contain a symbol
        if re.match(r"^[A-Z][a-z]{2,}\s+[a-z]{2,}", text):
            continue                     # "We compare n = 3, 5, 7 ..."
        if not any(ch.isdigit() or ch in MATH_CHARS or ch in GREEK for ch in text):
            continue
        math_font_spans = sum(1 for s in spans if is_math_span(s))
        math_chars = sum(len(s.get("text", "")) for s in spans if is_math_span(s))
        math_font_ratio = math_chars / max(1, len("".join(s.get("text", "") for s in spans)))
        words = len([w for w in text.split() if len(w) > 1])
        long_words = len([w for w in re.split(r"\s+", text) if len(w) >= 3 and w.isalpha()])
        centred = False
        col_range = line.get("col_range")
        if col_range and len(col_range) >= 2 and col_range[1] - col_range[0] > 1:
            centre = (line["bbox"][0] + line["bbox"][2]) / 2.0
            rel = (centre - col_range[0]) / (col_range[1] - col_range[0])
            centred = 0.18 <= rel <= 0.82 and line.width < 0.72 * (col_range[1] - col_range[0])
        elif content_width:
            centre = (line["bbox"][0] + line["bbox"][2]) / 2.0
            centred = abs(centre - 0.5 * content_width) < 0.18 * content_width

        has_equal = "=" in text or "\u2254" in text          # := and =
        has_bigop = any(ch in text for ch in "∑∏∫∬√∂∇")
        accepted = bool(number)
        if not accepted and math_font_ratio > 0.6 and density > 0.10:
            accepted = True                     # the line is mostly set in a math face
        if not accepted and has_bigop and density > 0.18:
            accepted = True
        if not accepted and centred and density > 0.45 and len(text) < 60 and \
                long_words <= 1 and not text.rstrip().endswith((",", ";", "，")):
            accepted = True
        if not accepted and has_equal and math_font_ratio > 0.35 and long_words == 0:
            accepted = True
        if not accepted:
            continue
        if long_words > 3:
            continue
        clean_text, ctrl = _sanitize(text)
        out.append({
            "page": page_no,
            "bbox": [round(v, 2) for v in line["bbox"]],
            "number": number,
            "text": clean_text,
            "raw_text": raw,
            "normalized": normalize_glyphs(clean_text),
            "latex": to_linear_latex(clean_text),
            "glyph_issues": glyph_failures(raw) + (["control-glyph"] * ctrl),
            "source": "text-layer",
        })
    seen, uniq = set(), []
    for f in out:
        key = (f["page"], tuple(f["bbox"]), f["text"])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(f)
    return uniq
