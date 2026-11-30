#!/usr/bin/env python3
"""refcite - deterministic citation manager for a manuscript + reference library.

Stdlib only, no network. It parses BibTeX / RIS / CNKI-style records, merges
duplicates under explicit rules (and refuses unsafe merges), places citations on
the claim that needs support, renumbers in order of first appearance, renders
GB/T 7714-2015 or APA 7, and audits claim-by-claim whether the cited record can
actually support the sentence.

Subcommands
    parse     library + manuscript -> structured json
    dedup     duplicate groups, kept record, merge basis, field provenance
    verify    structural/metadata checks (DOI shape, required fields, placeholders)
    place     find claims without support, insert citations after the claim
    renumber  order of first appearance, compress ranges, dangling/uncited report
    render    GB/T 7714-2015 or APA 7 reference list
    audit     claim -> reference match with scores and verdicts
    run       full pipeline + result.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path

SKILL_VERSION = "1.0.0"
STOP = set("""a an the of and or in on for with by to from at as is are was were be been
this that these those we our they their it its than then which who whom whose not no
can could may might will would should do does did has have had into over under about
more most less least such using used use based via between among within without""".split())

CUE_EN = [
    r"\d+(?:\.\d+)?\s?%", r"\bp\s?[<=]\s?0?\.\d+", r"\bn\s?=\s?\d+",
    r"\b(significant|significantly|outperform\w*|improv\w+|reduc\w+|increase\w+|decreas\w+)\b",
    r"\b(first|novel|state-of-the-art|SOTA)\b", r"\b(we|our) (show|find|demonstrate|report)\b",
    r"\b(previous|earlier|prior) (studies|work|reports)\b",
]
CUE_ZH = [
    r"\d+(?:\.\d+)?\s?%", r"p\s?[<≤]\s?0?\.\d+", r"显著", r"表明", r"显示", r"证明", r"发现",
    r"优于", r"降低", r"提升", r"首次", r"已有研究", r"前人研究", r"据报道",
]
CUE_RE = re.compile("|".join(CUE_EN + CUE_ZH), re.I)

CITE_KEY_RE = re.compile(r"\[@([^\]]+)\]")
CITE_TEX_RE = re.compile(r"\\cite[a-z]*\*?(?:\[[^\]]*\])?\{([^}]+)\}")
CITE_NUM_RE = re.compile(r"(?<![A-Za-z0-9])\[(\d+(?:\s*[-,–]\s*\d+)*)\](?!\()")

# cross-lingual concept bridge (small, explicit, auditable)
BRIDGE_DEFAULT = {
    "单细胞": ["single-cell", "single cell", "scrna"],
    "转录组": ["transcriptom", "rna-seq"],
    "注意力": ["attention"],
    "稀疏": ["sparse"],
    "路由": ["routing", "router"],
    "长序列": ["long sequence", "long-context", "long context"],
    "基准": ["benchmark", "benchmarking"],
    "图谱": ["graph", "knowledge graph"],
    "引用": ["citation", "reference"],
    "去重": ["deduplicat", "duplicate"],
    "编号": ["numbering", "renumber"],
    "元数据": ["metadata"],
    "预印本": ["preprint", "arxiv"],
    "期刊": ["journal"],
    "会议": ["conference", "proceedings"],
    "准确率": ["accuracy", "f1"],
    "泛化": ["generalization", "generalisation", "transfer"],
    "可重复": ["reproduc", "replication"],
}

TYPE_LABEL = {"article": "J", "inproceedings": "C", "conference": "C", "book": "M",
              "phdthesis": "D", "mastersthesis": "D", "techreport": "R",
              "misc": "EB/OL", "online": "EB/OL", "dataset": "DS", "patent": "P"}


# --------------------------------------------------------------------- utils
def read_text(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="replace")


def norm_space(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def strip_punct(s: str) -> str:
    return re.sub(r"[^\w\u4e00-\u9fff]+", " ", s or "").strip()


def norm_title(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = strip_punct(s)
    return re.sub(r"\s+", " ", s).strip()


def tokens(text: str) -> set[str]:
    text = unicodedata.normalize("NFKC", text or "").lower()
    out = {w for w in re.findall(r"[a-z][a-z0-9\-]{2,}", text) if w not in STOP}
    cjk = re.findall(r"[\u4e00-\u9fff]+", text)
    for run in cjk:
        for i in range(len(run) - 1):
            out.add(run[i:i + 2])
    return out


def bridge_expand(text: str, bridge: dict[str, list[str]]) -> set[str]:
    """Add English concept tokens for Chinese terms (and vice versa)."""
    extra: set[str] = set()
    low = (text or "").lower()
    for zh, ens in bridge.items():
        if zh in text:
            for e in ens:
                extra.update(w for w in re.findall(r"[a-z][a-z0-9\-]{2,}", e.lower()))
        for e in ens:
            if e.lower() in low:
                extra.update(re.findall(r"[\u4e00-\u9fff]{2}", zh))
    return extra


def overlap(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    return inter / ((len(a) * len(b)) ** 0.5)


def sentences(text: str) -> list[tuple[int, int, str]]:
    """Split into sentences, keep (start, end, sentence) offsets.
    A fragment that is only citation markers is glued back onto the sentence
    before it, so "…方向。[@a]" stays one sentence."""
    raw = []
    for m in re.finditer(r"[^。！？!?\.]+[。！？!?\.]+|[^。！？!?\.]+$", text):
        s = m.group(0)
        if s.strip():
            raw.append([m.start(), m.end(), s])
    merged: list[list] = []
    only_marker = re.compile(r"^\s*\[[@\d][^\]]*\]\s*$")
    for start, end, s in raw:
        if merged and only_marker.match(s):
            merged[-1][1] = end
            merged[-1][2] = text[merged[-1][0]:end]
        else:
            merged.append([start, end, s])
    return [(a, b, c) for a, b, c in merged]


def clean_value(v: str) -> str:
    """One brace layer is structural in BibTeX; strip it, collapse whitespace."""
    v = norm_space(v)
    if v.startswith("{"):
        v = v[1:]
    if v.endswith("}"):
        v = v[:-1]
    # BibTeX uses braces for capitalisation protection, not for output
    v = v.replace("{", "").replace("}", "")
    return norm_space(v)


# --------------------------------------------------------------------- BibTeX
def parse_bib(text: str, path: str) -> list[dict]:
    text = re.sub(r"(?m)^\s*%.*$", "", text)
    entries, i, n = [], 0, len(text)
    while True:
        m = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", re.I).search(text, i)
        if not m:
            break
        etype = m.group(1).lower()
        key = m.group(2).strip()
        pos = m.end()
        depth, fields, buf_name, buf_val, mode = 1, {}, None, [], "name"
        j = pos
        while j < n and depth:
            ch = text[j]
            if mode == "name":
                if ch == "}":
                    depth -= 1
                    break
                if ch == "=":
                    mode = "value"
                    j += 1
                    continue
                if ch == ",":
                    buf_name = None
                    j += 1
                    continue
                if buf_name is None:
                    buf_name = ""
                buf_name += ch
            elif mode == "value":
                if ch == "{":
                    depth += 1
                    buf_val.append(ch)
                elif ch == "}":
                    depth -= 1
                    if depth == 1:
                        fields[(buf_name or "").strip().lower()] = clean_value("".join(buf_val))
                        buf_val, buf_name, mode = [], None, "name"
                    else:
                        buf_val.append(ch)
                elif ch == "," and depth == 1:
                    fields[(buf_name or "").strip().lower()] = clean_value("".join(buf_val))
                    buf_val, buf_name, mode = [], None, "name"
                else:
                    buf_val.append(ch)
            j += 1
        # trailing comma before closing brace
        if buf_name and buf_val:
            fields[buf_name.strip().lower()] = clean_value("".join(buf_val))
        entries.append({"key": key, "type": etype, "fields": fields,
                        "source": path, "raw": text[m.start():j + 1][:600]})
        i = j + 1
    return entries


# --------------------------------------------------------------------- RIS
RIS_MAP = {"TY": "type", "TI": "title", "T1": "title", "AU": "author", "A1": "author",
           "JO": "journal", "JF": "journal", "T2": "booktitle", "PY": "year", "Y1": "year",
           "DO": "doi", "VL": "volume", "IS": "number", "SP": "start_page",
           "EP": "end_page", "PB": "publisher", "SN": "issn", "UR": "url", "AB": "abstract",
           "KW": "keywords", "ID": "key", "ER": ""}


def parse_ris(text: str, path: str) -> list[dict]:
    entries, cur, authors, keyed = [], {}, [], 0
    for line in text.splitlines():
        m = re.match(r"^([A-Z][A-Z0-9])\s{1,2}-\s?(.*)$", line.strip())
        if not m:
            continue
        tag, val = m.group(1), m.group(2).strip()
        if tag == "TY":
            cur, authors = {"type": val.lower()}, []
        elif tag == "ER":
            if cur:
                cur["authors"] = authors
                keyed += 1
                cur["key"] = cur.get("key") or f"ris{keyed}"
                cur["fields"] = {k: v for k, v in cur.items()
                                 if k not in {"key", "type", "authors"}}
                cur["source"] = path
                entries.append(cur)
            cur = {}
        elif tag == "AU" or tag == "A1":
            authors.append(val)
        elif tag in RIS_MAP and RIS_MAP[tag]:
            cur[RIS_MAP[tag]] = val
    if cur and cur.get("type"):
        cur["fields"] = {k: v for k, v in cur.items() if k not in {"key", "type", "authors"}}
        cur["authors"] = authors
        cur["key"] = cur.get("key") or f"ris{keyed + 1}"
        cur["source"] = path
        entries.append(cur)
    return entries


# --------------------------------------------------------------------- CNKI / GB/T plain
CNKI_RE = re.compile(
    r"^\s*\[(?P<idx>\d+)\]\s*(?P<authors>[^.．]+)[.．]\s*(?P<title>[^.．]+)"
    r"\[(?P<label>[A-Z/]+)\][.．]?\s*(?P<journal>[^,，]*)[,，]\s*(?P<year>\d{4})"
    r"(?:[,，]\s*(?P<volume>\d+))?(?:\((?P<number>[^)]+)\))?"
    r"(?::\s*(?P<pages>[\d\-–]+))?[.．]?")
CNKI_TYPE = {"J": "article", "C": "inproceedings", "M": "book", "D": "phdthesis",
             "R": "techreport", "EB/OL": "misc"}


def parse_cnki(text: str, path: str) -> list[dict]:
    out = []
    for m in CNKI_RE.finditer(text):
        g = m.groupdict()
        typ = CNKI_TYPE.get(g["label"], "misc")
        fields = {"title": g["title"].strip(), "year": g["year"],
                  "journal": (g["journal"] or "").strip()}
        if g.get("volume"):
            fields["volume"] = g["volume"]
        if g.get("number"):
            fields["number"] = g["number"]
        if g.get("pages"):
            fields["pages"] = g["pages"]
        authors = [a.strip() for a in re.split(r"[,，、;；]", g["authors"]) if a.strip()]
        out.append({"key": f"cnki{g['idx']}", "type": typ, "fields": fields,
                    "authors": authors, "source": path, "raw": m.group(0)[:300]})
    return out


def load_library(path: Path) -> tuple[list[dict], str]:
    text = read_text(path)
    ext = path.suffix.lower()
    if ext == ".bib" or re.search(r"@\w+\s*\{", text):
        return parse_bib(text, path.name), "bibtex"
    if re.search(r"^TY\s{1,2}-", text, re.M):
        return parse_ris(text, path.name), "ris"
    return parse_cnki(text, path.name), "cnki"


def entry_authors(e: dict) -> list[str]:
    if e.get("authors"):
        return e["authors"]
    raw = e["fields"].get("author", "")
    return [a.strip() for a in re.split(r"\s+and\s+|;", raw) if a.strip()]


def first_author_surname(e: dict) -> str:
    a = entry_authors(e)
    if not a:
        return ""
    name = a[0]
    if re.search(r"[\u4e00-\u9fff]", name):
        return name[:2]
    if "," in name:
        return name.split(",")[0].strip().lower()
    return name.split()[-1].strip().lower()


def entry_year(e: dict) -> str:
    y = str(e["fields"].get("year", "") or "")
    m = re.search(r"(19|20)\d{2}", y)
    return m.group(0) if m else ""


def entry_doi(e: dict) -> str:
    d = (e["fields"].get("doi") or "").strip()
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d, flags=re.I)
    return d.lower()


def entry_title(e: dict) -> str:
    return e["fields"].get("title", "") or ""


# --------------------------------------------------------------------- dedup
def similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, norm_title(a), norm_title(b)).ratio()


def _is_preprint(e: dict, title: str) -> bool:
    blob = " ".join([e.get("type", ""), title,
                     e["fields"].get("journal", ""), e["fields"].get("eprint", ""),
                     e["fields"].get("howpublished", ""),
                     e["fields"].get("archiveprefix", "")]).lower()
    return ("arxiv" in blob or "preprint" in blob
            or "biorxiv" in blob or "medrxiv" in blob)


def dedup(entries: list[dict], bridge: dict) -> tuple[list[dict], list[dict], list[dict]]:
    """Return (kept entries, merge groups, refused merges)."""
    n = len(entries)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    reasons: list[dict] = []
    refused: list[dict] = []
    for i in range(n):
        for j in range(i + 1, n):
            a, b = entries[i], entries[j]
            ta, tb = entry_title(a), entry_title(b)
            doi_a, doi_b = entry_doi(a), entry_doi(b)
            sa, sb = first_author_surname(a), first_author_surname(b)
            ya, yb = entry_year(a), entry_year(b)
            basis = None
            if doi_a and doi_a == doi_b:
                basis = "R-DOI"
            elif ta and tb and _is_preprint(a, ta) != _is_preprint(b, tb) and (
                    sa == sb or not sa or not sb) and similarity(ta, tb) >= 0.80:
                # same work first circulated as a preprint, later formally published
                basis = "R-PREPRINT"
            elif ta and tb and norm_title(ta) == norm_title(tb):
                if sa == sb or not sa or not sb:
                    basis = "R-TITLE-NORM"
                else:
                    refused.append({"a": a["key"], "b": b["key"], "basis": "R-TITLE-SAME-AUTHOR-DIFF",
                                    "reason": f"same normalized title but first authors differ "
                                              f"({sa} vs {sb}); treated as different works"})
            elif ta and tb and similarity(ta, tb) >= 0.92 and sa and sa == sb and abs(
                    int(ya or 0) - int(yb or 0)) <= 1:
                basis = "R-TITLE-FUZZY"
            elif ta and tb and (("arxiv" in (a["fields"].get("journal", "") + a["type"]).lower()
                                 or "arxiv" in (a["fields"].get("eprint", "")).lower()
                                 or "preprint" in ta.lower()) !=
                                ("arxiv" in (b["fields"].get("journal", "") + b["type"]).lower()
                                 or "arxiv" in (b["fields"].get("eprint", "")).lower()
                                 or "preprint" in tb.lower())):
                sim = similarity(ta, tb)
                if sim >= 0.80 and (sa == sb or not sa or not sb):
                    basis = "R-PREPRINT"
            if not basis and ta and tb and sa and sa == sb and ya and yb and ya != yb:
                # bilingual pair: one title CJK, the other latin, shared DOI-less but same author
                cjk_a = bool(re.search(r"[\u4e00-\u9fff]", ta))
                cjk_b = bool(re.search(r"[\u4e00-\u9fff]", tb))
                if cjk_a != cjk_b:
                    va = tokens(ta) | bridge_expand(ta, bridge)
                    vb = tokens(tb) | bridge_expand(tb, bridge)
                    if overlap(va, vb) >= 0.18:
                        basis = "R-BILINGUAL"
            if basis:
                if find(i) != find(j):
                    reasons.append({"a": a["key"], "b": b["key"], "basis": basis})
                union(i, j)

    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)

    kept_entries, merge_groups = [], []
    for root, idxs in groups.items():
        members = [entries[i] for i in idxs]
        if len(members) == 1:
            kept_entries.append(members[0])
            continue
        # prefer the record with DOI, then the longest field set
        members_sorted = sorted(members, key=lambda e: (bool(entry_doi(e)),
                                                        len(e["fields"])), reverse=True)
        keep = members_sorted[0]
        merged = dict(keep)
        merged["fields"] = dict(keep["fields"])
        provenance = {}
        for other in members_sorted[1:]:
            for k, v in other["fields"].items():
                if not merged["fields"].get(k) and v:
                    merged["fields"][k] = v
                    provenance[k] = other["key"]
        merged["merged_from"] = [m["key"] for m in members_sorted[1:]]
        merged["field_provenance"] = provenance
        kept_entries.append(merged)
        bas = [r for r in reasons if r["a"] in {m["key"] for m in members}
               or r["b"] in {m["key"] for m in members}]
        merge_groups.append({"kept_key": keep["key"],
                             "merged_keys": [m["key"] for m in members_sorted[1:]],
                             "basis": sorted({r["basis"] for r in bas}) or ["R-DOI"],
                             "records": [{"key": m["key"], "title": entry_title(m)[:120],
                                          "doi": entry_doi(m), "source": m["source"]}
                                         for m in members_sorted],
                             "field_provenance": provenance})
    return kept_entries, merge_groups, refused


# --------------------------------------------------------------------- verify
DOI_RE = re.compile(r"^10\.\d{4,9}/[^\s]+$")


def verify(entries: list[dict]) -> list[dict]:
    issues = []
    seen_doi: dict[str, str] = {}
    for e in entries:
        key, f = e["key"], e["fields"]
        t = entry_title(e)
        doi = entry_doi(e)
        if not t or re.search(r"\b(tbd|todo|待定|placeholder|unknown title)\b", t, re.I):
            issues.append({"key": key, "code": "TITLE_MISSING_OR_PLACEHOLDER",
                           "severity": "error", "fix": "supply the real title from the source"})
        if doi:
            if not DOI_RE.match(doi):
                issues.append({"key": key, "code": "DOI_SHAPE", "severity": "error",
                               "detail": doi, "fix": "DOI must look like 10.<registrant>/<suffix>"})
            if doi in seen_doi:
                issues.append({"key": key, "code": "DOI_DUPLICATE", "severity": "warning",
                               "detail": f"also on {seen_doi[doi]}",
                               "fix": "two records share one DOI; merge or correct one"})
            else:
                seen_doi[doi] = key
            if re.match(r"^10\.(9999|0000|1234)/", doi):
                issues.append({"key": key, "code": "DOI_SUSPECT_REGISTRANT", "severity": "error",
                               "detail": doi, "fix": "registrant prefix looks like a placeholder; "
                                                     "check the DOI against the publisher"})
        y = entry_year(e)
        if not y:
            issues.append({"key": key, "code": "YEAR_MISSING", "severity": "warning",
                           "fix": "add the publication year"})
        elif int(y) > datetime.now().year + 1:
            issues.append({"key": key, "code": "YEAR_IMPLAUSIBLE", "severity": "error",
                           "detail": y, "fix": "year is in the future; check the record"})
        typ = e["type"]
        if typ == "article":
            for field in ("journal", "year", "volume", "pages"):
                if not f.get(field):
                    issues.append({"key": key, "code": f"FIELD_{field.upper()}_MISSING",
                                   "severity": "warning", "fix": f"add {field}"})
        if typ in {"inproceedings", "conference"} and not f.get("booktitle"):
            issues.append({"key": key, "code": "FIELD_BOOKTITLE_MISSING",
                           "severity": "warning", "fix": "add the proceedings title"})
        pages = f.get("pages") or ""
        if pages and re.match(r"^\d+\s*[-–]\s*(\d+)$", pages):
            a, b = [int(x) for x in re.split(r"[-–]", pages)]
            if b < a:
                issues.append({"key": key, "code": "PAGES_REVERSED", "severity": "warning",
                               "detail": pages, "fix": "swap the page range"})
        if not entry_authors(e):
            issues.append({"key": key, "code": "AUTHOR_MISSING", "severity": "warning",
                           "fix": "add authors"})
    return issues


# --------------------------------------------------------------------- manuscript
def load_manuscript(path: Path) -> tuple[str, str]:
    text = read_text(path)
    if path.suffix.lower() == ".tex":
        idx = text.find("\\begin{document}")
        if idx >= 0:
            head, body = text[:idx], text[idx:]
            return text, "tex"
    return text, "md"


def cite_keys_in(sentence: str) -> list[str]:
    keys = []
    for m in CITE_KEY_RE.finditer(sentence):
        keys += [k.strip().lstrip("@") for k in re.split(r"[;,]", m.group(1)) if k.strip()]
    for m in CITE_TEX_RE.finditer(sentence):
        keys += [k.strip() for k in m.group(1).split(",") if k.strip()]
    return keys


def claims(manuscript: str) -> list[dict]:
    out = []
    for i, (start, end, sent) in enumerate(sentences(manuscript)):
        if len(sent.strip()) < 12:
            continue
        out.append({"index": i, "start": start, "end": end, "text": sent.strip(),
                    "cited_keys": cite_keys_in(sent),
                    "cue": bool(CUE_RE.search(sent))})
    return out


def score_entry(sentence: str, e: dict, bridge: dict) -> float:
    st = tokens(sentence) | bridge_expand(sentence, bridge)
    et = tokens(entry_title(e)) | tokens(e["fields"].get("abstract", "")) \
        | tokens(e["fields"].get("keywords", "")) | bridge_expand(entry_title(e), bridge)
    base = overlap(st, et)
    # author mention boost
    for surname in [a.split()[-1].lower() for a in entry_authors(e)[:3] if a]:
        if surname and surname in sentence.lower():
            base += 0.1
    return round(base, 4)


def clause_end(sent: str, start: int) -> int:
    """End of the clause that contains position `start`: the next comma or
    sentence-final punctuation, so the marker lands after the claim, not after
    a single word and not at the end of the paragraph."""
    stops = "，,；;。！？.!?"
    for i in range(start, len(sent)):
        if sent[i] in stops:
            return i
    return len(sent.rstrip())


def fix_misplaced(manuscript: str) -> tuple[str, list[dict]]:
    """Move a citation sitting at a paragraph's last sentence onto the sentence
    that actually makes the claim, when that sentence has a cue and no marker."""
    moved = []
    paragraphs = manuscript.split("\n\n")
    for pi, para in enumerate(paragraphs):
        sents = [s[2] for s in sentences(para)]
        if len(sents) < 2:
            continue
        last = sents[-1]
        last_keys = cite_keys_in(last)
        if not last_keys or CUE_RE.search(last):
            continue
        target = None
        for s in reversed(sents[:-1]):
            if CUE_RE.search(s) and not cite_keys_in(s):
                target = s
                break
        if not target:
            continue
        marker = "[" + "; ".join("@" + k for k in last_keys) + "]"
        new_last = last.replace(marker, "", 1).rstrip()
        new_last = re.sub(r"([。！？])\1+", r"\1", new_last)
        if not new_last.endswith(("。", "！", "？", ".", "!", "?")):
            new_last += "。"
        m = CUE_RE.search(target)
        cut = clause_end(target, m.end() if m else len(target))
        new_target = target[:cut].rstrip() + marker + target[cut:]
        new_para = para.replace(last, new_last, 1).replace(target, new_target, 1)
        paragraphs[pi] = new_para
        moved.append({"from": last[:120], "to": target[:120], "keys": last_keys,
                      "reason": "citation sat on a closing sentence without a claim; "
                                "moved to the sentence that carries the cue"})
    return "\n\n".join(paragraphs), moved


def place(manuscript: str, entries: list[dict], bridge: dict,
          min_score: float = 0.16) -> tuple[str, list[dict], list[dict]]:
    """Insert [@key] right after the claim cue; never at paragraph end blindly."""
    lines = manuscript.split("\n")
    placements, unsupported = [], []
    for ci, c in enumerate(claims(manuscript)):
        if c["cited_keys"]:
            continue
        if not c["cue"]:
            continue
        ranked = sorted(((score_entry(c["text"], e, bridge), e) for e in entries),
                        key=lambda x: x[0], reverse=True)
        seen_titles = set()
        uniq = []
        for s, e in ranked:
            tn = norm_title(entry_title(e))
            if tn in seen_titles:
                continue
            seen_titles.add(tn)
            uniq.append((s, e))
        ranked = uniq
        best = [r for r in ranked[:2] if r[0] >= min_score]
        # one claim -> one source unless a second record is essentially tied
        if len(best) == 2 and best[1][0] < best[0][0] - 0.02:
            best = best[:1]
        if not best:
            unsupported.append({"claim": c["text"][:160],
                                "reason": "assertion cue but no library record shares its topic",
                                "action_required": "add a source to the library or soften the claim"})
            continue
        sent = c["text"]
        m = CUE_RE.search(sent)
        cut = clause_end(sent, m.end() if m else len(sent))
        marker = "[" + "; ".join("@" + e["key"] for _, e in best) + "]"
        new_sent = sent[:cut].rstrip() + marker + sent[cut:]
        manuscript = manuscript.replace(sent, new_sent, 1)
        placements.append({"claim": sent.strip(), "ref_keys": [e["key"] for _, e in best],
                           "scores": {e["key"]: s for s, e in best},
                           "position": "after-cue-clause"})
    return manuscript, placements, unsupported


# --------------------------------------------------------------------- renumber
def expand_numbers(spec: str) -> list[int]:
    out = []
    for part in re.split(r",", spec):
        part = part.strip()
        if re.match(r"^\d+\s*[-–]\s*\d+$", part):
            a, b = [int(x) for x in re.split(r"[-–]", part)]
            out.extend(range(a, b + 1))
        elif part.isdigit():
            out.append(int(part))
    return out


def compress(nums: list[int]) -> str:
    nums = sorted(set(nums))
    if not nums:
        return ""
    parts, i = [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        parts.append(str(nums[i]) if i == j else f"{nums[i]}-{nums[j]}")
        i = j + 1
    return ",".join(parts)


def renumber(manuscript: str, entries: list[dict], initial_order: list[str]) -> tuple[str, list[dict], dict]:
    known = {e["key"] for e in entries}
    token_re = re.compile(r"\[@([^\]]+)\]|\\cite[a-z]*\*?(?:\[[^\]]*\])?\{([^}]+)\}"
                          r"|(?<![A-Za-z0-9])\[(\d+(?:\s*[-,–]\s*\d+)*)\](?!\()")
    order: list[str] = []
    dangling: list[str] = []
    dangling_numbers: list[int] = []

    def keys_of(raw: str) -> list[str]:
        return [k.strip().lstrip("@") for k in re.split(r"[;,]", raw) if k.strip()]

    # pass 1: reading order (key markers and legacy numeric markers share it)
    for m in token_re.finditer(manuscript):
        if m.group(1) or m.group(2):
            for k in keys_of(m.group(1) or m.group(2)):
                if k not in order:
                    order.append(k)
        else:
            for n in expand_numbers(m.group(3)):
                key = initial_order[n - 1] if 0 < n <= len(initial_order) else None
                if key in known:
                    if key not in order:
                        order.append(key)
                else:
                    dangling_numbers.append(n)

    dangling = [k for k in order if k not in known]
    numbering = {k: i + 1 for i, k in enumerate(k for k in order if k in known)}
    # uncited records keep their library order, appended after the cited ones
    tail = [k for k in initial_order if k in known and k not in numbering]
    for k in tail:
        numbering[k] = len(numbering) + 1

    def repl(m):
        if m.group(1) or m.group(2):
            nums = [numbering[k] for k in keys_of(m.group(1) or m.group(2)) if k in numbering]
            return "[" + compress(nums) + "]"
        out = []
        for n in expand_numbers(m.group(3)):
            key = initial_order[n - 1] if 0 < n <= len(initial_order) else None
            if key in numbering:
                out.append(numbering[key])
            else:
                dangling_numbers.append(n)
                out.append(n)
        return "[" + compress(out) + "]"

    new_ms = token_re.sub(repl, manuscript)
    mapping_table = [{"key": k, "number": v} for k, v in numbering.items()]
    return new_ms, mapping_table, {
        "dangling": dangling, "uncited": tail,
        "dangling_numbers": sorted(set(dangling_numbers)),
        "continuous": sorted(numbering.values()) == list(range(1, len(numbering) + 1)),
        "count": len(numbering)}


# --------------------------------------------------------------------- render
def fmt_author(a: str) -> str:
    a = a.strip().strip("{}")
    if re.search(r"[\u4e00-\u9fff]", a):
        return re.sub(r"\s+", "", a)
    if "," in a:
        last, first = [x.strip() for x in a.split(",", 1)]
    else:
        parts = a.split()
        last, first = parts[-1], " ".join(parts[:-1])
    initials = "".join(p[0].upper() for p in re.split(r"[\s\-]+", first) if p)
    return f"{last} {initials}".strip()


def gbt_authors(e: dict, chinese: bool) -> str:
    au = entry_authors(e)
    if not au:
        return ""
    names = [fmt_author(a) for a in au[:3]]
    s = ", ".join(n for n in names if n)
    if len(au) > 3:
        s += ", 等" if chinese else ", et al"
    return s


def render_gbt(e: dict) -> str:
    f = e["fields"]
    title = entry_title(e).rstrip(".")
    chinese = bool(re.search(r"[\u4e00-\u9fff]", title))
    label = TYPE_LABEL.get(e["type"], "EB/OL")
    au = gbt_authors(e, chinese)
    year = entry_year(e)
    if e["type"] == "article":
        venue = f.get("journal", "")
        vol = f.get("volume", "")
        num = f.get("number", "")
        pages = f.get("pages", "")
        tail = f"{year}"
        if vol:
            tail += f", {vol}"
        if num:
            tail += f"({num})"
        if pages:
            tail += f": {pages}"
        out = f"{au}. {title}[{label}]. {venue}, {tail}."
    elif e["type"] in {"inproceedings", "conference"}:
        venue = f.get("booktitle", "") or f.get("journal", "")
        out = f"{au}. {title}[{label}]. "
        if venue:
            out += f"{venue}. "
        out += f"{year}"
        if f.get("pages"):
            out += f": {f['pages']}"
        out += "."
    elif e["type"] in {"book", "phdthesis", "mastersthesis", "techreport"}:
        pub = f.get("publisher") or f.get("school") or f.get("institution", "")
        out = f"{au}. {title}[{label}]. {pub}, {year}."
    else:
        out = f"{au}. {title}[{label}]. {year}."
    doi = entry_doi(e)
    if doi:
        out += f" DOI: {doi}."
    out = out.replace("{", "").replace("}", "")
    out = re.sub(r"\s+", " ", out)
    out = re.sub(r"\.\s*\.", ".", out)
    out = re.sub(r",\s*\.", ".", out)
    return out.strip()


def render_apa(e: dict) -> str:
    f = e["fields"]
    au = entry_authors(e)
    names = []
    for a in au:
        if "," in a:
            last, first = [x.strip() for x in a.split(",", 1)]
            initials = " ".join(x[0] + "." for x in re.split(r"\s+", first) if x)
            names.append(f"{last}, {initials}")
        else:
            names.append(a)
    if len(names) > 7:
        names = names[:6] + ["..."] + names[-1:]
    auth = ", ".join(names)
    year = entry_year(e) or "n.d."
    title = entry_title(e).rstrip(".")
    if e["type"] == "article":
        out = f"{auth} ({year}). {title}. {f.get('journal','')}"
        if f.get("volume"):
            out += f", {f['volume']}"
        if f.get("number"):
            out += f"({f['number']})"
        if f.get("pages"):
            out += f", {f['pages']}"
        out += "."
    elif e["type"] in {"inproceedings", "conference"}:
        out = f"{auth} ({year}). {title}. In {f.get('booktitle','')} (pp. {f.get('pages','')})."
    else:
        out = f"{auth} ({year}). {title}. {f.get('publisher','')}."
    doi = entry_doi(e)
    if doi:
        out += f" https://doi.org/{doi}"
    return re.sub(r"\s+", " ", out).strip()


def render_list(entries_ordered: list[dict], style: str) -> list[dict]:
    out = []
    for i, e in enumerate(entries_ordered, 1):
        text = render_gbt(e) if style.upper().startswith("GB") else render_apa(e)
        out.append({"number": i, "key": e["key"], "text": text,
                    "doi": entry_doi(e), "type": TYPE_LABEL.get(e["type"], "EB/OL")})
    return out


# --------------------------------------------------------------------- audit
def audit_claims(manuscript: str, entries: list[dict], numbering: dict[str, int]) -> list[dict]:
    by_key = {e["key"]: e for e in entries}
    rows = []
    for c in claims(manuscript):
        keys = cite_keys_in(c["text"])
        nums = []
        for m in CITE_NUM_RE.finditer(c["text"]):
            nums += expand_numbers(m.group(1))
        num_to_key = {v: k for k, v in numbering.items()}
        keys += [num_to_key[n] for n in nums if n in num_to_key]
        for n in nums:
            if n not in num_to_key:
                rows.append({"claim": c["text"][:200], "ref_key": f"[{n}]",
                             "match": "dangling", "score": 0.0,
                             "evidence": f"numeric marker {n} is outside the reference list "
                                         f"(1..{len(numbering)})"})
        if not keys:
            rows.append({"claim": c["text"][:200], "ref_key": "", "match": "unsupported",
                         "score": 0.0,
                         "evidence": "no citation marker on this sentence"})
            continue
        for k in dict.fromkeys(keys):
            e = by_key.get(k)
            if not e:
                rows.append({"claim": c["text"][:200], "ref_key": k, "match": "dangling",
                             "score": 0.0, "evidence": "marker points to no library record"})
                continue
            s = score_entry(c["text"], e, BRIDGE_DEFAULT)
            verdict = ("strong" if s >= 0.34 else "weak" if s >= 0.16 else
                       "mismatch" if s < 0.08 else "undetermined")
            ev = (f"token overlap {s:.2f} with title '{entry_title(e)[:80]}'"
                  f"{' + DOI ' + entry_doi(e) if entry_doi(e) else ''}")
            if verdict == "mismatch":
                ev += "; sentence and record share no content term - check the pairing"
            rows.append({"claim": c["text"][:200], "ref_key": k, "match": verdict,
                         "score": s, "evidence": ev})
    return rows


# --------------------------------------------------------------------- pipeline
def find_inputs(case: dict, roots: list[Path]) -> tuple[Path | None, Path | None, Path | None]:
    def resolve(name_keys):
        for k in name_keys:
            v = case.get(k)
            if isinstance(v, str) and v:
                for base in roots:
                    p = Path(v) if Path(v).is_absolute() else base / v
                    if p.exists():
                        return p if p.is_file() else None
        return None

    ms = resolve(["manuscript", "manuscript_path", "draft", "paper", "source"])
    lib = resolve(["library", "bibliography", "bib", "references", "library_path"])
    rules = resolve(["rules", "style_rules", "task_md"])
    if not ms:
        for base in roots:
            for pat in ("*.md", "*.tex"):
                cands = sorted(base.rglob(pat))
                if cands:
                    ms = cands[0]
                    break
            if ms:
                break
    if not lib:
        for base in roots:
            cands = sorted(base.rglob("*.bib")) + sorted(base.rglob("*.ris"))
            if cands:
                lib = cands[0]
                break
    return ms, lib, rules


def pipeline(ms_path: Path, lib_path: Path, out_dir: Path, case: dict,
             style: str) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    bridge = dict(BRIDGE_DEFAULT)
    entries, fmt = load_library(lib_path)
    ms_text, ms_fmt = load_manuscript(ms_path)

    kept, groups, refused = dedup(entries, bridge)
    issues = verify(kept)
    original_order = [e["key"] for e in entries]

    ms_fixed, moved = fix_misplaced(ms_text)
    revised, placements, unsupported = place(ms_fixed, kept, bridge)
    for m in moved:
        placements.append({"claim": m["to"], "ref_keys": m["keys"],
                           "scores": {}, "position": "moved-from-paragraph-end",
                           "reason": m["reason"]})
    revised, numbering_rows, num_stats = renumber(revised, kept, [e["key"] for e in kept])
    numbering = {r["key"]: r["number"] for r in numbering_rows}
    ordered = sorted(kept, key=lambda e: numbering.get(e["key"], 10 ** 6))
    refs = render_list(ordered, style)
    audit = audit_claims(revised, kept, numbering)

    # deliverables
    (out_dir / "manuscript_revised.md").write_text(revised, encoding="utf-8")
    (out_dir / "manuscript_original.md").write_text(ms_text, encoding="utf-8")
    (out_dir / "references.md").write_text(
        "\n".join(f"{r['number']}. {r['text']}" for r in refs) + "\n", encoding="utf-8")
    (out_dir / "references_formatted.json").write_text(
        json.dumps(refs, ensure_ascii=False, indent=2), encoding="utf-8")
    merged_bib = render_bib(ordered)
    (out_dir / "library_merged.bib").write_text(merged_bib, encoding="utf-8")

    # html audit for human review
    rows = "\n".join(
        f"<tr><td>{i+1}</td><td>{escape(a['claim'][:160])}</td><td>{escape(a['ref_key'])}</td>"
        f"<td class='{a['match']}'>{a['match']}</td><td>{a['score']}</td>"
        f"<td>{escape(a['evidence'])}</td></tr>" for i, a in enumerate(audit))
    html = f"""<!doctype html><meta charset="utf-8"><title>citation audit</title>
<style>body{{font:14px/1.6 system-ui,'Segoe UI',sans-serif;margin:2rem;color:#1a1a1a}}
table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #ddd;padding:6px;vertical-align:top}}
.strong{{color:#177245;font-weight:600}}.weak{{color:#8a6d00}}.mismatch{{color:#b00020;font-weight:600}}
.dangling{{color:#b00020}}.unsupported{{color:#555}}</style>
<h1>Claim → reference audit</h1><p>{len(audit)} rows, {len(groups)} merged group(s), {len(issues)} metadata issue(s).</p>
<table><tr><th>#</th><th>Claim</th><th>Ref</th><th>Match</th><th>Score</th><th>Evidence</th></tr>{rows}</table>"""
    (out_dir / "audit.html").write_text(html, encoding="utf-8")

    counts = {
        "claims_total": len([c for c in claims(revised) if c["cue"]
                              or c["cited_keys"] or CITE_NUM_RE.search(c["text"])]),
        "claims_with_citation": sum(1 for c in claims(revised) if c["cited_keys"]
                                    or CITE_NUM_RE.search(c["text"])),
        "placements": len(placements),
        "unsupported": len(unsupported),
        "records_in": len(entries),
        "records_out": len(kept),
        "merged_groups": len(groups),
        "refused_merges": len(refused),
        "metadata_issues": len(issues),
        "metadata_errors": sum(1 for i in issues if i.get("severity") == "error"),
        "numbered": len(numbering),
        "dangling": len(num_stats["dangling"]),
        "dangling_numbers": num_stats["dangling_numbers"],
    }
    status = "success"
    if num_stats["dangling"] or counts["dangling"] or counts["metadata_errors"]:
        status = "partial"
    if not refs:
        status = "failed"

    result = {
        "case_id": case.get("case_id", "unknown"),
        "task_id": case.get("task_id", "product-arena-03-429cc14d"),
        "status": status,
        "results": {
            "citations": [{"claim_span": p["claim"], "ref_keys": p["ref_keys"],
                           "placement": p["position"],
                           "numbers": [numbering[k] for k in p["ref_keys"]],
                           "style": style} for p in placements],
            "reference_list": [{"key": r["key"], "number": r["number"], "metadata": r["text"],
                                "doi": r["doi"], "type": r["type"],
                                "source": next((g["kept_key"] for g in groups
                                                if g["kept_key"] == r["key"]), r["key"]),
                                "status": "verified_shape" if not any(
                                    i["key"] == r["key"] and i["severity"] == "error"
                                    for i in issues) else "needs_check"} for r in refs],
            "dedup": groups,
            "refused_merges": refused,
            "consistency_checks": audit,
            "metadata_issues": issues,
            "renumbering": {"numbered": numbering_rows, "dangling": num_stats["dangling"],
                            "uncited": num_stats["uncited"],
                            "continuous": num_stats["continuous"],
                            "dangling_numbers": num_stats["dangling_numbers"]},
            "format_notes": {"target_style": style, "converted_from": fmt,
                             "kept_fields": ["DOI", "volume", "number", "pages", "year"]},
        },
        "sources": build_sources(ms_path, lib_path, ms_text, entries, groups, issues),
        "uncertainty": unsupported + [
            {"claim": f"marker [{n}]", "reason": "numeric citation marker outside the library (out of range)",
             "action_required": "replace it with a real source or delete the sentence"}
            for n in num_stats["dangling_numbers"]],
        "changes": [
            {"step": "1", "action": "parse library", "note": f"{len(entries)} records from {lib_path.name} ({fmt})"},
            {"step": "2", "action": "dedup", "note": f"{len(groups)} group(s) merged, {len(refused)} refused"},
            {"step": "3", "action": "place citations", "note": f"{len(placements)} inserted at claim clauses"},
            {"step": "4", "action": "renumber", "note": f"{len(numbering)} records, continuous={num_stats['continuous']}"},
            {"step": "5", "action": "render", "note": f"{len(refs)} entries in {style}"},
        ],
        "artifacts": [
            {"path": "output/manuscript_revised.md", "type": "manuscript"},
            {"path": "output/references.md", "type": "references"},
            {"path": "output/library_merged.bib", "type": "bibliography"},
            {"path": "output/references_formatted.json", "type": "data"},
            {"path": "output/audit.html", "type": "report"},
        ],
        "metadata": {
            "skill_name": "reference-citation-manager",
            "skill_version": SKILL_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "manuscript_format": ms_fmt,
            "counts": counts,
        },
    }
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                         encoding="utf-8")
    (out_dir / "audit.json").write_text(json.dumps(
        {"issues": issues, "groups": groups, "refused": refused, "audit": audit,
         "renumbering": numbering_rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def escape(s: str) -> str:
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def render_bib(entries: list[dict]) -> str:
    out = []
    order = {"title": 1, "author": 2, "journal": 3, "booktitle": 4, "year": 5,
             "volume": 6, "number": 7, "pages": 8, "doi": 9}
    for e in entries:
        fields = sorted(e["fields"].items(), key=lambda kv: (order.get(kv[0], 50), kv[0]))
        body = ",\n".join(f"  {k} = {{{v}}}" for k, v in fields if v)
        out.append(f"@{e['type']}{{{e['key']},\n{body}\n}}")
    return "\n\n".join(out) + "\n"


def build_sources(ms_path, lib_path, ms_text, entries, groups, issues) -> list[dict]:
    out = []
    first = next((s for s in sentences(ms_text) if CUE_RE.search(s[2])), None)
    if first:
        out.append({"source_id": "manuscript", "locator": f"offset {first[0]}",
                    "locator_type": "paragraph", "quote": first[2].strip()[:200],
                    "note": "claim sentence carrying an assertion cue; receives the citation"})
    for e in entries[:2]:
        out.append({"source_id": lib_path.name, "locator": f"record {e['key']}",
                    "locator_type": "record",
                    "quote": (entry_title(e) or "")[:160],
                    "note": f"type={e['type']}, year={entry_year(e)}, doi={entry_doi(e) or '-'}"})
    for g in groups[:1]:
        out.append({"source_id": lib_path.name, "locator": f"merge {g['kept_key']}",
                    "locator_type": "record",
                    "quote": ", ".join(g["merged_keys"]),
                    "note": f"merged on {', '.join(g['basis'])}"})
    for it in issues[:1]:
        out.append({"source_id": lib_path.name, "locator": f"record {it['key']}",
                    "locator_type": "record", "quote": it["code"],
                    "note": it.get("detail", "") or it.get("fix", "")})
    return out


# --------------------------------------------------------------------- cli
def main() -> int:
    ap = argparse.ArgumentParser(description="refcite")
    ap.add_argument("cmd", choices=["parse", "dedup", "verify", "place", "renumber",
                                     "render", "audit", "run"])
    ap.add_argument("--case", default="")
    ap.add_argument("--manuscript", default="")
    ap.add_argument("--library", default="")
    ap.add_argument("--out", default="output")
    ap.add_argument("--style", default="")
    ap.add_argument("--min-score", type=float, default=0.16)
    args = ap.parse_args()

    case = {}
    if args.case and Path(args.case).exists():
        case = json.loads(read_text(Path(args.case)))
    style = args.style or case.get("target_style") or "GB/T 7714-2015"
    roots = [Path("/input"), Path("/app/input"), Path.cwd()]
    if args.cmd == "run":
        ms, lib, _ = find_inputs(case, roots)
        if not ms or not lib:
            print(json.dumps({"status": "failed",
                              "reason": "manuscript or library not found",
                              "searched": [str(r) for r in roots]}))
            return 2
        out = Path(args.out)
        if not out.is_absolute():
            out = Path("/app/output") if Path("/app").exists() else Path.cwd() / out
        res = pipeline(ms, lib, out, case, style)
        print(json.dumps({"status": res["status"], "out": str(out),
                          "counts": res["metadata"]["counts"]}, ensure_ascii=False))
        return 0

    ms_path = Path(args.manuscript) if args.manuscript else None
    lib_path = Path(args.library) if args.library else None
    if not lib_path:
        ms, lib_path, _ = find_inputs(case, roots)
    if args.cmd == "parse":
        entries, fmt = load_library(lib_path)
        print(json.dumps({"format": fmt, "entries": entries}, ensure_ascii=False, indent=2)[:20000])
    elif args.cmd == "dedup":
        entries, _ = load_library(lib_path)
        kept, groups, refused = dedup(entries, BRIDGE_DEFAULT)
        print(json.dumps({"kept": len(kept), "groups": groups, "refused": refused},
                         ensure_ascii=False, indent=2))
    elif args.cmd == "verify":
        entries, _ = load_library(lib_path)
        kept, _, _ = dedup(entries, BRIDGE_DEFAULT)
        print(json.dumps(verify(kept), ensure_ascii=False, indent=2))
    elif args.cmd in {"place", "renumber", "audit"}:
        if not ms_path:
            ms_path, _, _ = find_inputs(case, roots)
        entries, _ = load_library(lib_path)
        kept, groups, refused = dedup(entries, BRIDGE_DEFAULT)
        text = read_text(ms_path)
        if args.cmd == "place":
            new, pl, un = place(text, kept, BRIDGE_DEFAULT, args.min_score)
            print(json.dumps({"placements": pl, "unsupported": un}, ensure_ascii=False, indent=2))
        elif args.cmd == "renumber":
            new, rows, stats = renumber(text, kept, [e["key"] for e in kept])
            print(json.dumps({"mapping": rows, **stats}, ensure_ascii=False, indent=2))
        else:
            _, rows, _ = renumber(text, kept, [e["key"] for e in kept])
            numbering = {r["key"]: r["number"] for r in rows}
            print(json.dumps(audit_claims(text, kept, numbering), ensure_ascii=False, indent=2))
    elif args.cmd == "render":
        entries, _ = load_library(lib_path)
        kept, _, _ = dedup(entries, BRIDGE_DEFAULT)
        print("\n".join(f"{r['number']}. {r['text']}"
                        for r in render_list(kept, style)))
    return 0


if __name__ == "__main__":
    sys.exit(main())








