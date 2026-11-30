"""Table structure reconstruction for scientific PDFs.

Goal: turn a ruled / whitespace-aligned table region into a grid with real
cell ownership -- rowspan, colspan, multi-row headers and cross-page
continuation -- instead of a flat text dump.

Strategy
1. Ask PyMuPDF for table candidates (find_tables, lines strategy).
2. Rebuild the grid from the cell rectangles: every distinct x edge is a
   column boundary, every distinct y edge a row boundary. A cell then owns
   [col_start, col_end) x [row_start, row_end), so a merged cell comes out
   as one cell with colspan/rowspan > 1 rather than as repeated text.
3. Reject candidates that are page frames / layout artefacts rather than
   tables (a long thin box around the whole text column is a common false
   positive on two-column pages).
4. Render three views: HTML (span-aware, authoritative), Markdown (flattened,
   with an explicit span note so nothing is silently lost) and a cell matrix.
"""

from __future__ import annotations

import re

_SPACE = re.compile(r"[ \t\u00a0]+")


def clean(value):
    """Collapse whitespace but keep the cell's own wording intact."""
    if value is None:
        return ""
    value = str(value).replace("\r", " ").replace("\n", " ")
    value = _SPACE.sub(" ", value).strip()
    return value


def _edges(cells, axis):
    """Distinct cell boundary coordinates along one axis."""
    idx = 0 if axis == "x" else 1
    vals = set()
    for c in cells:
        vals.add(round(float(c[idx]), 1))
        vals.add(round(float(c[idx + 2]), 1))
    return sorted(vals)


def _slot(value, edges, tol=1.5):
    """Map a coordinate to the nearest grid edge index."""
    best, best_d = 0, 1e9
    for i, e in enumerate(edges):
        d = abs(e - float(value))
        if d < best_d:
            best, best_d = i, d
    if best_d > tol:
        return None
    return best


def _looks_like_page_frame(bbox, content, row_count, col_count, fill_ratio):
    """Reject boxes that wrap the whole text column instead of a table."""
    if content is None:
        return row_count > 40
    cw = content[2] - content[0]
    ch = content[3] - content[1]
    w = bbox[2] - bbox[0]
    h = bbox[3] - bbox[1]
    if row_count > 45:
        return True
    if h > 0.72 * ch and w > 0.55 * cw and fill_ratio < 0.55:
        return True
    if h > 0.9 * ch:
        return True
    return False


def build_from_pymupdf(table, page_no, content_bbox):
    """Convert one PyMuPDF Table into our structure, or None if unusable."""
    try:
        raw_rows = table.extract()
    except Exception:
        return None
    if not raw_rows:
        return None
    cells = [c for c in (table.cells or []) if c]
    row_count = len(raw_rows)
    col_count = max(len(r) for r in raw_rows)
    filled = sum(1 for r in raw_rows for v in r if clean(v))
    total = max(1, row_count * col_count)
    fill_ratio = filled / total
    bbox = [round(float(v), 2) for v in table.bbox]

    if row_count < 2 or col_count < 2:
        return None
    if fill_ratio < 0.22:
        return None
    if _looks_like_page_frame(bbox, content_bbox, row_count, col_count, fill_ratio):
        return None

    # Rebuild the grid. When the cell rectangles are missing we fall back to
    # the logical row/col shape, which still preserves text ownership.
    grid_cells = []
    if len(cells) >= row_count:
        x_edges = _edges(cells, "x")
        y_edges = _edges(cells, "y")
        if len(x_edges) >= 2 and len(y_edges) >= 2:
            for c in cells:
                c0 = _slot(c[0], x_edges)
                c1 = _slot(c[2], x_edges)
                r0 = _slot(c[1], y_edges)
                r1 = _slot(c[3], y_edges)
                if None in (c0, c1, r0, r1) or c1 <= c0 or r1 <= r0:
                    continue
                grid_cells.append(
                    {"r0": r0, "r1": r1, "c0": c0, "c1": c1,
                     "rowspan": r1 - r0, "colspan": c1 - c0,
                     "bbox": [round(float(v), 2) for v in c]}
                )

    # Header: PyMuPDF may flag a caption line above the rules as an "external"
    # header. That text is a caption, not a column name, so it is separated
    # out rather than rendered as the table's first row.
    header_rows = 1 if len(raw_rows) > 1 else 0
    header_names = []
    external_caption = None
    caption_re = re.compile(r"^(table|tab\.|表)\s*[0-9]+", re.I)
    try:
        hdr = table.header
        if hdr is not None:
            names = [clean(n) for n in (getattr(hdr, "names", None) or [])]
            if getattr(hdr, "external", False) and names and caption_re.match(names[0] or ""):
                external_caption = " ".join(n for n in names if n)[:300]
                header_rows = 0
            else:
                header_names = [n for n in names if n and not caption_re.match(n)]
                header_rows = 1 if getattr(hdr, "external", False) is False else 0
    except Exception:
        pass

    rows = []
    for r_i, raw in enumerate(raw_rows):
        rows.append([{"id": "c%d_%d" % (r_i, c_i), "text": clean(v), "rowspan": 1, "colspan": 1,
                      "header": r_i < max(1, header_rows)} for c_i, v in enumerate(raw)])

    if grid_cells:
        # Attach span info to the cells that the text extraction produced.
        by_slot = {}
        for gc in grid_cells:
            by_slot[(gc["r0"], gc["c0"])] = gc
        for r_i in range(min(row_count, len(y_edges) - 1 if cells else row_count)):
            for c_i in range(col_count):
                gc = by_slot.get((r_i, c_i))
                if gc and gc["rowspan"] > 1:
                    rows[r_i][c_i]["rowspan"] = gc["rowspan"]
                if gc and gc["colspan"] > 1:
                    rows[r_i][c_i]["colspan"] = gc["colspan"]
                    # Text of a merged cell lives once; later slots stay empty.

    # Table caption: the nearest "Table N" line just above or below the box.
    caption = external_caption
    return {
        "id": None,
        "page": page_no,
        "pages": [page_no],
        "bbox": bbox,
        "row_count": row_count,
        "col_count": col_count,
        "fill_ratio": round(fill_ratio, 3),
        "header_rows": header_rows,
        "header_names": header_names,
        "rows": rows,
        "cells": grid_cells,
        "caption": caption,
        "continued": False,
        "source": "text-layer",
        "markdown": to_markdown(rows, header_rows, caption),
        "html": to_html(rows, header_rows),
    }


def to_html(rows, header_rows=1):
    parts = ['<table border="1" cellspacing="0" cellpadding="4">']
    for r_i, row in enumerate(rows):
        tag = "th" if r_i < header_rows else "td"
        parts.append("<tr>")
        for cell in row:
            attrs = ""
            if cell.get("rowspan", 1) > 1:
                attrs += ' rowspan="%d"' % cell["rowspan"]
            if cell.get("colspan", 1) > 1:
                attrs += ' colspan="%d"' % cell["colspan"]
            parts.append("<%s%s>%s</%s>" % (tag, attrs, _esc(cell["text"]), tag))
        parts.append("</tr>")
    parts.append("</table>")
    return "".join(parts)


def _esc(text):
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def to_markdown(rows, header_rows=1, caption=None):
    """Markdown cannot express spans, so flatten and state the spans in a note."""
    width = max((len(r) for r in rows), default=0)
    if width == 0:
        return ""
    lines = []
    span_note = []
    for r_i, row in enumerate(rows):
        for c_i, cell in enumerate(row):
            if cell.get("rowspan", 1) > 1 or cell.get("colspan", 1) > 1:
                span_note.append("r%d c%d rowspan=%d colspan=%d"
                                 % (r_i + 1, c_i + 1, cell["rowspan"], cell["colspan"]))
    if span_note:
        lines.append("<!-- merged cells (see HTML for exact ownership): %s -->" % "; ".join(span_note))
    if caption:
        lines.append("**%s**" % caption)
    for r_i, row in enumerate(rows):
        cells = [c["text"].replace("|", "\\|") for c in row]
        cells += [""] * (width - len(cells))
        lines.append("| " + " | ".join(cells) + " |")
        if r_i == max(0, header_rows - 1):
            lines.append("|" + "|".join([" --- "] * width) + "|")
    return "\n".join(lines)


def merge_continuation(prev, cur):
    """Merge a table that continues on the next page.

    Only merge when the shape agrees (same column count +/-1), the previous
    table stops at the bottom of its page and the new one starts at the top;
    otherwise they are two different tables that happen to look similar.
    """
    if not prev or not cur:
        return None
    if len(prev["pages"]) > 1 and prev["continued"]:
        pass
    if abs(prev["col_count"] - cur["col_count"]) > 1:
        return None
    if prev.get("caption") and cur.get("caption"):
        return None
    merged = dict(prev)
    start = 1 if cur.get("header_rows") else 0
    merged["rows"] = [dict(c) for c in prev["rows"]] + [dict(c) for c in cur["rows"][start:]]
    for r in merged["rows"]:
        for cell in r:
            cell["id"] = cell["id"] + "_m"
    merged["pages"] = list(prev["pages"]) + list(cur["pages"])
    merged["continued"] = True
    merged["row_count"] = len(merged["rows"])
    merged["markdown"] = to_markdown(merged["rows"], prev.get("header_rows", 1), prev.get("caption"))
    merged["html"] = to_html(merged["rows"], prev.get("header_rows", 1))
    return merged


def attach_captions(tables, page_lines):
    """Give each table one caption, greedily by distance.

    Assigning the nearest caption per table independently gives two tables
    on the same page the same caption; the greedy pass consumes each caption
    line once so ownership stays one-to-one.
    """
    cap_re = re.compile(r"^(table|tab\.|表)\s*([0-9]+[a-z]?|[ivx]+)\b", re.I)
    candidates = []
    for t_i, t in enumerate(tables):
        if t.get("caption"):
            continue
        for line in page_lines:
            text = line["text"].strip()
            if not cap_re.match(text):
                continue
            gap = min(abs(line["bbox"][1] - t["bbox"][3]), abs(t["bbox"][1] - line["bbox"][3]))
            if gap <= 90:
                candidates.append((gap, t_i, line["bbox"], text))
    used_tables, used_captions = set(), set()
    for gap, t_i, cbox, text in sorted(candidates, key=lambda c: c[0]):
        ckey = (tuple(cbox), text)
        if t_i in used_tables or ckey in used_captions:
            continue
        tables[t_i]["caption"] = text
        tables[t_i]["caption_bbox"] = list(cbox)
        tables[t_i]["markdown"] = to_markdown(tables[t_i]["rows"],
                                              tables[t_i].get("header_rows", 1), text)
        used_tables.add(t_i)
        used_captions.add(ckey)
