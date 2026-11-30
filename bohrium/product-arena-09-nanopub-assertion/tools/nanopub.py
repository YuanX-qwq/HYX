#!/usr/bin/env python3
"""nanopub.py — turn a paper into atomic, evidence-bound nanopublications.

Pipeline: PDF/text -> flow text with page+offset map -> sections -> sentences ->
atomic assertions -> light triple -> minimal evidence span -> quality checks ->
result.json + TriG + CSV + audit.md.

Deterministic, standard library only for the core path. PDF text is taken from
PyMuPDF/pdfminer/pypdf/pdftotext when one is importable; a text file is accepted
directly, which is how the bundled demo runs.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

SKILL_VERSION = "1.0.0"
TASK_ID = "product-arena-09-0e8befd4"

# ---------------------------------------------------------------- text loading
CJK = r"\u4e00-\u9fff"


def tidy(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _pdf_pymupdf(path: Path):
    try:
        import pymupdf as fitz  # noqa: F401
    except Exception:
        try:
            import fitz
        except Exception:
            return None
    doc = fitz.open(str(path))
    pages = []
    for i, page in enumerate(doc, start=1):
        pages.append({"page": i, "text": page.get_text("text")})
    return pages, "pymupdf"


def _pdf_pdfminer(path: Path):
    try:
        from pdfminer.high_level import extract_pages
        from pdfminer.layout import LTTextContainer
    except Exception:
        return None
    pages = []
    for i, layout in enumerate(extract_pages(str(path)), start=1):
        buf = []
        for element in layout:
            if isinstance(element, LTTextContainer):
                buf.append(element.get_text())
        pages.append({"page": i, "text": "".join(buf)})
    return pages, "pdfminer"


def _pdf_pypdf(path: Path):
    try:
        from pypdf import PdfReader
    except Exception:
        return None
    reader = PdfReader(str(path))
    pages = [{"page": i, "text": (p.extract_text() or "")}
             for i, p in enumerate(reader.pages, start=1)]
    return pages, "pypdf"


def _pdf_pdftotext(path: Path):
    exe = None
    for cand in ("pdftotext", "pdftotext.exe"):
        try:
            subprocess.run([cand, "-v"], capture_output=True, timeout=10, check=False)
            exe = cand
            break
        except Exception:
            continue
    if not exe:
        return None
    out = path.with_suffix(".pdftotext.txt")
    try:
        subprocess.run([exe, "-layout", str(path), str(out)], capture_output=True,
                       timeout=120, check=True)
        raw = read_text(out)
    except Exception:
        return None
    pages = [{"page": i + 1, "text": t} for i, t in enumerate(raw.split("\f")) if t.strip()]
    return pages, "pdftotext"


def extract_pages(path: Path) -> dict:
    """Return {pages:[{page,text}], backend, sha256, chars}. Never invents text."""
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    attempts = []
    for fn in (_pdf_pymupdf, _pdf_pdfminer, _pdf_pypdf, _pdf_pdftotext):
        try:
            got = fn(path)
        except Exception as exc:  # a broken PDF should surface as a status, not a crash
            attempts.append(f"{fn.__name__}: {type(exc).__name__}")
            got = None
        if got:
            pages, backend = got
            chars = sum(len(p["text"]) for p in pages)
            if chars > 40:
                return {"pages": pages, "backend": backend, "sha256": digest,
                        "chars": chars, "attempts": attempts}
            attempts.append(f"{fn.__name__}: only {chars} chars (likely scanned, no text layer)")
    return {"pages": [], "backend": None, "sha256": digest, "chars": 0,
            "attempts": attempts}


# ---------------------------------------------------------------- flow text
LIGATURES = {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl", "\u00ad": ""}


def build_flow(pages: list[dict]) -> tuple[str, list[tuple[int, int]], list[int]]:
    """De-hyphenate and join page text into one flow string, keeping line breaks
    (they carry section headings) while collapsing runs of spaces.

    Returns (flow, mapping, page_starts) where mapping[i] = (page_no, raw_offset)
    for every flow character, so any span can be traced back to page + offset.
    """
    mapping: list[tuple[int, int]] = []
    page_starts: list[int] = []
    out: list[str] = []
    for p in pages:
        raw = p["text"].replace("\r\n", "\n").replace("\r", "\n")
        page_starts.append(len("".join(out)))
        i = 0
        while i < len(raw):
            ch = raw[i]
            if ch == "-" and i + 1 < len(raw) and raw[i + 1] == "\n" and i + 2 < len(raw) \
                    and raw[i + 2].islower():
                i += 2
                continue
            if ch in LIGATURES:
                for c in LIGATURES[ch]:
                    out.append(c)
                    mapping.append((p["page"], i))
                i += 1
                continue
            if ch == "\t":
                ch = " "
            if ch == " ":
                # collapse a run of spaces into one
                j = i
                while j < len(raw) and raw[j] in " \t":
                    j += 1
                out.append(" ")
                mapping.append((p["page"], i))
                i = j
                continue
            out.append(ch)
            mapping.append((p["page"], i))
            i += 1
        out.append("\n\n")
        mapping.extend([(p["page"], len(raw))] * 2)
    return "".join(out), mapping, page_starts


def locate(mapping: list[tuple[int, int]], flow: str, start: int, end: int) -> dict:
    start = max(0, min(start, len(flow) - 1))
    end = max(start + 1, min(end, len(flow)))
    page_a, off_a = mapping[start]
    page_b, off_b = mapping[end - 1]
    return {"page": page_a, "page_end": page_b,
            "offset_in_page": off_a, "offset_end_in_page": off_b,
            "char_span_in_flow": [start, end]}


# ---------------------------------------------------------------- structure
HEADING_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*\.?\s+)?(Abstract|Introduction|Related Work|Background|"
    r"Method(?:s|ology)?|Approach|Experiments?|Results?|Discussion|Conclusion|"
    r"References|Acknowledg\w*|Appendix)\b", re.I)
HEADING_ZH_RE = re.compile(r"^(?:\d+(?:\.\d+)*\s*)?(摘要|引言|前言|相关工作|方法|实验|结果|讨论|结论|参考文献)\s*$")
STOP_SECTIONS = {"references", "acknowledgments", "appendix", "参考文献", "致谢", "附录"}


def sections(flow: str) -> list[dict]:
    """Split into sections by heading lines; keep offsets and the offset where the
    heading text itself ends (so it never leaks into the first sentence)."""
    heads = []
    pos = 0
    for ln in flow.split("\n"):
        s = ln.strip()
        if s and len(s) <= 200:
            m = HEADING_RE.match(s) or HEADING_ZH_RE.match(s)
            if m and s[:1].islower():
                m = None
            if m:
                word = m.group(0).strip()
                rest = s[len(word):len(word) + 1]
                if len(word) <= 30 and (len(s) <= 80 or rest in (" ", ":", "")):
                    name = re.sub(r"^\d+(?:\.\d+)*\.?\s*", "", word).strip()
                    heads.append((pos, name, pos + len(word)))
        pos += len(ln) + 1
    out = []
    for i, (off, name, head_end) in enumerate(heads):
        end = heads[i + 1][0] if i + 1 < len(heads) else len(flow)
        out.append({"name": name, "start": off, "head_end": head_end, "end": end})
    out = [s for s in out if s["end"] - s["start"] > 300]
    if not out:
        return [{"name": "Body", "start": 0, "head_end": 0, "end": len(flow)}]
    if out[0]["start"] > 0:
        out.insert(0, {"name": "Front matter", "start": 0, "head_end": 0,
                       "end": out[0]["start"]})
    return out


SENT_END = re.compile(r"[。！？]|[.!?](?=\s|$)")
ABBREV = {"e.g", "i.e", "et al", "fig", "figs", "eq", "eqs", "vs", "approx", "no",
          "dr", "ref", "refs", "sec", "tab", "al", "cf", "resp"}


def _is_abbrev(flow: str, pos: int) -> bool:
    head = flow[max(0, pos - 12):pos].lower()
    tail = re.split(r"[^a-z.]", head)[-1]
    return tail.rstrip(".") in ABBREV


def sentences(flow: str, start: int, end: int) -> list[dict]:
    text = flow[start:end]
    out, cur = [], 0
    for m in SENT_END.finditer(text):
        p = m.start()
        if text[p] == "." and _is_abbrev(text, p):
            continue
        rest = text[m.end():m.end() + 3].lstrip()
        if text[m.start()] in "。！？":
            pass  # CJK sentence-final punctuation always ends the sentence
        elif rest and not (rest[0].isupper() or rest[0].isdigit()
                           or rest[0] in "（([\u4e00"):
            continue
        piece = text[cur:m.end()]
        if piece.strip():
            out.append({"start": start + cur, "end": start + m.end(), "text": piece})
        cur = m.end()
    tail = text[cur:]
    if tail.strip():
        out.append({"start": start + cur, "end": end, "text": tail})
    merged = []
    for s in out:
        clean = re.sub(r"[^A-Za-z\u4e00-\u9fff]", "", s["text"])
        if re.match(r"^\s*(Fig(ure)?|Table|图|表)\s*\d", s["text"]):
            continue  # a caption is not a claim; never glue it onto the sentence before
        if merged and len(clean) < 12:
            merged[-1]["end"] = s["end"]
            merged[-1]["text"] = flow[merged[-1]["start"]:s["end"]]
        else:
            merged.append(dict(s))
    return merged


# ---------------------------------------------------------------- atomicity
VERBS = {
    "is", "are", "was", "were", "be", "has", "have", "had", "can", "could", "may",
    "achieve", "achieves", "achieved", "obtain", "obtains", "obtained", "reach",
    "reaches", "reached", "gain", "gains", "gained", "show", "shows", "showed",
    "demonstrate", "demonstrates", "propose", "proposes", "proposed", "present",
    "presents", "train", "trains", "trained", "evaluate", "evaluates", "test",
    "tests", "improve", "improves", "improved", "reduce", "reduces", "reduced",
    "increase", "increases", "increased", "outperform", "outperforms", "contain",
    "contains", "use", "uses", "used", "report", "reports", "win", "wins",
    "require", "requires", "remain", "remains", "suggest", "suggests", "indicate",
    "indicates", "find", "finds", "compare", "compares", "exceed", "exceeds",
}
ZH_VERBS = ["达到", "优于", "提高", "提升", "降低", "减少", "提出", "表明", "显示",
            "使用", "采用", "包含", "获得", "取得", "超过", "是", "为", "证明"]

SPLIT_CONJ = re.compile(r"\s*(?:;|；|,\s+(?:and|whereas|while|but)\s+|，\s*(?:并且|而且|但|而|同时)\s*)\s*", re.I)


def has_verb(text: str) -> bool:
    if any(v in text for v in ZH_VERBS):
        return True
    return any(t.lower() in VERBS for t in re.findall(r"[A-Za-z][A-Za-z\-]+", text))


def split_atoms(text: str) -> list[tuple[int, int]]:
    """Split a sentence into clause spans; each side must carry a verb."""
    spans, cur = [], 0
    for m in SPLIT_CONJ.finditer(text):
        left, right = text[cur:m.start()], text[m.end():]
        if has_verb(left) and has_verb(right) and len(left.split()) >= 3 and len(right.split()) >= 3:
            spans.append((cur, m.start()))
            cur = m.end()
    spans.append((cur, len(text)))
    # relative clause: ", which <verb> ..." becomes its own atom with the antecedent
    out = []
    for a, b in spans:
        piece = text[a:b]
        m = re.search(r",?\s+(?:which|that)\s+", piece)
        if m and has_verb(piece[m.end():]) and len(piece[m.end():].split()) >= 3:
            out.append((a, a + m.start()))
            out.append((a + m.end(), b))
        else:
            out.append((a, b))
    return [(a, b) for a, b in out if text[a:b].strip()]


NEG_RE = re.compile(r"\b(not|no|never|cannot|without|fail(?:s|ed)? to)\b|不|未|没有|无法", re.I)
MODAL_RE = re.compile(r"\b(may|might|could|suggest\w*|indicat\w*|likely|possible|appears? to|"
                      r"potential\w*|probably)\b|可能|或许|提示|有望", re.I)
QUANT_RE = re.compile(r"\b(all|every|always|never|any|none|only)\b|所有|全部|总是|从不", re.I)
COND_RE = re.compile(
    r"\b(on|in|for|with|under|using|across|compared (?:with|to)|when|after|before)\b\s+[^,;.]{2,60}"
    r"|在[^，。；]{1,40}(?:上|中|下|时)|对于[^，。；]{1,30}", re.I)
NUM_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(%|percent|×|x\b|times|layers?|parameters?|images?|"
                    r"classes|epochs?|GB|MB|ms|s\b|K\b|M\b)?")


def atom_features(text: str) -> dict:
    neg = bool(NEG_RE.search(text))
    modal = MODAL_RE.search(text)
    conds = [m.group(0).strip() for m in COND_RE.finditer(text)][:3]
    quants = []
    for m in NUM_RE.finditer(text):
        val, unit = m.group(1), (m.group(2) or "").strip()
        quants.append({"value": val, "unit": unit, "surface": m.group(0).strip()})
    return {"negated": neg, "modality": "tentative" if modal else "asserted",
            "modality_cue": modal.group(0) if modal else "",
            "conditions": conds, "quantities": quants,
            "universal_quantifier": bool(QUANT_RE.search(text))}


# ---------------------------------------------------------------- triples
PRED_MAP = [
    (("outperform", "beat", "surpass", "优于", "超过"), "outperforms"),
    (("improve", "提升", "提高", "改善"), "improves"),
    (("reduce", "降低", "减少", "下降"), "reduces"),
    (("increase", "增长", "增加"), "increases"),
    (("achieve", "obtain", "reach", "gain", "达到", "获得", "取得", "win", "won"), "achieves"),
    (("propose", "present", "introduce", "提出"), "proposes"),
    (("evaluate", "test", "assess", "评测", "评估"), "evaluates"),
    (("train", "训练"), "trains"),
    (("use", "apply", "采用", "使用"), "uses"),
    (("contain", "include", "包含", "包括"), "contains"),
    (("show", "demonstrate", "report", "find", "suggest", "indicate", "表明", "显示", "证明"), "reports"),
    (("require", "需要"), "requires"),
    (("remain", "保持"), "remains"),
    (("compare", "对比"), "comparesTo"),
    (("leads to", "led to", "results in", "导致", "引起"), "causes"),
    (("is", "are", "was", "were", "has", "have", "had", "是", "为", "成为", "属于", "具有"), "hasProperty"),
]
PP_LEAD = re.compile(r"^(?:On|In|For|With|Under|Using|Across|Compared (?:with|to)|When|After|Before|"
                     r"在|对于|与|相比)[^,，]{0,60}[,，]\s*", re.I)
DET = re.compile(r"^(the|a|an|this|these|those|our|its|their|we|it|they)\s+", re.I)


def triple(text: str) -> dict:
    cond_prefix = ""
    body = tidy(text)
    adv = re.match(r"^(?:Solely |Partly |Mainly |Largely )?(?:Due to|Because of|Driven by|"
                   r"Inspired by|Based on|Instead of|Owing to)[^,]{0,90},", body, re.I)
    if adv:
        cond_prefix = adv.group(0).rstrip(",")
        body = body[adv.end():].lstrip()
    m = PP_LEAD.match(body)
    if m:
        cond_prefix = (cond_prefix + " " + m.group(0).strip().rstrip(",，")).strip()
        body = body[m.end():]
    pp2 = re.match(r"^(On|In|For|With|Under|Using|Across|Compared (?:with|to)|When|After|Before)"
                   r"\s+(.{2,50}?)\s+(we|they|it|this|these|our)\b", body, re.I)
    if pp2:
        cond_prefix = (cond_prefix + " " + pp2.group(1) + " " + pp2.group(2)).strip()
        body = body[pp2.start(3):]
    verb = None
    cands = []
    masked = re.sub(r"\([^)]{0,80}\)", lambda m: " " * len(m.group(0)), body)
    for words, pred in PRED_MAP:
        for w in words:
            mm = (re.search(rf"\b{re.escape(w)}(?:s|es|ed|d|ing)?\b", masked, re.I)
                  if w.isascii() else re.search(re.escape(w), masked))
            if mm:
                cands.append((mm.start(), mm, pred))
                break
    if cands:
        cands.sort(key=lambda x: x[0])
        _, verb, pred_name = cands[0]
    if not verb:
        guess = re.search(r"\b([A-Za-z]{4,}(?:ed|ing))\b", body)
        if guess and guess.start() > 2:
            subj = body[:guess.start()].strip(" ,，")
            if subj and len(subj) > 2:
                return {"subject": subj[:120], "predicate": "relatedTo",
                        "object": body[guess.end():].strip(" ,，.")[:200],
                        "relation": "relatedTo", "direction_flag": "verb-guess",
                        "verb_surface": guess.group(0),
                        "condition_prefix": cond_prefix}
        return {"subject": "", "predicate": "", "object": body.strip()[:160],
                "relation": "", "direction_flag": "no-verb", "verb_surface": "",
                "condition_prefix": cond_prefix}
    subj = body[:verb.start()].strip(" ,，")
    obj = body[verb.end():].strip(" ,，.")
    subj = re.sub(r"^(however|moreover|therefore|thus|in addition|also|here|as a result)[,，]?\s*", "",
                  subj, flags=re.I)
    head = re.sub(r"\s+(?:can|will|must|should|may|might|could|would|is|are|was|were|be|been|"
                  r"being|has|have|had|to|still|also)$", "", subj.strip(), flags=re.I)
    return {"subject": head[:120], "predicate": pred_name, "object": obj[:200],
            "relation": pred_name, "direction_flag": "ok",
            "verb_surface": verb.group(0),
            "condition_prefix": cond_prefix}


# ---------------------------------------------------------------- evidence
STOP = set("""a an the of in on for with and or to from by as at is are was were be been
this that these those we our it its their they which that than can may using used
has have had not no all any only more most less least such via into over under
thesis paper work study result results method methods approach model models""".split())


def tokens(text: str) -> list[str]:
    return [t.lower() for t in re.findall(rf"[A-Za-z][A-Za-z\-]{{1,}}|\d+(?:\.\d+)?|[{CJK}]{{1,4}}", text)]


def anchors_for(atom: dict, tri: dict) -> list[str]:
    """Tokens the evidence must contain: subject head, the verb as written,
    object head, and every number."""
    out = []
    for src in (tri.get("subject", ""), tri.get("object", "")):
        got = 0
        for t in tokens(src):
            if t not in STOP and len(t) > 1:
                out.append(t)
                got += 1
                if got >= 2:
                    break
    vs = tri.get("verb_surface", "")
    if vs:
        out.append(vs.lower())
    for q in atom["features"]["quantities"][:2]:
        out.append(q["value"])
    seen, uniq = set(), []
    for a in out:
        if a not in seen:
            seen.add(a)
            uniq.append(a)
    return uniq


NOISE_RE = re.compile(r"https?://|www\.|\bFigure \d+[.:]|\bTable \d+[.:]|^\s*\(?\d+e\d|"
                      r"©|arXiv:|Preprint|Under review|Accepted (?:at|by)|Proceedings of the", re.I)


CAPTION_MERGE_RE = re.compile(r"^[A-Z][^.]{0,70}\.\s+[a-z]")


def caption_merged(text: str) -> bool:
    """A figure label glued to its caption, e.g. "Residual learning: a building block.
    are comparably good ..." — the leading fragment has no subject-verb structure."""
    if not CAPTION_MERGE_RE.match(text):
        return False
    head = text.split(". ", 1)[0]
    return not has_verb(head) or len(head.split()) <= 8


def is_noise(text: str) -> bool:
    if NOISE_RE.search(text):
        return True
    digits = sum(c.isdigit() for c in text)
    if len(text) > 20 and digits / len(text) > 0.18:
        return True
    if re.match(r"^\s*\(?\d+(?:\.\d+)?\)?\s", text) and digits / max(1, len(text)) > 0.1:
        return True
    return False


def valid_atom(text: str, flow: str, sent: dict, a0: int) -> bool:
    """A usable assertion needs a subject, a verb, and a real clause — not a
    continuation fragment, a citation bracket, or a table row."""
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    if len(text) < (15 if cjk / max(1, len(text)) > 0.3 else 30) or not has_verb(text):
        return False
    if not (text[0].isupper() or text[0] in "(\uff08"
            or re.match(r"[\u4e00-\u9fff]", text[0])):
        return False
    if re.match(r"^(and|but|which|that|where|while|or)\b", text, re.I):
        return False
    if len(re.findall(r"[A-Za-z]+", text)) > 70:
        return False
    if text.count("[") >= 3:  # citation cluster, not a claim
        return False
    subj = text.split(",")[0]
    if re.match(r"^(It|This|These|They|We|Here|There)\b", subj) and a0 == 0:
        pass  # pronoun subject is allowed; antecedent comes from history
    return True


def expand_clause(flow: str, ev: dict, sent: tuple[int, int]) -> dict:
    """A clause shorter than 60 chars is too thin to stand as evidence: grow it to
    the sentence that contains it, but never past the sentence."""
    out = dict(ev)
    if len(out["snippet"]) >= 60:
        return out
    s, e = sent
    lo, hi = max(s, out["start"]), min(e, out["end"])
    while lo > s and flow[lo - 1] not in " .;:,":
        lo -= 1
    while hi < e and flow[hi] not in " .;:,":
        hi += 1
    if hi < e and flow[hi] in ".。":
        hi += 1
    snippet = flow[lo:hi].strip()
    if len(snippet) < len(out["snippet"]):
        return out
    out.update({"snippet": snippet, "start": lo, "end": hi})
    return out


def bind_evidence(flow: str, span: tuple[int, int], anchors: list[str],
                  history: list[tuple[int, int]]) -> dict:
    """Smallest contiguous window around the anchors; fall back to previous sentences
    when an anchor (usually a pronoun subject) lives there."""
    start, end = span
    text = flow[start:end]
    low = text.lower()
    missing = [a for a in anchors if a.lower() not in low]
    scope = "sentence"
    used = [(start, end)]
    if missing:
        for prev in reversed(history[-2:]):
            ptext = flow[prev[0]:prev[1]]
            still = [a for a in missing if a.lower() not in ptext.lower()]
            if len(still) < len(missing):
                used.insert(0, prev)
                missing = still
                scope = "cross-sentence"
            if not missing:
                break
    w_start, w_end = used[0][0], used[-1][1]
    snippet = flow[w_start:w_end].strip()
    lead = len(flow[w_start:w_end]) - len(flow[w_start:w_end].lstrip())
    return {"snippet": snippet, "start": w_start + lead, "end": w_end,
            "scope": scope, "anchors_present": [a for a in anchors if a not in missing],
            "anchors_missing": missing}


def minimize(flow: str, ev: dict, anchors: list[str]) -> dict:
    """Shrink the window to the shortest span that still holds every present anchor."""
    start, end = ev["start"], ev["end"]
    text = flow[start:end]
    present = [a for a in anchors if a in text.lower()]
    if not present:
        return ev

    def holds(s: int, e: int) -> bool:
        seg = flow[s:e].lower()
        return all(a in seg for a in present)

    # binary shrink from both ends, snapped to word boundaries
    lo, hi = start, end
    moved = True
    while moved:
        moved = False
        for cand in (lo + max(1, (hi - lo) // 8), hi - max(1, (hi - lo) // 8)):
            pass
        step = max(1, (hi - lo) // 10)
        if holds(lo + step, hi) and lo + step < hi:
            lo += step
            moved = True
        if holds(lo, hi - step) and hi - step > lo:
            hi -= step
            moved = True
    while lo > start and flow[lo - 1] not in " .;,":
        lo -= 1
    while hi < end and flow[hi] not in " .;,":
        hi += 1
    out = dict(ev)
    out.update({"snippet": flow[lo:hi].strip(), "start": lo, "end": hi})
    return out


# ---------------------------------------------------------------- checks
RELATION_REVERSE = {"outperforms", "improves", "reduces", "increases", "comparesTo", "contains"}


def checks_for(atom: dict, tri: dict, ev: dict, paper: dict) -> list[dict]:
    out = []
    f = atom["features"]
    if f["universal_quantifier"] and not f["conditions"]:
        out.append({"code": "NP-BROAD", "severity": "medium", "rule": "R1",
                    "detail": "universal quantifier without a stated scope or condition"})
    if ev["anchors_missing"]:
        out.append({"code": "NP-EVIDENCE-INSUFFICIENT", "severity": "high", "rule": "R2",
                    "detail": "evidence lacks anchor(s): " + ", ".join(ev["anchors_missing"])})
    if tri["direction_flag"] != "ok":
        out.append({"code": "NP-NO-VERB", "severity": "high", "rule": "R3",
                    "detail": "no predicate found; assertion kept for human reading"})
    if tri.get("predicate") in RELATION_REVERSE and re.search(r"\bby\b|被|由", tri.get("object", "")):
        out.append({"code": "NP-RELATION-DIRECTION", "severity": "medium", "rule": "R4",
                    "detail": "passive/agent phrase may reverse subject and object"})
    no_unit = [q for q in f["quantities"]
               if not q["unit"] and ("." in q["value"] or len(q["value"]) >= 3)
               and not re.search(re.escape(q["value"]) + r"\s*-", atom["text"])]
    if no_unit and not re.search(r"%|percent", atom["text"], re.I):
        out.append({"code": "NP-NUM-UNIT", "severity": "low", "rule": "R5",
                    "detail": "number without a unit: " + ", ".join(q["value"] for q in no_unit[:3])})
    if not paper.get("doi") and not paper.get("arxiv"):
        out.append({"code": "NP-PROVENANCE-INCOMPLETE", "severity": "medium", "rule": "R6",
                    "detail": "no DOI or arXiv id found on the first pages"})
    if f["modality"] == "tentative":
        out.append({"code": "NP-HEDGED", "severity": "info", "rule": "R7",
                    "detail": f"hedged claim (cue: {f['modality_cue']}); do not export as a fact"})
    if f["negated"]:
        out.append({"code": "NP-NEGATED", "severity": "info", "rule": "R8",
                    "detail": "negation detected; polarity must travel with the assertion"})
    if not out:
        out.append({"code": "NP-EVIDENCE-OK", "severity": "info", "rule": "R0",
                    "detail": f"all anchors present in the quoted span "
                              f"({', '.join(ev['anchors_present'][:4])}); predicate matched"})
    elif not any(c["severity"] == "high" for c in out):
        out.append({"code": "NP-EVIDENCE-OK", "severity": "info", "rule": "R0",
                    "detail": "no blocking finding; quoted span contains every anchor"})
    return out


def confidence(ev: dict, checks: list[dict], tri: dict, paper: dict) -> dict:
    score = 0.4 * (1.0 if not ev["anchors_missing"] else 0.4)
    score += 0.3 * (1.0 if tri.get("predicate") else 0.0)
    score += 0.2 * (1.0 if ev["scope"] == "sentence" else 0.6)
    score += 0.1 * (1.0 if (paper.get("doi") or paper.get("arxiv")) else 0.3)
    high = [c for c in checks if c["severity"] == "high"]
    if high:
        score -= 0.15 * len(high)
    if tri.get("predicate") == "relatedTo":
        score -= 0.10
    score = round(max(0.05, min(0.90, score)), 2)
    label = "high" if score >= 0.8 else ("medium" if score >= 0.55 else "low")
    basis = (f"evidence_anchor_coverage={len(ev['anchors_present'])}/"
             f"{len(ev['anchors_present']) + len(ev['anchors_missing'])}, "
             f"scope={ev['scope']}, predicate={'yes' if tri.get('predicate') else 'no'}, "
             f"provenance={'yes' if (paper.get('doi') or paper.get('arxiv')) else 'partial'}")
    return {"score": score, "label": label, "basis": basis,
            "note": "heuristic rubric, not a probability"}


# ---------------------------------------------------------------- paper meta
DOI_RE = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+\b")
ARXIV_RE = re.compile(r"arXiv:\s*(\d{4}\.\d{4,5})(v\d+)?", re.I)
YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")


def paper_meta(pages: list[dict], path: Path, digest: str) -> dict:
    front = "\n".join(p["text"] for p in pages[:2])
    lines = [ln.strip() for ln in front.split("\n") if ln.strip()]
    title = ""
    for ln in lines[:6]:
        if 12 <= len(ln) <= 200 and not re.search(r"@|arxiv|doi|proceedings|conference on", ln, re.I):
            title = ln
            break
    authors = []
    if lines:
        for ln in lines[1:5]:
            if re.search(r"@|university|institute|research|inc\.|ltd", ln, re.I):
                break
            if len(ln) <= 120 and re.search(r"[A-Z][a-z]+ [A-Z]", ln):
                authors.extend([a.strip() for a in re.split(r",| and ", ln) if a.strip()])
    doi = (DOI_RE.search(front).group(0) if DOI_RE.search(front) else "")
    arx = ARXIV_RE.search(front)
    years = [int(m.group(0)) for m in YEAR_RE.finditer(front)]
    year = max([y for y in years if y <= datetime.now().year] or [0])
    venue = ""
    m = re.search(r"(Proceedings of the [^\n]{5,80}|CVPR|ICCV|NeurIPS|NIPS|ICLR|ACL|EMNLP|"
                  r"Nature [A-Z][a-z]+|Science|Cell)\b[^\n]{0,40}", front)
    if m:
        venue = m.group(0).strip()
    return {"title": title, "authors": authors[:8], "doi": doi,
            "arxiv": (arx.group(1) if arx else ""), "year": year, "venue": venue,
            "sha256": digest, "file": path.name, "pages": len(pages),
            "version": "as-provided"}


# ---------------------------------------------------------------- nanopub
PREFIXES = """@prefix np: <http://www.nanopub.org/nschema#> .
@prefix prov: <http://www.w3.org/ns/prov#> .
@prefix pav: <http://purl.org/pav/> .
@prefix dct: <http://purl.org/dc/terms/> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix ex: <https://w3id.org/nanopub-skill/terms#> .
"""


def np_uri(paper: dict, assertion_text: str) -> str:
    h = hashlib.sha256((paper["sha256"] + "|" + assertion_text).encode("utf-8")).hexdigest()
    return f"urn:nanopub:{h}"


def to_trig(nps: list[dict], paper: dict) -> str:
    out = [PREFIXES]
    paper_uri = f"urn:paper:sha256:{paper['sha256'][:16]}"
    for n in nps:
        uri = n["nanopub_id"]
        a, p, o = n["assertion"]["subject"], n["assertion"]["predicate"], n["assertion"]["object"]
        subj = (f"<urn:entity:{hashlib.sha1(a.encode()).hexdigest()[:12]}>" if a
                else "<urn:entity:unknown>")
        obj = (f"<urn:entity:{hashlib.sha1(o.encode()).hexdigest()[:12]}>" if o
               else "<urn:entity:unknown>")
        ev = n["evidence"]
        out.append(f"""
<{uri}> {{
  <{uri}#assertion> {{
    {subj} ex:{p or 'relatedTo'} {obj} .
    <{uri}#assertion> a np:Assertion ;
      ex:text {json.dumps(n['assertion']['text'], ensure_ascii=False)} ;
      ex:polarity "{'negative' if n['assertion']['negated'] else 'positive'}" ;
      ex:modality "{n['assertion']['modality']}" .
  }}
  <{uri}#provenance> {{
    <{uri}#assertion> prov:wasGeneratedBy <{uri}#activity> ;
      prov:hadPrimarySource <{paper_uri}> .
    <{uri}#activity> prov:used <{paper_uri}> ;
      prov:atLocation "{ev['page']}" .
    {subj} ex:evidenceQuote {json.dumps(ev['snippet'], ensure_ascii=False)} ;
      ex:page "{ev['page']}" ;
      ex:charSpan "{ev['char_span'][0]}-{ev['char_span'][1]}" .
  }}
  <{uri}#pubinfo> {{
    <{uri}> a np:Nanopublication ;
      np:hasAssertion <{uri}#assertion> ;
      np:hasProvenance <{uri}#provenance> ;
      np:hasPublicationInfo <{uri}#pubinfo> .
    <{uri}#pubinfo> pav:createdBy <https://w3id.org/nanopub-skill> ;
      pav:createdOn "{n['created'][:10]}"^^xsd:date ;
      dct:source <{paper_uri}> .
  }}
}}""")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- pipeline
def build_result(case: dict, paper_path: Path, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    ext = extract_pages(paper_path) if paper_path.suffix.lower() == ".pdf" else {
        "pages": [{"page": 1, "text": read_text(paper_path)}], "backend": "text",
        "sha256": hashlib.sha256(paper_path.read_bytes()).hexdigest(),
        "chars": len(read_text(paper_path)), "attempts": []}
    pages = ext["pages"]
    if not pages:
        return failed_result(case, paper_path, ext, out_dir)

    flow, mapping, _ = build_flow(pages)
    meta = paper_meta(pages, paper_path, ext["sha256"])
    secs = sections(flow)
    keep = [s for s in secs if s["name"].lower() not in STOP_SECTIONS
            and s["name"] not in STOP_SECTIONS]
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")

    nps, unsupported, dupes, seen, skipped_no_subject = [], [], 0, {}, 0
    prev_spans_by_section: dict[str, list] = {}
    for sec in keep:
        history: list[tuple[int, int]] = []
        body_start = sec.get("head_end") or sec["start"]
        if sec["name"] == "Front matter":
            ab = flow.find("Abstract", sec["start"], sec["end"])
            if ab == -1:
                continue  # title/authors block is not a source of assertions
            body_start = ab + len("Abstract")
        for si, sent in enumerate(sentences(flow, body_start, sec["end"])):
            text = sent["text"].strip()
            cjk_ratio = len(re.findall(r"[\u4e00-\u9fff]", text)) / max(1, len(text))
            min_len = 20 if cjk_ratio > 0.3 else 40
            if len(text) < min_len:
                history.append((sent["start"], sent["end"]))
                continue
            # drop citation-only / caption boilerplate
            if is_noise(text) or caption_merged(text) or (re.match(r"^(Fig(ure)?|Table|图|表)\s*\d", text) and not has_verb(text)):
                history.append((sent["start"], sent["end"]))
                continue
            for a0, a1 in split_atoms(text):
                atom_text = tidy(text[a0:a1].strip(" ,;"))
                if not valid_atom(atom_text, flow, sent, a0):
                    history.append((sent["start"], sent["end"]))
                    continue
                feats = atom_features(atom_text)
                tri = triple(atom_text)
                if not tri["subject"] or len(tri["subject"]) < 3:
                    skipped_no_subject += 1
                    continue
                anchors = anchors_for({"features": feats}, tri)
                span = (sent["start"] + a0, sent["start"] + a0 + len(atom_text))
                ev = bind_evidence(flow, span, anchors, history)
                ev = minimize(flow, ev, anchors)
                ev = expand_clause(flow, ev, (sent["start"], sent["end"]))
                loc = locate(mapping, flow, ev["start"], ev["end"])
                ev_out = {"snippet": tidy(ev["snippet"]), "page": loc["page"],
                          "char_span": [ev["start"], ev["end"]],
                          "offset_in_page": loc["offset_in_page"],
                          "scope": ev["scope"],
                          "anchors_present": ev["anchors_present"],
                          "anchors_missing": ev["anchors_missing"]}
                chk = checks_for({"text": atom_text, "features": feats}, tri, ev, meta)
                conf = confidence(ev, chk, tri, meta)
                if not ev["snippet"] or len(ev["snippet"]) < 15:
                    unsupported.append({"claim": atom_text[:160], "reason": "evidence span empty",
                                        "action_required": "read the page manually"})
                    key = atom_text[:60]
                    if key in seen:
                        dupes += 1
                        continue
                key = re.sub(r"\s+", " ", atom_text.lower())
                if key in seen:
                    dupes += 1
                    continue
                seen[key] = True
                nid = np_uri(meta, atom_text)
                nps.append({
                    "nanopub_id": nid,
                    "assertion_id": f"{nid}#assertion",
                    "assertion": {
                        "text": atom_text, "subject": tri["subject"],
                        "predicate": tri["predicate"], "object": tri["object"],
                        "relation": tri["relation"],
                        "negated": feats["negated"], "modality": feats["modality"],
                        "conditions": feats["conditions"] + ([tri["condition_prefix"]]
                                                             if tri["condition_prefix"] else []),
                        "quantities": feats["quantities"],
                        "universal_quantifier": feats["universal_quantifier"],
                    },
                    "evidence": ev_out,
                    "provenance": {"paper": meta["file"], "sha256": meta["sha256"],
                                   "title": meta["title"], "authors": meta["authors"],
                                   "year": meta["year"], "doi": meta["doi"],
                                   "arxiv": meta["arxiv"], "venue": meta["venue"],
                                   "section": sec["name"], "page": loc["page"]},
                    "confidence": conf,
                    "checks": chk,
                    "created": created,
                })
            history.append((sent["start"], sent["end"]))
            if len(history) > 4:
                history.pop(0)

    # numeric conflict detection on (subject, predicate, object head)
    PRONOUN = re.compile(r"^(we|they|it|this|these|those|our|its|their|he|she|i)$", re.I)
    groups: dict[tuple, list] = {}
    for n in nps:
        a = n["assertion"]
        if PRONOUN.match(a["subject"].strip()) or len(a["subject"].strip()) < 4:
            continue
        METRIC = re.search(r"\b(error|accuracy|f1|map|loss|bleu|perplexity|auc|precision|recall|"
                           r"top-1|top-5|准确率|错误率|精度|召回率)\b", a["object"], re.I)
        obj_head = (METRIC.group(1).lower() if METRIC
                    else next((t for t in tokens(a["object"]) if t not in STOP), ""))
        if not obj_head:
            continue
        key = (a["subject"].lower()[:48], a["predicate"], obj_head)
        groups.setdefault(key, []).append(n)
    conflicts = []
    for key, items in groups.items():
        vals = {}
        for n in items:
            qs = n["assertion"]["quantities"]
            if not qs:
                continue
            q = qs[0]
            vals.setdefault((q["value"], q["unit"]), []).append(n["nanopub_id"])
        values = {v for v, _ in vals}
        units = {u for _, u in vals}
        if len(values) >= 2 and len(units) == 1 and "" not in units:
            ids = [i for v in vals.values() for i in v][:4]
            conflicts.append({"subject": key[0], "predicate": key[1], "metric": key[2],
                              "values": sorted(values), "unit": next(iter(units)),
                              "nanopub_ids": ids,
                              "note": "same subject, relation and metric carry different numbers; "
                                      "check whether the scopes differ before merging"})
            for n in items:
                if any(c["nanopub_ids"] and n["nanopub_id"] in c["nanopub_ids"] for c in conflicts):
                    n["checks"].append({"code": "NP-NUMERIC-CONFLICT", "severity": "medium",
                                        "rule": "R9", "detail": "conflicting values for the same key"})

    trig = to_trig(nps, meta)
    (out_dir / "nanopubs.trig").write_text(trig, encoding="utf-8")
    write_csv(out_dir / "nanopublications.csv", nps)
    (out_dir / "assertions.jsonl").write_text(
        "\n".join(json.dumps({k: n[k] for k in ("nanopub_id", "assertion", "evidence")},
                             ensure_ascii=False) for n in nps) + "\n", encoding="utf-8")
    write_audit(out_dir / "audit.md", meta, nps, conflicts, unsupported)

    err_high = sum(1 for n in nps for c in n["checks"] if c["severity"] == "high")
    status = "success"
    if not nps:
        status = "failed"
    elif unsupported or err_high or not (meta["doi"] or meta["arxiv"]):
        status = "partial"

    result = {
        "case_id": case.get("case_id", paper_path.stem),
        "task_id": case.get("task_id", TASK_ID),
        "status": status,
        "results": {
            "paper": meta,
            "nanopublications": nps,
            "counts": {"assertions": len(nps), "duplicates_skipped": dupes,
                       "skipped_no_subject": skipped_no_subject,
                       "sections_used": [s["name"] for s in keep],
                       "with_high_severity_check": err_high,
                       "conflict_groups": len(conflicts),
                       "unsupported": len(unsupported),
                       "pages": len(pages)},
            "conflicts": conflicts,
            "triple_vocabulary": sorted({n["assertion"]["predicate"] for n in nps if n["assertion"]["predicate"]}),
        },
        "sources": [
            {"source_id": "paper", "locator": f"{meta['file']} sha256:{meta['sha256'][:12]}",
             "locator_type": "file", "quote": f"{meta['title']} ({meta['year']})",
             "note": f"doi={meta['doi'] or '-'} arxiv={meta['arxiv'] or '-'} "
                     f"backend={ext['backend']} chars={ext['chars']}"},
        ] + [{"source_id": "paper", "locator": f"p.{n['evidence']['page']} "
              f"chars {n['evidence']['char_span'][0]}-{n['evidence']['char_span'][1]}",
              "locator_type": "page+offset", "quote": n["evidence"]["snippet"][:180],
              "note": f"evidence for {n['nanopub_id'][:26]}…"} for n in nps[:20]],
        "uncertainty": unsupported + [
            {"claim": c["subject"] + " " + c["predicate"], "reason": c["note"],
             "action_required": "compare the scopes of the two assertions before reuse"}
            for c in conflicts],
        "changes": [{"kind": "decomposition", "target": "sentences",
                     "detail": f"{len(nps)} atomic assertions from {len(keep)} sections; "
                               f"{dupes} duplicates dropped"},
                    {"kind": "evidence", "target": "spans",
                     "detail": "each assertion carries a minimal span with page + char offsets"}],
        "artifacts": [
            {"name": "nanopubs.trig", "path": "nanopubs.trig", "kind": "trig"},
            {"name": "nanopublications.csv", "path": "nanopublications.csv", "kind": "csv"},
            {"name": "assertions.jsonl", "path": "assertions.jsonl", "kind": "jsonl"},
            {"name": "audit.md", "path": "audit.md", "kind": "markdown"},
        ],
        "metadata": {"skill_name": "nanopub-assertion", "skill_version": SKILL_VERSION,
                     "generated_at": created, "backend": ext["backend"],
                     "attempts": ext.get("attempts", []),
                     "rules": "resources/rules.md"},
    }
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                         encoding="utf-8")
    return result


def failed_result(case: dict, paper_path: Path, ext: dict, out_dir: Path) -> dict:
    result = {
        "case_id": case.get("case_id", paper_path.stem),
        "task_id": case.get("task_id", TASK_ID),
        "status": "refused",
        "results": {"paper": {"file": paper_path.name, "sha256": ext["sha256"]},
                    "nanopublications": [], "counts": {"assertions": 0}},
        "sources": [],
        "uncertainty": [{"claim": "no text layer",
                         "reason": "no PDF backend produced text (attempts: "
                                   + "; ".join(ext.get("attempts", [])) + ")",
                         "action_required": "supply a text-based PDF or run OCR, then rerun"}],
        "changes": [], "artifacts": [],
        "metadata": {"skill_name": "nanopub-assertion", "skill_version": SKILL_VERSION},
    }
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                         encoding="utf-8")
    return result


def write_csv(path: Path, nps: list[dict]) -> None:
    cols = ["nanopub_id", "assertion_text", "subject", "predicate", "object", "negated",
            "modality", "conditions", "value", "unit", "evidence_snippet", "page",
            "char_start", "char_end", "section", "doi", "arxiv", "confidence"]
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for n in nps:
            a, e, p = n["assertion"], n["evidence"], n["provenance"]
            q = a["quantities"][0] if a["quantities"] else {"value": "", "unit": ""}
            w.writerow({"nanopub_id": n["nanopub_id"], "assertion_text": a["text"],
                        "subject": a["subject"], "predicate": a["predicate"],
                        "object": a["object"], "negated": a["negated"],
                        "modality": a["modality"], "conditions": " | ".join(a["conditions"]),
                        "value": q["value"], "unit": q["unit"],
                        "evidence_snippet": e["snippet"], "page": e["page"],
                        "char_start": e["char_span"][0], "char_end": e["char_span"][1],
                        "section": p["section"], "doi": p["doi"], "arxiv": p["arxiv"],
                        "confidence": n["confidence"]["score"]})


def write_audit(path: Path, meta: dict, nps: list[dict], conflicts: list[dict],
                unsupported: list[dict]) -> None:
    rows = []
    for i, n in enumerate(nps, 1):
        a = n["assertion"]
        rows.append(f"| {i} | {a['text'][:100]} | `{a['predicate']}` | p.{n['evidence']['page']} "
                    f"| `{n['evidence']['snippet'][:70]}` | {n['confidence']['score']} | "
                    f"{', '.join(c['code'] for c in n['checks']) or '-'} |")
    body = f"""# Assertion audit — {meta['title'] or meta['file']}

{meta['year']} · DOI `{meta['doi'] or '-'}` · arXiv `{meta['arxiv'] or '-'}` · sha256 `{meta['sha256'][:16]}`

{len(nps)} assertions, {len(conflicts)} conflict group(s), {len(unsupported)} unsupported sentence(s).

| # | assertion | relation | page | evidence | conf | checks |
| - | - | - | - | - | - | - |
""" + "\n".join(rows) + "\n"
    if conflicts:
        body += "\n## Conflicts\n" + "\n".join(
            f"- {c['subject']} / {c['predicate']}: values {c['values']}" for c in conflicts) + "\n"
    if unsupported:
        body += "\n## Unsupported\n" + "\n".join(
            f"- {u['claim'][:120]} — {u['reason']}" for u in unsupported) + "\n"
    path.write_text(body, encoding="utf-8")


# ---------------------------------------------------------------- CLI
def find_inputs(case: dict, roots: list[Path]) -> tuple[Path | None, str]:
    cand = case.get("paper") or case.get("pdf") or case.get("paper_path") or ""
    if cand:
        p = Path(cand)
        if not p.is_absolute():
            for r in roots:
                if (r / p).exists():
                    return r / p, ""
    for r in roots:
        if not r.exists():
            continue
        for pat in ("*.pdf", "*.PDF"):
            hits = sorted(r.rglob(pat))
            if hits:
                return hits[0], ""
        for pat in ("*.txt", "*.md"):
            hits = [h for h in sorted(r.rglob(pat)) if h.name != "task.md"]
            if hits:
                return hits[0], ""
    return None, "no paper (.pdf/.txt/.md) found in " + ", ".join(str(r) for r in roots)


def load_task_hint(roots: list[Path]) -> str:
    for r in roots:
        f = r / "task.md"
        if f.exists():
            return read_text(f)[:4000]
    return ""


def main() -> int:
    ap = argparse.ArgumentParser(description="nanopub-assertion")
    ap.add_argument("cmd", choices=["run", "text", "selftest"])
    ap.add_argument("--case", default="")
    ap.add_argument("--paper", default="")
    ap.add_argument("--out", default="output")
    args = ap.parse_args()
    if args.cmd == "selftest":
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
        import selftest  # noqa: E402
        return selftest.main()

    roots = [Path("/input"), Path("/app/input"), Path.cwd()]
    case = {}
    if args.case and Path(args.case).exists():
        case = json.loads(read_text(Path(args.case)))
    out = Path(args.out)
    if not out.is_absolute():
        out = Path("/app/output") if Path("/app").exists() else Path.cwd() / out
    paper = Path(args.paper) if args.paper else None
    hint = ""
    if paper is None:
        paper, hint = find_inputs(case, roots)
    if paper is None:
        res = {"case_id": case.get("case_id", "unknown"), "status": "failed",
               "reason": hint, "results": {"nanopublications": []}}
        out.mkdir(parents=True, exist_ok=True)
        (out / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=2),
                                         encoding="utf-8")
        print(json.dumps(res, ensure_ascii=False))
        return 2
    task = load_task_hint(roots if not args.paper else [paper.parent])
    case.setdefault("task", task[:500])
    res = build_result(case, paper, out)
    print(json.dumps({"status": res["status"], "assertions": res["results"]["counts"]["assertions"],
                      "out": str(out)}, ensure_ascii=False))
    return 0 if res["status"] in {"success", "partial"} else 1


if __name__ == "__main__":
    sys.exit(main())













