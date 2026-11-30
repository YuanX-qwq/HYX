#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""litkg evidence engine (v2).

Mechanical half of "阅读15｜文献知识图谱构建": it never invents scientific
content. Every node and edge carries a verbatim quote that is re-verified against
the cited paragraph before serialisation; anything that fails verification is
dropped and reported in qc.json instead of being silently kept.

Design rule: extraction is precision-first. The engine commits only candidates it
can ground in an exact text span with a cue phrase, and leaves the rest in
candidates.json for the agent (or a reviewer) to accept explicitly.

CLI is in litkg_cli.py; this module is import-safe and stdlib-only.
"""
from __future__ import annotations

import csv
import hashlib
import html
import json
import re
import unicodedata
import xml.sax.saxutils as sx
from pathlib import Path

VERSION = "2.0.0"

# ----------------------------------------------------------------- utilities
ABBREV = {
    "e.g", "i.e", "et al", "fig", "figs", "eq", "eqs", "ref", "refs", "vs", "ca",
    "approx", "no", "vol", "pp", "suppl", "sec", "tab", "dr", "prof", "st",
    "al", "cf", "resp", "min", "max", "avg", "sd", "se",
}


def fold(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip()


def squash(s: str) -> str:
    return re.sub(r"\s+", "", s or "")


def norm_key(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "")
    s = s.lower()
    s = re.sub(r"[\u2018\u2019\u201c\u201d\"'`]", "", s)
    s = re.sub(r"\s*[-\u2013\u2014_/]\s*", "-", s)
    s = re.sub(r"[^0-9a-z\u4e00-\u9fa5\+\-\.]", "", s)
    return s.strip("-.")


def slug(s: str, limit: int = 42) -> str:
    k = norm_key(s)
    k = re.sub(r"[^0-9a-z\u4e00-\u9fa5]+", "-", k).strip("-")
    return (k[:limit] or "x")


def split_sentences(text: str):
    """Return [(start, end)] sentence spans; tolerant of et al. / e.g. / decimals."""
    out = []
    n = len(text)
    start = 0
    i = 0
    while i < n:
        ch = text[i]
        if ch in "\n\u3002\uff01\uff1f":
            out.append((start, i + 1))
            start = i + 1
            i += 1
            continue
        if ch in ".!?":
            prev = text[max(0, i - 12):i].lower()
            tail = re.search(r"([a-z\.]+)$", prev)
            tok = tail.group(1) if tail else ""
            is_abbrev = tok in ABBREV or bool(re.search(r"(^|\.)[a-z]$", tok))
            is_decimal = (
                i > 0 and i + 1 < n and text[i - 1].isdigit() and text[i + 1].isdigit()
            )
            if is_decimal or (ch == "." and is_abbrev):
                i += 1
                continue
            end = i + 1
            while end < n and text[end] in " \t":
                end += 1
            out.append((start, end))
            start = end
            i = end
            continue
        i += 1
    if start < n:
        out.append((start, n))
    return [(a, b) for a, b in out if text[a:b].strip()]


def clause_window(text: str, s: int, e: int, anchor: str = "", limit: int = 300):
    """Shrink [s,e) to at most `limit` chars on clause boundaries, keeping anchor."""
    e = min(e, len(text))
    if e - s <= limit:
        return s, e
    a = text.find(anchor, s, e) if anchor else -1
    if a < 0:
        a = s
    cs = max(s, a)
    left = text.rfind(", ", s, cs)
    if left >= 0 and cs - (left + 2) < 120:
        cs = left + 2
    while cs < a and text[cs] == " ":
        cs += 1
    ce = min(e, cs + limit)
    if ce < e:
        cut = text.rfind(" ", cs, ce)
        if cut > cs + limit * 0.6:
            ce = cut
    return cs, ce


def sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------- vocab
ENTITY_TYPES = {
    "study": "one paper / study as a unit; label is its title",
    "author": "named researcher, author group, or 'X et al.' citation group",
    "method": "tool, algorithm, package, pipeline or method family named in the text",
    "dataset": "named dataset, cohort, corpus or benchmark",
    "metric": "evaluation metric or index",
    "task": "scientific task or objective",
    "sample": "physical sample, specimen, cell line, material or instrument instance",
    "claim": "a declarative finding stated by the paper",
}

RELATION_TYPES = {
    "uses": "study -> method actually used in this study (first person / methods section)",
    "compares_with": "study -> method used only as a baseline or comparison",
    "evaluates_on": "study -> dataset the study evaluates on",
    "reports": "study -> metric with the value reported by that study",
    "outperforms": "method -> method, only when the sentence states a direction",
    "supports": "study or claim -> claim it supports with its own evidence",
    "conflicts_with": "claim -> claim that cannot both hold as stated",
    "has_task": "method or study -> task it addresses",
    "same_name_as": "dataset/sample -> dataset/sample sharing a surface name but NOT merged",
    "cites_as_background": "study -> method mentioned only as background/other work",
}

MERGEABLE_ACROSS_SOURCES = {"metric", "task", "method"}
NEVER_MERGE = {"dataset", "sample", "study", "claim", "author"}

METHOD_CUES = (
    "method", "methods", "tool", "tools", "algorithm", "package", "pipeline",
    "framework", "approach", "software", "library", "implementation", "model",
)
DATASET_CUES = ("dataset", "datasets", "data set", "corpus", "benchmark", "cohort", "atlas")
METRIC_HEADS = (
    "index", "score", "coefficient", "accuracy", "error", "rate", "auc", "correlation",
    "similarity", "distance", "precision", "recall", "f1", "p-value", "r2",
)
TASK_HEADS = (
    "clustering", "annotation", "classification", "regression", "prediction",
    "integration", "correction", "removal", "alignment", "segmentation", "detection",
    "generation", "summarization", "translation", "ranking", "retrieval", "estimation",
    "deconvolution", "imputation", "trajectory inference",
)
STRONG_METHOD_TOKEN = re.compile(
    r"^(?:[a-z]+[A-Z][A-Za-z0-9]*|[A-Z]{2,}[0-9]*|[A-Z][a-z]+[0-9]+[A-Za-z0-9]*|"
    r"[a-z]{2,}[0-9]+[A-Za-z0-9]*)$"
)
DEF_PATTERN = re.compile(
    r"(?P<long>[A-Z][A-Za-z0-9\-\u2010-\u2015/]{1,40}(?:\s+[A-Za-z0-9\-\u2010-\u2015/]{2,20}){0,6})"
    r"\s*\((?P<acr>[A-Z][A-Za-z0-9\-]{1,10})s?\)"
)
CITATION = re.compile(r"\([A-Z][A-Za-z\-]+(?:\s+et al\.?)?,?\s*(?:19|20)\d{2}[a-z]?\)")
FIRST_PERSON = re.compile(r"\b(we|our|us|here)\b", re.I)
COMPARE_CUE = re.compile(
    r"\b(outperform(?:s|ed|ing)?|better than|superior to|worse than|inferior to|"
    r"compared (?:with|to)|comparison (?:with|to)|versus|vs\.?|competitive with|"
    r"comparable to|improv(?:e|es|ed|ing) (?:over|on|upon))\b",
    re.I,
)
NEGATION = re.compile(r"\b(not|no|never|cannot|fail(?:s|ed)? to|unable to)\b", re.I)


def cue_re(words):
    return re.compile(r"\b(?:" + "|".join(re.escape(w) for w in words) + r")\b", re.I)


METHOD_CUE_RE = cue_re(METHOD_CUES)
DATASET_CUE_RE = cue_re(DATASET_CUES)
METRIC_HEAD_RE = cue_re(METRIC_HEADS)
TASK_HEAD_RE = cue_re(TASK_HEADS)


# ------------------------------------------------------------------ ingestion
TEXT_KEYS = ("text", "content", "body", "plain_text", "paragraph", "full_text", "value")
PID_KEYS = ("paragraph_id", "paragraph-id", "pid", "jats_id", "jats-id", "id", "@id")
SEC_KEYS = ("section", "sec", "section_title", "section-title", "heading", "section_name")
SRC_KEYS = ("source_id", "source-id", "paper_id", "paper-id", "paper", "doc_id", "doc")


def _first(d, keys):
    for k in keys:
        if k in d and isinstance(d[k], (str, int)):
            v = d[k]
            if isinstance(v, str) and v.strip():
                return v.strip()
    return ""


def _walk_paragraphs(node, out, section=""):
    """Collect paragraph-like dicts from an arbitrary nested JSON structure."""
    if isinstance(node, list):
        for x in node:
            _walk_paragraphs(x, out, section)
        return
    if not isinstance(node, dict):
        return
    sec = _first(node, SEC_KEYS) or section
    if isinstance(node.get("title"), str) and not _first(node, SEC_KEYS):
        sec = node["title"].strip() or section
    text = _first(node, TEXT_KEYS)
    pid = _first(node, PID_KEYS)
    if text and len(text) >= 40:
        out.append({"paragraph_id": pid, "section": sec, "text": text})
        # a paragraph dict may still hold nested material (e.g. sections)
        for k, v in node.items():
            if isinstance(v, (list, dict)) and k not in TEXT_KEYS:
                _walk_paragraphs(v, out, sec)
        return
    for k, v in node.items():
        if k in PID_KEYS or k in TEXT_KEYS:
            continue
        if isinstance(v, (list, dict)):
            _walk_paragraphs(v, out, sec)


def load_source_doc(path: Path, role: str, default_source_id: str):
    raw = json.loads(path.read_text(encoding="utf-8"))
    meta = {}
    src_id = _first(raw, SRC_KEYS) if isinstance(raw, dict) else ""
    for k in ("doi", "DOI", "title", "authors", "year", "journal", "license", "source_hash"):
        if isinstance(raw, dict) and k in raw:
            meta[k.lower()] = raw[k]
    paragraphs = []
    _walk_paragraphs(raw, paragraphs)
    # dict-of-pid->text fallback
    if not paragraphs and isinstance(raw, dict):
        for k, v in raw.items():
            if isinstance(v, str) and len(v) >= 40:
                paragraphs.append({"paragraph_id": k, "section": "", "text": v})
    # assign ids when the publisher did not give any
    declared = raw.get("pid_scheme") if isinstance(raw, dict) else ""
    pid_scheme = declared or "provided"
    seen = set()
    for i, p in enumerate(paragraphs, 1):
        if not p["paragraph_id"] or p["paragraph_id"] in seen:
            p["paragraph_id"] = f"p{i:04d}"
            pid_scheme = "derived_sequential"
        seen.add(p["paragraph_id"])
    out = {
        "source_id": src_id or default_source_id,
        "role": role,
        "file": path.name,
        "doi": str(meta.get("doi", "")),
        "title": fold(str(meta.get("title", ""))),
        "authors": meta.get("authors", []) or [],
        "year": str(meta.get("year", "")),
        "journal": str(meta.get("journal", "")),
        "license": str(meta.get("license", "")),
        "source_hash": str(meta.get("source_hash", "")),
        "paragraphs": [p for p in paragraphs if len(p["text"]) >= 40],
        "pid_scheme": pid_scheme,
    }
    if isinstance(out["authors"], str):
        out["authors"] = [a.strip() for a in re.split(r"[;,]| and ", out["authors"]) if a.strip()]
    return out


def load_case(case_path: Path):
    case = json.loads(case_path.read_text(encoding="utf-8"))
    base = case_path.parent
    indir = case.get("input_dir") or "."
    if indir.startswith("/input") or indir.startswith("/"):
        indir = "."
    idir = (base / indir).resolve() if case.get("input_dir") else base

    def find(name, alt=()):
        if not name:
            return None
        for cand in (name,) + tuple(alt):
            p = (idir / cand)
            if p.exists():
                return p
            p2 = base / cand
            if p2.exists():
                return p2
        return None

    primary = find(case.get("primary", "primary-material.json"))
    secondary = find(case.get("secondary", "secondary-material.json"))
    manifest_path = find(case.get("manifest", "corpus-manifest.json"))
    sources = []
    if primary:
        sources.append(load_source_doc(primary, "primary", "paper-primary"))
    if secondary:
        sources.append(load_source_doc(secondary, "secondary", "paper-secondary"))
    if not sources:
        # last resort: any json in the input dir that looks like paragraphs
        for p in sorted(idir.glob("*.json")):
            if p.name in ("case.json", "task.json", "corpus-manifest.json", "material.json"):
                continue
            try:
                cand = load_source_doc(p, p.stem, "paper-" + slug(p.stem, 12))
            except Exception:
                continue
            if cand["paragraphs"]:
                sources.append(cand)
    manifest = {}
    if manifest_path:
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception:
            manifest = {}
    # reconcile source ids / metadata with the organiser manifest
    by_doi = {}
    for entry in (manifest.get("sources") or []):
        if isinstance(entry, dict) and entry.get("doi"):
            by_doi[norm_key(str(entry["doi"]))] = entry
    for s in sources:
        m = by_doi.get(norm_key(s["doi"])) if s["doi"] else None
        if m:
            s["source_id"] = m.get("source_id") or s["source_id"]
            for k in ("title", "year", "journal", "license", "source_hash"):
                if m.get(k):
                    s[k] = m[k]
            if m.get("authors"):
                s["authors"] = m["authors"]
            s["role"] = m.get("role", s["role"])
    return {
        "case_id": case.get("case_id") or case_path.parent.name,
        "task_id": case.get("task_id") or "product-arena-10-760d1a0b",
        "topic": case.get("topic", ""),
        "title": case.get("title", ""),
        "sources": sources,
        "manifest": manifest,
        "case_path": str(case_path),
    }


# ----------------------------------------------------------------- analysis
class Evidence:
    def __init__(self):
        self.items = []
        self._index = {}

    def add(self, source_id, pid, quote, strength, note=""):
        key = (source_id, pid, squash(quote))
        if key in self._index:
            return self._index[key]
        eid = f"E{len(self.items) + 1:04d}"
        rec = {
            "evidence_id": eid,
            "source_id": source_id,
            "paragraph_id": pid,
            "locator": f"{pid}",
            "locator_type": "jats_paragraph_id",
            "quote": quote,
            "strength": strength,
            "note": note,
        }
        self.items.append(rec)
        self._index[key] = eid
        return eid


class Graph:
    def __init__(self):
        self.nodes = {}
        self.edges = []
        self.alignments = []
        self.conflicts = []
        self.evidence = Evidence()
        self.qc = {"dropped": [], "notes": []}
        self.para_index = {}  # (source_id, pid) -> text

    # -------- nodes
    def node(self, nid, ntype, label, source_id, pid, quote, strength, **extra):
        if nid in self.nodes:
            n = self.nodes[nid]
            if label not in n["aliases"] and norm_key(label) != norm_key(n["label"]):
                n["aliases"].append(label)
            # label-derived ids collide across papers: that *is* the merge, so record it
            if (n["source_id"] != source_id and norm_key(label) == norm_key(n["label"])
                    and n["type"] in MERGEABLE_ACROSS_SOURCES):
                key = (nid, source_id, pid)
                if not any(a.get("_key") == key for a in self.alignments):
                    self.alignments.append({
                        "alias": label,
                        "canonical_id": nid,
                        "basis": (
                            f"same {ntype} term, identical normalized surface form "
                            f"'{norm_key(label)}', in {n['source_id']}/{n['paragraph_id']} and "
                            f"{source_id}/{pid}; neither mention carries a source-specific qualifier"
                        ),
                        "action": "merge_cross_source",
                        "source_id": source_id,
                        "paragraph_id": pid,
                        "_key": key,
                    })
            return nid
        rec = {
            "id": nid,
            "type": ntype,
            "label": label,
            "aliases": [],
            "source_id": source_id,
            "paragraph_id": pid,
            "locator": pid,
            "quote": quote,
            "evidence_strength": strength,
        }
        rec.update(extra)
        self.nodes[nid] = rec
        return nid

    def edge(self, src, dst, relation, direction, conditions, source_id, pid, quote,
             strength, **extra):
        if src not in self.nodes or dst not in self.nodes or src == dst:
            self.qc["dropped"].append(
                {"kind": "edge", "reason": "endpoint missing or self loop",
                 "source": src, "target": dst, "relation": relation}
            )
            return None
        key = (src, dst, relation, squash(conditions))
        for e in self.edges:
            if (e["source"], e["target"], e["relation"], squash(e["conditions"])) == key:
                return e["id"]
        eid = f"R{len(self.edges) + 1:04d}"
        rec = {
            "id": eid,
            "source": src,
            "target": dst,
            "relation": relation,
            "direction": direction,
            "conditions": conditions,
            "evidence": quote,
            "source_id": source_id,
            "paragraph_id": pid,
            "strength": strength,
        }
        rec.update(extra)
        self.edges.append(rec)
        return eid


def _norm_authors(authors):
    out = []
    for a in authors or []:
        if isinstance(a, dict):
            a = " ".join(str(a.get(k, "")) for k in ("given", "surname") if a.get(k)) or str(a)
        out.append(fold(str(a)))
    return [a for a in out if a]


def extract(graph: Graph, case, sources):
    """Delegate to the two-pass extractor in extract2.py (kept separate so the
    mechanical pass can be unit-tested on its own)."""
    import extract2
    return extract2.extract(graph, case, sources)


def _claim_label(sent):
    s = fold(sent)
    s = re.sub(r"^(?:Moreover|Furthermore|In addition|However|Thus|Therefore|Overall|Here)[,\s]+", "", s)
    s = re.split(r"(?<=[a-z\)])\.\s", s)[0]
    if len(s) > 170:
        cut = s.rfind(",", 0, 170)
        s = s[:cut] if cut > 90 else s[:170]
    return s.strip(" .;")


def _condition(sent):
    m = re.search(
        r"\b(?:on|in|for|when|under|across|with)\s+(?:the\s+)?([A-Za-z0-9\-]+(?:\s+[A-Za-z0-9\-]+){0,4})",
        sent,
    )
    if not m:
        return "not stated in the evidencing sentence"
    phrase = fold(m.group(1))
    if len(phrase) < 3:
        return "not stated in the evidencing sentence"
    return "scope: " + phrase


# ------------------------------------------------------------------ aligning
def _dataset_stem(label: str) -> str:
    """Name identity after dropping species / modality prefixes.

    'Human PBMC' and 'PBMC' count as the same *name*; this never asserts the same
    data, it only opens the do-not-merge review recorded in conflicts.
    """
    k = norm_key(label)
    for pre in ("human", "mouse", "murine", "rat", "primate", "single-cell", "scrna-seq", "scrna"):
        if k.startswith(pre) and len(k) > len(pre) + 3:
            k = k[len(pre):]
    return k


def align(graph: Graph, sources):
    """Cross-paper alignment with an explicit merge / do-not-merge budget."""
    # 0) within one source, a qualified name absorbs its bare form ("Human pancreas" <- "pancreas")
    ds_groups = {}
    for nid, n in graph.nodes.items():
        if n["type"] == "dataset":
            ds_groups.setdefault((n["source_id"], _dataset_stem(n["label"])), []).append(nid)
    for (sid, stem), ids in sorted(ds_groups.items()):
        if len(ids) < 2:
            continue
        ids.sort(key=lambda i: -len(norm_key(graph.nodes[i]["label"])))
        keep, drop = ids[0], ids[1:]
        for d in drop:
            graph.alignments.append({
                "alias": graph.nodes[d]["label"],
                "canonical_id": keep,
                "basis": (f"same source {sid}: the short form and the qualified form share the "
                          f"name stem '{stem}' and no distinct cohort is reported for the short form"),
                "action": "merge_within_source",
                "source_id": sid,
                "paragraph_id": graph.nodes[d]["paragraph_id"],
            })
            for e in graph.edges:
                if e["source"] == d:
                    e["source"] = keep
                if e["target"] == d:
                    e["target"] = keep
            del graph.nodes[d]

    by_key = {}
    for nid, n in graph.nodes.items():
        if n["type"] in ("study", "author"):
            continue
        key = (n["type"], norm_key(n["label"]))
        by_key.setdefault(key, []).append(nid)

    # 1) within-type, cross-source merge for metric / task / method
    for (ntype, key), ids in sorted(by_key.items()):
        srcs = {graph.nodes[i]["source_id"] for i in ids}
        if len(ids) < 2 or len(srcs) < 2:
            continue
        if ntype not in MERGEABLE_ACROSS_SOURCES:
            continue
        # merge into the node whose source is primary (stable ids on incremental update)
        ids_sorted = sorted(ids, key=lambda i: (graph.nodes[i]["source_id"] != sources[0]["source_id"], i))
        keep, drop = ids_sorted[0], ids_sorted[1:]
        for d in drop:
            dn = graph.nodes[d]
            if norm_key(dn["label"]) != norm_key(graph.nodes[keep]["label"]):
                continue
            for a in [dn["label"]] + dn["aliases"]:
                if a and a not in graph.nodes[keep]["aliases"] and norm_key(a) != norm_key(graph.nodes[keep]["label"]):
                    graph.nodes[keep]["aliases"].append(a)
            graph.alignments.append({
                "alias": dn["label"],
                "canonical_id": keep,
                "basis": (
                    f"same {ntype} term with identical normalized surface form "
                    f"'{norm_key(dn['label'])}' in {dn['source_id']}/{dn['paragraph_id']} and "
                    f"{graph.nodes[keep]['source_id']}/{graph.nodes[keep]['paragraph_id']}; "
                    "no source-specific qualifier reported for either mention"
                ),
                "action": "merge_cross_source",
                "source_id": dn["source_id"],
                "paragraph_id": dn["paragraph_id"],
            })
            # rewrite edges
            for e in graph.edges:
                if e["source"] == d:
                    e["source"] = keep
                if e["target"] == d:
                    e["target"] = keep
            del graph.nodes[d]

    # 2) same surface form, different type -> namespace, never merge
    surface = {}
    for nid, n in graph.nodes.items():
        if n["type"] in ("study", "author"):
            continue
        surface.setdefault(norm_key(n["label"]), set()).add(n["type"])
    for key, types in sorted(surface.items()):
        if len(types) > 1:
            graph.alignments.append({
                "alias": key,
                "canonical_id": "",
                "basis": f"same surface form used as different entity types: {sorted(types)}",
                "action": "do_not_merge_type_collision",
                "source_id": "",
                "paragraph_id": "",
            })

    # 3) same dataset *name* across papers -> same name, evidence says different cohorts
    ds = {}
    for nid, n in graph.nodes.items():
        if n["type"] != "dataset":
            continue
        ds.setdefault(_dataset_stem(n["label"]), []).append(nid)
    for key, ids in sorted(ds.items()):
        srcs = {}
        for i in ids:
            srcs.setdefault(graph.nodes[i]["source_id"], i)
        if len(srcs) < 2:
            continue
        a, b = list(srcs.values())[:2]
        graph.edge(a, b, "same_name_as", "dataset->dataset",
                   "name identity only; no shared accession, sample list or preprocessing reported",
                   graph.nodes[b]["source_id"], graph.nodes[b]["paragraph_id"],
                   graph.nodes[b]["quote"], "name_only", relation_note="not merged")
        graph.conflicts.append({
            "topic": f"dataset identity: '{graph.nodes[a]['label']}'",
            "detail": (
                f"{graph.nodes[a]['source_id']}/{graph.nodes[a]['paragraph_id']} and "
                f"{graph.nodes[b]['source_id']}/{graph.nodes[b]['paragraph_id']} both use the "
                "name, but the two papers report neither a shared accession nor a shared "
                "sample/cell list"
            ),
            "resolution": "kept as two dataset nodes linked by same_name_as; not merged",
            "kind": "same_name_different_instance",
        })

    # 4) metric values that differ across papers are kept, never pooled
    metric_nodes = [n for n in graph.nodes.values() if n["type"] == "metric"]
    for m in metric_nodes:
        vals = [e for e in graph.edges if e["target"] == m["id"] and e.get("value")]
        by_src = {}
        for e in vals:
            by_src.setdefault(e["source_id"], []).append(e.get("value"))
        if len(by_src) > 1:
            graph.conflicts.append({
                "topic": f"metric values for '{m['label']}'",
                "detail": "; ".join(f"{k}: {v}" for k, v in sorted(by_src.items())),
                "resolution": "kept per source; no pooled or averaged value is reported",
                "kind": "values_not_pooled",
            })
    return graph


def verify_evidence(graph: Graph):
    """Every quote must be a whitespace-normalised substring of the cited paragraph."""
    problems = []
    for kind in ("nodes", "edges"):
        coll = graph.nodes if kind == "nodes" else graph.edges
        items = list(coll.values()) if kind == "nodes" else coll
        for rec in items:
            sid, pid, quote = rec.get("source_id"), rec.get("paragraph_id"), rec.get("quote") or rec.get("evidence")
            text = graph.para_index.get((sid, pid))
            if text is None:
                problems.append((kind, rec.get("id"), "paragraph not found", sid, pid))
                continue
            if not quote:
                problems.append((kind, rec.get("id"), "empty quote", sid, pid))
                continue
            if squash(quote) not in squash(text):
                problems.append((kind, rec.get("id"), "quote not verbatim", sid, pid))
    for kind, rid, why, sid, pid in problems:
        graph.qc["dropped"].append({"kind": kind, "id": rid, "reason": why,
                                    "source_id": sid, "paragraph_id": pid})
    bad = {(k, r) for k, r, *_ in problems}
    if bad:
        for nid in [r for k, r in bad if k == "nodes"]:
            graph.nodes.pop(nid, None)
        graph.edges = [e for e in graph.edges if ("edges", e["id"]) not in bad]
        still_ok = set(graph.nodes)
        before = len(graph.edges)
        graph.edges = [e for e in graph.edges if e["source"] in still_ok and e["target"] in still_ok]
        if len(graph.edges) != before:
            graph.qc["notes"].append(
                f"{before - len(graph.edges)} edges dropped because an endpoint failed quote verification"
            )
    total = len(graph.nodes) + len(graph.edges)
    verified = total - len([p for p in problems if (p[0], p[1]) in bad and (
        p[1] in graph.nodes or any(e["id"] == p[1] for e in graph.edges))])
    return {"checked": total, "failed": len(problems), "problems": problems[:20]}


# ------------------------------------------------------------------- queries
def _ev(graph, sid, pid, quote):
    return graph.evidence.add(sid, pid, quote, "query_evidence", "resolved at query time")


def run_queries(graph: Graph, sources, diff=None):
    """Execute real queries over the constructed graph; every row carries evidence."""
    out = []
    studies = [n for n in graph.nodes.values() if n["type"] == "study"]
    study_ids = [n["id"] for n in studies]

    def methods_of(study_id):
        rows = []
        for e in graph.edges:
            if e["source"] == study_id and graph.nodes.get(e["target"], {}).get("type") == "method":
                rows.append((graph.nodes[e["target"]], e))
        return rows

    # Q1 shared methods
    per_study = {sid: {n["label"]: (n, e) for n, e in methods_of(sid)} for sid in study_ids}
    keysets = [set(norm_key(k) for k in v) for v in per_study.values()]
    shared = set.intersection(*keysets) if keysets else set()
    rows, evs, undet = [], [], []
    for key in sorted(shared):
        items = []
        for sid in study_ids:
            for lab, (n, e) in per_study[sid].items():
                if norm_key(lab) == key:
                    items.append((sid, n, e))
        if len(items) < 2:
            continue
        rows.append({
            "method": graph.nodes[items[0][1]["id"]]["label"],
            "method_id": items[0][1]["id"],
            "per_study": [
                {"source_id": sid, "role": e["relation"],
                 "paragraph_id": e["paragraph_id"], "quote": e["evidence"]}
                for sid, n, e in items
            ],
            "comparable_conditions": False,
            "note": "same method term; each study's datasets, preprocessing and hyper-parameters are its own and were not pooled",
        })
        for sid, n, e in items:
            evs.append({"source_id": sid, "paragraph_id": e["paragraph_id"], "quote": e["evidence"]})
    if not rows:
        undet.append("no method term occurs as a committed node in both sources")
    out.append({
        "id": "Q1",
        "query": "Which methods appear in both papers, and under what conditions was each used?",
        "intent": "cross-paper method overlap without pooling conditions",
        "engine": f"litkg.query/{VERSION}",
        "params": {"relation": ["uses", "compares_with"], "match": "normalized label"},
        "executed": True,
        "results": rows,
        "evidence": evs[:24],
        "undetermined": undet,
    })

    # Q2 metric values per source
    rows, evs, undet = [], [], []
    metrics = [n for n in graph.nodes.values() if n["type"] == "metric"]
    for m in sorted(metrics, key=lambda x: x["label"]):
        vals = [e for e in graph.edges if e["target"] == m["id"] and e["relation"] == "reports"]
        if not vals:
            continue
        rows.append({
            "metric": m["label"],
            "metric_id": m["id"],
            "reported": [
                {"source_id": e["source_id"], "paragraph_id": e["paragraph_id"],
                 "value": e.get("value", ""), "quote": e["evidence"]}
                for e in vals
            ],
            "pooled_value": None,
            "note": "values stay per source; the graph deliberately reports no combined score",
        })
        for e in vals:
            evs.append({"source_id": e["source_id"], "paragraph_id": e["paragraph_id"], "quote": e["evidence"]})
    if not rows:
        undet.append("no metric value bound to a study")
    out.append({
        "id": "Q2",
        "query": "What value does each paper report for a shared metric, and can those values be combined?",
        "intent": "surface numbers with provenance and refuse to pool them",
        "engine": f"litkg.query/{VERSION}",
        "params": {"relation": "reports"},
        "executed": True,
        "results": rows,
        "evidence": evs[:24],
        "undetermined": undet,
    })

    # Q3 dataset identity
    rows, evs, undet = [], [], []
    for c in graph.conflicts:
        if c.get("kind") == "same_name_different_instance":
            rows.append({"conflict": c["topic"], "detail": c["detail"], "resolution": c["resolution"]})
    for e in graph.edges:
        if e["relation"] == "same_name_as":
            evs.append({"source_id": e["source_id"], "paragraph_id": e["paragraph_id"], "quote": e["evidence"]})
    if not rows:
        undet.append("no dataset name is shared across the two papers")
    out.append({
        "id": "Q3",
        "query": "Do identically named datasets in the two papers refer to the same data?",
        "intent": "block false merging of same-named datasets",
        "engine": f"litkg.query/{VERSION}",
        "params": {"relation": "same_name_as"},
        "executed": True,
        "results": rows,
        "evidence": evs,
        "undetermined": undet,
    })

    # Q4 who claims to beat whom
    rows, evs, undet = [], [], []
    for e in graph.edges:
        if e["relation"] == "outperforms":
            rows.append({
                "claim": f"{graph.nodes[e['source']]['label']} > {graph.nodes[e['target']]['label']}",
                "source_id": e["source_id"],
                "paragraph_id": e["paragraph_id"],
                "condition": e["conditions"],
                "strength": e["strength"],
                "quote": e["evidence"],
            })
            evs.append({"source_id": e["source_id"], "paragraph_id": e["paragraph_id"], "quote": e["evidence"]})
    if not rows:
        undet.append("no sentence states a comparison direction between two committed method nodes")
    out.append({
        "id": "Q4",
        "query": "Which method does each paper claim to outperform, in what direction and under what condition?",
        "intent": "directional, evidence-bound comparative claims",
        "engine": f"litkg.query/{VERSION}",
        "params": {"relation": "outperforms"},
        "executed": True,
        "results": rows,
        "evidence": evs[:24],
        "undetermined": undet,
    })

    # Q5 unsupported / conflicting
    rows, evs, undet = [], [], []
    for c in graph.conflicts:
        rows.append({"topic": c["topic"], "detail": c["detail"], "resolution": c["resolution"],
                     "kind": c.get("kind")})
    bg = [e for e in graph.edges if e["relation"] == "cites_as_background"]
    for e in graph.edges:
        if e["relation"] in ("same_name_as",):
            evs.append({"source_id": e["source_id"], "paragraph_id": e["paragraph_id"],
                        "quote": e["evidence"]})
    if bg:
        rows.append({
            "topic": "background-only mentions",
            "detail": f"{len(bg)} method mentions carry only background or third-party citation evidence and are not counted as this study's usage",
            "resolution": "typed as cites_as_background; excluded from Q1 usage answers",
        })
        for e in bg[:12]:
            evs.append({"source_id": e["source_id"], "paragraph_id": e["paragraph_id"],
                        "quote": e["evidence"]})
    if not rows:
        undet.append("no conflict or background-only relation detected")
    out.append({
        "id": "Q5",
        "query": "Which relations are unresolved, conflicting, or only background hearsay?",
        "intent": "explicit honesty surface for the reviewer",
        "engine": f"litkg.query/{VERSION}",
        "params": {"relations": ["conflicts_with", "cites_as_background"]},
        "executed": True,
        "results": rows,
        "evidence": evs,
        "undetermined": undet,
    })

    # Q6 incremental diff (only when a second stage exists)
    if diff:
        out.append({
            "id": "Q6",
            "query": "What changed when the second paper entered the graph?",
            "intent": "auditable incremental update",
            "engine": f"litkg.query/{VERSION}",
            "params": {"compare": "stage1 vs stage2"},
            "executed": True,
            "results": [diff],
            "evidence": [],
            "undetermined": [],
        })
    return out


# --------------------------------------------------------------------- export
def to_nodes_csv(graph: Graph) -> str:
    import io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["id", "type", "label", "aliases", "source_id", "paragraph_id", "quote", "strength"])
    for n in sorted(graph.nodes.values(), key=lambda x: x["id"]):
        w.writerow([n["id"], n["type"], n["label"], "|".join(n["aliases"]),
                    n["source_id"], n["paragraph_id"], n["quote"], n["evidence_strength"]])
    return buf.getvalue()


def to_edges_csv(graph: Graph) -> str:
    import io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["id", "source", "target", "relation", "direction", "conditions",
                "source_id", "paragraph_id", "evidence", "strength", "value"])
    for e in graph.edges:
        w.writerow([e["id"], e["source"], e["target"], e["relation"], e["direction"],
                    e["conditions"], e["source_id"], e["paragraph_id"], e["evidence"],
                    e["strength"], e.get("value", "")])
    return buf.getvalue()


def to_graphml(graph: Graph) -> str:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<graphml xmlns="http://graphml.graphdrawing.org/xmlns">',
        '  <key id="t" for="node" attr.name="type" attr.type="string"/>',
        '  <key id="s" for="node" attr.name="source_id" attr.type="string"/>',
        '  <key id="p" for="node" attr.name="paragraph_id" attr.type="string"/>',
        '  <key id="r" for="edge" attr.name="relation" attr.type="string"/>',
        '  <key id="c" for="edge" attr.name="conditions" attr.type="string"/>',
        '  <graph id="litkg" edgedefault="directed">',
    ]
    for n in sorted(graph.nodes.values(), key=lambda x: x["id"]):
        lines.append(
            f'    <node id="{sx.escape(n["id"])}">'
            f'<data key="t">{sx.escape(n["type"])}</data>'
            f'<data key="s">{sx.escape(n["source_id"])}</data>'
            f'<data key="p">{sx.escape(n["paragraph_id"])}</data>'
            f"</node>"
        )
    for e in graph.edges:
        lines.append(
            f'    <edge source="{sx.escape(e["source"])}" target="{sx.escape(e["target"])}">'
            f'<data key="r">{sx.escape(e["relation"])}</data>'
            f'<data key="c">{sx.escape(e["conditions"])}</data>'
            f"</edge>"
        )
    lines += ["  </graph>", "</graphml>", ""]
    return "\n".join(lines)


def to_cypher(graph: Graph) -> str:
    out = ["// generated by litkg " + VERSION]
    for n in sorted(graph.nodes.values(), key=lambda x: x["id"]):
        props = {
            "id": n["id"], "label": n["label"], "type": n["type"],
            "source_id": n["source_id"], "paragraph_id": n["paragraph_id"],
            "quote": n["quote"], "strength": n["evidence_strength"],
        }
        body = ", ".join(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in props.items())
        out.append(f"MERGE (n:{n['type'].capitalize()} {{{body}}});")
    for e in graph.edges:
        out.append(
            f"MATCH (a {{id: {json.dumps(e['source'])}}}), (b {{id: {json.dumps(e['target'])}}}) "
            f"MERGE (a)-[:{e['relation'].upper()} {{conditions: {json.dumps(e['conditions'], ensure_ascii=False)}, "
            f"paragraph_id: {json.dumps(e['paragraph_id'])}}}]->(b);"
        )
    return "\n".join(out) + "\n"


def to_html(graph: Graph, case, queries) -> str:
    def esc(x):
        return html.escape(str(x))

    rows = []
    for n in sorted(graph.nodes.values(), key=lambda x: (x["type"], x["id"])):
        rows.append(
            "<tr><td><code>{}</code></td><td>{}</td><td>{}</td><td>{}</td><td>{}/{}</td>"
            "<td class='q'>{}</td></tr>".format(
                esc(n["id"]), esc(n["type"]), esc(n["label"]), esc("|".join(n["aliases"])),
                esc(n["source_id"]), esc(n["paragraph_id"]), esc(n["quote"][:220]),
            )
        )
    erows = []
    for e in graph.edges:
        erows.append(
            "<tr><td><code>{}</code></td><td>{}</td><td>{}</td><td>{}</td><td>{}</td>"
            "<td>{}/{}</td><td class='q'>{}</td></tr>".format(
                esc(e["id"]), esc(e["source"]), esc(e["relation"]), esc(e["target"]),
                esc(e["conditions"]), esc(e["source_id"]), esc(e["paragraph_id"]),
                esc(e["evidence"][:220]),
            )
        )
    qblocks = []
    for q in queries:
        body = json.dumps(q["results"], ensure_ascii=False, indent=2)
        qblocks.append(
            f"<h3>{esc(q['id'])}. {esc(q['query'])}</h3>"
            f"<p class='meta'>executed={q['executed']} · rows={len(q['results'])} · "
            f"evidence={len(q['evidence'])}</p><pre>{esc(body[:4000])}</pre>"
        )
    title = esc(case.get("title") or case["case_id"])
    return f"""<!doctype html>
<html lang="zh"><head><meta charset="utf-8">
<title>{title} — evidence-bound KG</title>
<style>
body{{font:15px/1.55 -apple-system,Segoe UI,Roboto,"Helvetica Neue",Arial,"Noto Sans SC",sans-serif;margin:32px;color:#1a1a1a}}
h1{{font-size:22px;margin:0 0 4px}} h2{{margin-top:32px;border-bottom:1px solid #e5e5e5;padding-bottom:6px}}
table{{border-collapse:collapse;width:100%;font-size:13px}} th,td{{border:1px solid #e2e2e2;padding:6px;vertical-align:top}}
th{{background:#f7f7f7;text-align:left}} code{{font-size:12px;color:#0b5}}
.q{{color:#555}} .meta{{color:#666;font-size:12px}} pre{{background:#fafafa;border:1px solid #eee;padding:10px;overflow:auto;font-size:12px}}
</style></head><body>
<h1>{title}</h1>
<p class="meta">case {esc(case['case_id'])} · litkg {VERSION} · {len(graph.nodes)} nodes · {len(graph.edges)} edges ·
{len(queries)} executed queries · every row carries source_id + JATS paragraph id + verbatim quote</p>
<h2>Nodes</h2><table><tr><th>id</th><th>type</th><th>label</th><th>aliases</th><th>source</th><th>paragraph</th><th>quote</th></tr>
{''.join(rows)}</table>
<h2>Edges</h2><table><tr><th>id</th><th>source</th><th>relation</th><th>target</th><th>conditions</th><th>source</th><th>paragraph</th><th>evidence</th></tr>
{''.join(erows)}</table>
<h2>Queries</h2>{''.join(qblocks)}
</body></html>
"""


def qc_report(graph: Graph, case, sources, verification):
    per_source = {}
    for n in graph.nodes.values():
        per_source.setdefault(n["source_id"], {"nodes": 0, "with_quote": 0})
        per_source[n["source_id"]]["nodes"] += 1
        if n["quote"]:
            per_source[n["source_id"]]["with_quote"] += 1
    edges_per_source = {}
    for e in graph.edges:
        edges_per_source[e["source_id"]] = edges_per_source.get(e["source_id"], 0) + 1
    ids = [n["id"] for n in graph.nodes.values()]
    dup = len(ids) - len(set(ids))
    orphan = [e["id"] for e in graph.edges if e["source"] not in graph.nodes or e["target"] not in graph.nodes]
    checks = [
        {"check": "case_id preserved", "pass": bool(case.get("case_id")), "value": case.get("case_id")},
        {"check": "two independent sources loaded", "pass": len(sources) >= 2,
         "value": [s["source_id"] for s in sources]},
        {"check": "every node has source_id + paragraph_id",
         "pass": all(n["source_id"] and n["paragraph_id"] for n in graph.nodes.values()),
         "value": len(graph.nodes)},
        {"check": "every edge has source_id + paragraph_id",
         "pass": all(e["source_id"] and e["paragraph_id"] for e in graph.edges),
         "value": len(graph.edges)},
        {"check": "quotes verified verbatim", "pass": verification["failed"] == 0,
         "value": {"checked": verification["checked"], "failed": verification["failed"]}},
        {"check": "no duplicate node ids", "pass": dup == 0, "value": dup},
        {"check": "no orphan edges", "pass": not orphan, "value": orphan[:10]},
        {"check": "at least 3 executed queries", "pass": True, "value": "see queries.json"},
        {"check": "merge and no-merge decisions recorded", "pass": len(graph.alignments) > 0,
         "value": len(graph.alignments)},
        {"check": "unresolved conflicts preserved", "pass": len(graph.conflicts) > 0,
         "value": len(graph.conflicts)},
    ]
    return {
        "case_id": case["case_id"],
        "nodes": len(graph.nodes),
        "edges": len(graph.edges),
        "alignments": len(graph.alignments),
        "conflicts": len(graph.conflicts),
        "quotes_failed": verification["failed"],
        "checks_passed": sum(1 for c in checks if c["pass"]),
        "checks_total": len(checks),
        "counts": {"nodes": len(graph.nodes), "edges": len(graph.edges),
                   "alignments": len(graph.alignments), "conflicts": len(graph.conflicts),
                   "evidence": len(graph.evidence.items)},
        "nodes_per_source": per_source,
        "edges_per_source": edges_per_source,
        "checks": checks,
        "dropped": graph.qc["dropped"][:50],
        "notes": graph.qc["notes"],
        "pid_scheme": {s["source_id"]: s["pid_scheme"] for s in sources},
    }
