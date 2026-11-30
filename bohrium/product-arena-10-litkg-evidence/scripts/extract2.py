#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Precision-first entity / relation extraction (pass 2 of the litkg pipeline).

Why two passes: a single regex sweep over scientific prose produces hundreds of
false entities ("Existing", "Linear", "While"). Here every surface form is first
collected with the sentence that mentions it, then committed only if it survives a
cue/shape/frequency test. Everything that survives still has to pass the verbatim
quote check in litkg.verify_evidence before it reaches result.json.
"""
from __future__ import annotations

import re

import litkg as L
from litkg import CITATION, DEF_PATTERN, FIRST_PERSON, fold, norm_key, slug, split_sentences

# Words that look like names but never name a scientific object.
BLOCK = {
    "the", "a", "an", "this", "these", "those", "we", "our", "us", "it", "its",
    "they", "their", "in", "on", "at", "for", "with", "by", "as", "from", "to",
    "of", "and", "or", "but", "if", "when", "while", "where", "which", "who",
    "however", "although", "though", "because", "since", "thus", "therefore",
    "moreover", "furthermore", "additionally", "finally", "first", "second",
    "third", "here", "there", "then", "also", "only", "even", "still", "yet",
    "such", "same", "other", "another", "both", "each", "all", "most", "many",
    "some", "several", "various", "different", "new", "novel", "recent",
    "previous", "current", "existing", "standard", "conventional", "typical",
    "linear", "bayesian", "generative", "sequential", "joint", "global", "local",
    "deep", "neural", "machine", "single", "multiple", "count", "based",
    "overview", "unlike", "table", "figure", "fig", "supplementary", "eq",
    "equation", "section", "results", "result", "methods", "method", "model",
    "models", "approach", "analysis", "study", "data", "dataset", "datasets",
    "batch", "batches", "cell", "cells", "gene", "genes", "sample", "samples",
    "cluster", "clusters", "clustering", "integration", "correction", "removal",
    "estimation", "detection", "prediction", "classification", "performance",
    "accuracy", "quality", "size", "time", "memory", "human", "mouse", "mice",
    "patients", "patient", "disease", "control", "case", "use", "using", "used",
    "well", "also", "one", "two", "three", "four", "five", "six", "seven",
    "eight", "nine", "ten", "first", "last", "next", "following", "above",
    "below", "left", "right", "high", "low", "large", "small", "full", "total",
    "average", "mean", "median", "number", "level", "levels", "value", "values",
    "type", "types", "group", "groups", "set", "sets", "part", "parts", "side",
    "figure", "panel", "bars", "bar", "line", "lines", "point", "points",
    "linux", "windows", "python", "r", "java", "matlab", "github", "bioconductor",
    "rna", "dna", "covid", "sars", "pcr", "gapdh", "t2d", "auc", "roc",
    "after", "notably", "subsequently", "within", "besides", "inspired", "note",
    "overall", "specifically", "prior", "writing", "sect", "calculation", "domain",
    "visualization", "methodology", "genomics", "ontology", "accordingly",
    "importantly", "interestingly", "collectively", "together", "instead",
    "additionally", "consequently", "similarly", "conversely", "namely", "since",
    "given", "due", "via", "per", "versus", "toward", "towards", "across",
}

GENERIC_SHAPE_PREFIX = re.compile(
    r"^(?:Cell|Gene|Data|Batch|Sample|Method|Model|Cluster|Single|Multi|Cross|"
    r"High|Low|Large|Small|Whole|Full|Total|Average|Mean|Global|Local|Joint)\b"
)
STRONG = re.compile(
    r"^(?:[a-z]+[A-Z][A-Za-z0-9]*"          # scVI, fastMNN, scMerge, kBET
    r"|[A-Z]{2,}[a-z0-9]*"                   # COBRA, MAST, BBKNN
    r"|[A-Z][a-z]+[A-Z][A-Za-z0-9]*"         # ComBat, MetaNeighbor, SeuratData
    r"|[A-Z][a-z]+[0-9]+[A-Za-z0-9]*"        # Seurat5-like
    r"|[A-Z][A-Za-z0-9]*[0-9][A-Za-z0-9]*)$"  # Tq2, PC1
)
METHOD_WORD = re.compile(
    r"\b(?:method|methods|algorithm|package|pipeline|framework|tool|software|"
    r"library|program|implementation|approach)\b", re.I
)
DATASET_WORD = re.compile(r"\b(?:dataset|datasets|data set|data sets|cohort|benchmark|corpus|atlas)\b", re.I)
COMPARE_WORD = re.compile(
    r"\b(?:baseline|compared (?:with|to)|comparison|versus|vs\.?|benchmark(?:ed|ing)?)\b", re.I
)
USE_WORD = re.compile(r"\b(?:use|used|uses|using|apply|applied|applies|employ(?:s|ed)?|"
                      r"adopt(?:s|ed)?|implement(?:s|ed)?|run|ran|perform(?:s|ed)?)\b", re.I)
OUTPERFORM = re.compile(
    r"\b(outperform(?:s|ed|ing)?|is superior to|was superior to|better than|"
    r"improv(?:e|es|ed|ing) (?:over|on|upon)|competitive with|comparable to)\b", re.I
)
METRIC_DEF_WORD = re.compile(
    r"\b(index|indices|score|scores|coefficient|accuracy|error|rate|correlation|"
    r"similarity|distance|precision|recall|f1|purity|entropy|area under|silhouette|"
    r"separation|divergence|overlap|modularity|consistency|width)\b", re.I
)
METRIC_CONTEXT = re.compile(
    r"\b(?:index|indices|score|scores|metric|metrics|measure|coefficient|accuracy|"
    r"correlation|silhouette|entropy|purity|error|rate|precision|recall|f1|auc|"
    r"evaluat(?:e|ed|ion)|assess(?:ed|ment)?|quantif(?:y|ied))\b", re.I
)
DATASET_BAD = {
    "entire", "whole", "real", "simulated", "simulation", "combined", "pooled",
    "merged", "raw", "processed", "gene expression", "rna-seq", "scrna-seq",
    "single-cell", "experiment on this", "loss of", "the", "this", "these",
    "each", "all", "both", "such", "our", "their", "available", "public",
    "large", "small", "benchmark", "evaluation", "training", "test", "validation",
    "reference", "target", "query", "multi-batch", "multi", "batch",
    "corrected", "integrated", "original", "input", "output", "full", "same",
    "different", "individual", "single", "concatenated", "aligned", "batch-corrected",
    "downsampled", "filtered", "normalized", "scaled", "imputed", "resulting",
    "aforementioned", "corresponding", "underlying", "observed", "collected",
}

TASK_STOP = {"of", "in", "to", "and", "the", "a", "an", "for", "with", "by", "on",
             "as", "that", "which", "this", "these", "our", "their", "its"}


def shape_strong(tok: str) -> bool:
    return bool(STRONG.match(tok.replace("-", "")))


def clean(s: str) -> str:
    return s.strip(" \t.,;:()[]\"'")


def ok_name(tok: str, surnames: set) -> bool:
    t = clean(tok)
    if len(t) < 2 or len(t) > 42:
        return False
    if t.lower() in BLOCK or t in surnames or t.lower() in {s.lower() for s in surnames}:
        return False
    if norm_key(t) in {norm_key(x) for x in BLOCK}:
        return False
    if not re.search(r"[A-Za-z]", t):
        return False
    if GENERIC_SHAPE_PREFIX.match(t) and len(t.split()) == 1 and not shape_strong(t):
        return False
    return True


def section_strength(section: str) -> str:
    sec = (section or "").lower()
    if re.search(r"result|discussion|finding", sec):
        return "direct"
    if re.search(r"method|material|experiment|data collection", sec):
        return "method"
    if re.search(r"intro|background|related", sec):
        return "background"
    if re.search(r"abstract", sec):
        return "abstract"
    return "body"


def classify_definition(long: str):
    low = long.lower()
    if METRIC_DEF_WORD.search(low):
        return "metric"
    if re.search(r"\b(?:dataset|cohort|corpus|benchmark|atlas|database)\b", low):
        return "dataset"
    if re.search(r"\b(?:task|problem)\b", low):
        return "task"
    if re.search(r"\b(?:method|algorithm|package|pipeline|framework|tool|software|"
                 r"library|program|approach|model|index|integration|correction)\b", low):
        return "method"
    if len(long.split()) >= 3:
        return "method"
    return None


class Cand:
    __slots__ = ("label", "type", "long", "alias", "mentions")

    def __init__(self, label, ntype, long="", alias=""):
        self.label = label
        self.type = ntype
        self.long = long
        self.alias = alias
        self.mentions = []

    def mention(self, pid, section, sent, strength, cue, start, end, value=""):
        self.mentions.append({
            "pid": pid, "section": section, "sent": sent, "strength": strength,
            "cue": cue, "start": start, "end": end, "value": value,
        })


def _collect(s, cands):
    surnames = set()
    for p in s["paragraphs"]:
        for m in CITATION.finditer(p["text"]):
            inner = m.group(0).strip("()")
            surnames.add(inner.split()[0])
        for m in re.finditer(r"\b([A-Z][A-Za-z\-]{2,20})\s+et al\.", p["text"]):
            surnames.add(m.group(1))

    freq = {}
    for p in s["paragraphs"]:
        text, pid, section = p["text"], p["paragraph_id"], p["section"]
        strength = section_strength(section)
        for (cs, ce) in split_sentences(text):
            sent = text[cs:ce]
            if len(sent.strip()) < 25:
                continue
            _sentence_cands(sent, pid, section, strength, surnames, cands, text, cs)
            # frequency pass: a plain capitalised name repeated in method context
            method_ctx = (
                bool(METHOD_WORD.search(sent)) or bool(USE_WORD.search(sent))
                or bool(COMPARE_WORD.search(sent))
                or section_strength(section) in ("method", "direct")
            )
            if not method_ctx:
                continue
            for m in re.finditer(r"\b([A-Z][A-Za-z][A-Za-z0-9\-]{2,18})\b", sent):
                tok = m.group(1)
                if tok in surnames or tok.lower() in BLOCK:
                    continue
                sentence_initial = not sent[:m.start()].strip()
                if sentence_initial and not shape_strong(tok):
                    continue  # capitalisation only reflects the sentence start
                if tok.endswith("ly") and len(tok) > 6:
                    continue
                after = sent[m.end():m.end() + 22].lower()
                if DATASET_WORD.match(after.strip()) or DATASET_WORD.search(after):
                    continue
                if tok.lower() in DATASET_BAD or tok.lower() in {"covid", "sars"}:
                    continue
                rec = freq.setdefault(tok, [])
                rec.append((pid, section, sent, strength, cs + m.start(), cs + m.end()))
    for tok, mentions in freq.items():
        sections = [m[1].lower() for m in mentions]
        in_methods = sum(1 for s_ in sections if "method" in s_ or "material" in s_)
        if len(mentions) >= 2 and (in_methods >= 1 or len(mentions) >= 3):
            best = mentions[0]
            for m in mentions:
                if m[3] == "method":
                    best = m
                    break
            pid, section, sent, strength, st, en = best
            add = cands.get(("method", norm_key(tok)))
            if add is None:
                add = Cand(tok, "method")
                cands[("method", norm_key(tok))] = add
            add.mention(pid, section, sent, strength, "frequent", st, en)


def _sentence_cands(sent, pid, section, strength, surnames, cands, text, base):
    def add(label, ntype, long="", alias="", cue="cued", start=0, end=0, value=""):
        label = fold(label)
        key = (ntype, norm_key(alias or label))
        c = cands.get(key)
        if c is None:
            c = Cand(label, ntype, long=long, alias=alias)
            cands[key] = c
        c.mention(pid, section, sent, strength, cue, base + start, base + end, value)

    # 1) parenthetical definitions: the only source of trusted aliases
    for m in DEF_PATTERN.finditer(sent):
        long, acr = fold(m.group("long")), clean(m.group("acr"))
        if not ok_name(long, surnames) or len(acr) < 2:
            continue
        t = classify_definition(long)
        if t == "metric":
            add(acr, "metric", long=long, alias=acr, cue="definition",
                start=m.start("acr"), end=m.end("acr"))
        elif t == "dataset":
            add(long, "dataset", long=long, alias=acr, cue="definition",
                start=m.start("long"), end=m.end("long"))
        elif t == "method":
            add(long, "method", long=long, alias=acr, cue="definition",
                start=m.start("long"), end=m.end("long"))

    # 2) "the X method / package / pipeline" (a parenthetical citation may sit in between)
    for m in re.finditer(
        r"\b(?:the|a|an)?\s*([A-Z][A-Za-z0-9\-]*(?:\s+(?:[A-Z][A-Za-z0-9\-]*|of|for|and)){0,3})"
        r"\s*(?:\([^)]{0,70}\))?\s*"
        r"(?:method|algorithm|package|pipeline|framework|tool|software|library|program)\b",
        sent,
    ):
        name = fold(m.group(1))
        name = re.sub(r"\s+(?:of|for|and)$", "", name)
        name = re.sub(r"\s+[A-Z]$", "", name)   # "Seurat R" -> "Seurat"
        name = name.rstrip("-").strip()
        if ok_name(name, surnames) and not METRIC_DEF_WORD.search(name):
            add(name, "method", cue="appositive", start=m.start(1), end=m.end(1))

    # 3) "we used / using / based on / compared with X" — case sensitive on purpose:
    #    a sentence-initial capital is not evidence that a word names a tool.
    for m in re.finditer(
        r"\b(?:using|use|used|uses|apply|applies|applied|employ(?:s|ed)?|adopt(?:s|ed)?|"
        r"implement(?:s|ed)?|based on|via|such as|including|e\.g\.,?|"
        r"compared (?:with|to)|versus|vs\.?)\s+"
        r"([A-Z][A-Za-z0-9\-]*(?:\s*(?:,|/|and)\s*[A-Z][A-Za-z0-9\-]*){0,1})",
        sent,
    ):
        chunk = m.group(1)
        for tok in re.split(r"\s*(?:,|/|and)\s*", chunk):
            tok = fold(tok)
            if not ok_name(tok, surnames):
                continue
            window = sent[max(0, m.start() - 45):m.end() + 45]
            if shape_strong(tok) or METHOD_WORD.search(window):
                add(tok, "method", cue="cued", start=m.start(1), end=m.end(1))

    # 4) "X integration / correction / imputation" for camel-case tools
    for m in re.finditer(
        r"\b([A-Za-z][A-Za-z0-9\-]{2,20})\s+(?:integration|correction|removal|imputation|deconvolution)\b",
        sent,
    ):
        tok = m.group(1)
        if shape_strong(tok) and ok_name(tok, surnames):
            add(tok, "method", cue="strong", start=m.start(1), end=m.end(1))

    # 5) datasets: "X dataset" (capitalised or lower-case after 'the')
    for m in re.finditer(
        r"\b(?:the\s+)?([A-Z][a-z]+\s+[a-z][a-z\-]{3,}(?:\s+[a-z][a-z\-]{3,})?)\s+"
        r"(?:dataset|datasets|data set|data sets|cohort|benchmark|atlas)\b", sent
    ):
        name = fold(m.group(1))
        if name.lower() in DATASET_BAD:
            continue
        if ok_name(name, set()) and len(norm_key(name)) >= 5:
            add(name, "dataset", cue="dataset_word_weak", start=m.start(1), end=m.end(1))
    for m in re.finditer(
        r"\b(?:the\s+)?([A-Z][A-Za-z0-9\-]*(?:\s+[A-Z0-9][A-Za-z0-9\-]*){0,2})\s+"
        r"(?:dataset|datasets|data set|data sets|cohort|benchmark|corpus|atlas)\b", sent
    ):
        name = fold(m.group(1))
        if name.lower() in DATASET_BAD or name.lower() in BLOCK:
            continue
        if ok_name(name, set()) and len(norm_key(name)) >= 3:
            add(name, "dataset", cue="dataset_word", start=m.start(1), end=m.end(1))
    for m in re.finditer(
        r"\b[Tt]he\s+([a-z][a-z\-]+(?:\s+[a-z\-]+){0,2})\s+(?:dataset|data set|cohort)\b", sent
    ):
        name = fold(m.group(1))
        if name.lower() in DATASET_BAD or name.lower() in BLOCK:
            continue
        if ok_name(name, surnames) and len(norm_key(name)) >= 5:
            add(name.capitalize(), "dataset", cue="dataset_word_lower",
                start=m.start(1), end=m.end(1))

    # 6) metrics: an acronym only counts when a metric word sits in the same window
    #    AND a number is attached; otherwise it is a method/dataset/software acronym.
    for m in re.finditer(r"\b([A-Z]{2,6})\b", sent):
        tok = m.group(1)
        if tok.lower() in BLOCK or tok in surnames:
            continue
        window = sent[max(0, m.start() - 70):m.end() + 70]
        if not METRIC_CONTEXT.search(window):
            continue
        tail = sent[m.end():m.end() + 40]
        val = re.match(r"\s*(?:=|of|was|were|is|:|\()\s*(-?\d+(?:\.\d+)?)\s*(%|points)?", tail)
        if not val:
            continue
        add(tok, "metric", cue="acronym_value", start=m.start(1), end=m.end(1),
            value=val.group(1))

    # 7) tasks: only explicit "task of X" / "X task"
    for m in re.finditer(r"\btask of\s+([a-z][a-z\-]*(?:\s+[a-z\-]+){0,3})", sent):
        phrase = fold(m.group(1))
        if not (set(phrase.split()) & TASK_STOP):
            add(phrase, "task", cue="task_of", start=m.start(1), end=m.end(1))
    for m in re.finditer(r"\b([a-z][a-z\-]*(?:\s+[a-z\-]+){0,2})\s+task\b", sent):
        phrase = fold(m.group(1))
        if not (set(phrase.split()) & TASK_STOP) and len(phrase) > 7:
            add(phrase, "task", cue="task_word", start=m.start(1), end=m.end(1))


def _best_mention(mentions):
    order = {"direct": 0, "method": 1, "abstract": 2, "body": 3, "background": 4}
    return sorted(mentions, key=lambda m: (order.get(m["strength"], 9), m["pid"]))[0]


def _accept(c: Cand):
    n = len(c.mentions)
    cue = {m["cue"] for m in c.mentions}
    if c.type == "method":
        if "definition" in cue or "appositive" in cue:
            return True
        if "frequent" in cue:
            return True  # already gated by repeat-in-method-context in _collect
        if "strong" in cue or "cued" in cue:
            return n >= 1
        return n >= 2
    if c.type == "dataset":
        if "definition" in cue or "dataset_word" in cue or "dataset_word_lower" in cue:
            return True
        return n >= 2  # a bare "human pancreas" style phrase needs repetition
    if c.type == "metric":
        return ("definition" in cue) or n >= 2
    if c.type == "task":
        return n >= 1 and bool(cue & {"task_of", "task_word", "definition"})
    return False


def extract(graph, case, sources):
    studies = {}
    for s in sources:
        sid = s["source_id"]
        for p in s["paragraphs"]:
            graph.para_index[(sid, p["paragraph_id"])] = p["text"]
        head = s["paragraphs"][0]
        for p in s["paragraphs"]:
            if re.search(r"abstract", p["section"], re.I):
                head = p
                break
        spans = split_sentences(head["text"])
        qs, qe = L.clause_window(head["text"], spans[0][0], spans[0][1], limit=240)
        study_id = f"s:{slug(sid, 16)}"
        graph.node(study_id, "study", s["title"] or sid, sid, head["paragraph_id"],
                   head["text"][qs:qe], "metadata+abstract",
                   doi=s["doi"], year=s["year"], journal=s["journal"],
                   authors=L._norm_authors(s["authors"]))
        studies[sid] = study_id
        for a in L._norm_authors(s["authors"])[:12]:
            graph.node(f"a:{slug(a, 28)}", "author", a, sid, head["paragraph_id"],
                       head["text"][qs:qe], "metadata",
                       affiliation="author list of " + sid)

    for s in sources:
        extract_source(graph, s, studies[s["source_id"]])
    return studies


def extract_source(graph, s, study_id):
    sid = s["source_id"]
    cands = {}
    _collect(s, cands)

    committed = {}
    for key, c in sorted(cands.items()):
        if not _accept(c):
            continue
        m = _best_mention(c.mentions)
        text = graph.para_index[(sid, m["pid"])]
        a, b = L.clause_window(text, m["start"], m["end"] + 160, anchor=c.label, limit=260)
        if not (a <= m["start"] <= b):
            a, b = m["start"], min(len(text), m["start"] + 220)
        quote = text[a:b].strip()
        if c.type == "method":
            nid = f"m:{slug(c.label, 36)}"
            label = c.label
        elif c.type == "dataset":
            nid = f"d:{slug(sid, 10)}:{slug(c.label, 26)}"
            label = c.label
        elif c.type == "metric":
            nid = f"k:{slug(c.label, 24)}"
            label = c.label
        else:
            nid = f"t:{slug(c.label, 32)}"
            label = c.label
        if not _label_ok(label, c.type):
            continue
        graph.node(nid, c.type, label, sid, m["pid"], quote, _strength_label(m["strength"]),
                   section=m["section"],
                   mention_count=len(c.mentions))
        if c.type == "metric" and c.long:
            graph.nodes[nid]["aliases"].append(c.long)
            graph.alignments.append({
                "alias": c.long, "canonical_id": nid,
                "basis": f"expansion defined in {sid}/{m['pid']}",
                "action": "merge_alias_expansion", "source_id": sid,
                "paragraph_id": m["pid"],
            })
        elif c.type == "method" and c.alias:
            graph.nodes[nid]["aliases"].append(c.alias)
            graph.alignments.append({
                "alias": c.alias, "canonical_id": nid,
                "basis": f"parenthetical definition in {sid}/{m['pid']}: {c.alias} = {c.label}",
                "action": "merge_within_source", "source_id": sid,
                "paragraph_id": m["pid"],
            })
        committed[nid] = (c, m)

    # one surface form may only be one type in this source; resolve collisions by
    # evidence kind (an explicit definition wins), then by a fixed type priority.
    by_key = {}
    for nid, (c, m) in committed.items():
        by_key.setdefault(norm_key(graph.nodes[nid]["label"]), []).append((nid, c, m))
    priority = {"dataset": 4, "metric": 3, "method": 2, "task": 1}
    for key, items in by_key.items():
        if len(items) < 2:
            continue
        items.sort(key=lambda it: (
            "definition" not in {x["cue"] for x in it[1].mentions},
            -priority.get(it[1].type, 0),
        ))
        keep = items[0][0]
        for nid, c, m in items[1:]:
            del graph.nodes[nid]
            del committed[nid]
            graph.qc["notes"].append(
                f"type collision on '{key}': kept {graph.nodes[keep]['type']} node {keep}, "
                f"dropped {c.type} candidate {nid} in {sid}"
            )

    # ---- relations, built only from committed nodes' own mentions
    for nid, (c, best) in committed.items():
        if c.type == "method":
            used = 0
            for m in sorted(c.mentions, key=lambda x: (x["strength"] != "method", x["strength"] != "direct")):
                rel = _method_relation(m)
                if not rel:
                    continue
                if rel == "uses" and used >= 2:
                    continue
                a, b = L.clause_window(graph.para_index[(sid, m["pid"])], m["start"], m["end"] + 160,
                                       anchor=c.label, limit=240)
                quote = graph.para_index[(sid, m["pid"])][a:b].strip()
                graph.edge(study_id, nid, rel, "study->method", L._condition(m["sent"]),
                           sid, m["pid"], quote, _strength_label(m["strength"]),
                           section=m["section"])
                used += rel == "uses"
        elif c.type == "dataset":
            m = best
            a, b = L.clause_window(graph.para_index[(sid, m["pid"])], m["start"], m["end"] + 160,
                                   anchor=c.label, limit=240)
            quote = graph.para_index[(sid, m["pid"])][a:b].strip()
            graph.edge(study_id, nid, "evaluates_on", "study->dataset",
                       L._condition(m["sent"]), sid, m["pid"], quote,
                       _strength_label(m["strength"]), section=m["section"])
        elif c.type == "metric":
            done = 0
            for m in c.mentions:
                if m["strength"] in ("background",) or done >= 2:
                    continue
                value = m["value"]
                a, b = L.clause_window(graph.para_index[(sid, m["pid"])], m["start"],
                                       m["end"] + 160, anchor=c.label, limit=240)
                quote = graph.para_index[(sid, m["pid"])][a:b].strip()
                graph.edge(study_id, nid, "reports", "study->metric", L._condition(m["sent"]),
                           sid, m["pid"], quote, _strength_label(m["strength"]),
                           section=m["section"], value=value,
                           value_text=(m["sent"].strip()[:200] if value else ""))
                done += 1
        elif c.type == "task":
            m = best
            a, b = L.clause_window(graph.para_index[(sid, m["pid"])], m["start"], m["end"] + 120,
                                   anchor=c.label, limit=220)
            quote = graph.para_index[(sid, m["pid"])][a:b].strip()
            graph.edge(study_id, nid, "has_task", "study->task", L._condition(m["sent"]),
                       sid, m["pid"], quote, _strength_label(m["strength"]),
                       section=m["section"])

    # ---- explicit direction only: one method named before the cue, another after
    methods = [(nid, graph.nodes[nid]["label"]) for nid in committed
               if graph.nodes[nid]["type"] == "method"]
    for (a_nid, a_lab), (b_nid, b_lab) in _ordered_pairs(methods):
        if a_nid == b_nid or len(a_lab) < 3 or len(b_lab) < 3:
            continue
        pat = re.compile(
            r"\b" + re.escape(a_lab) + r"\b[^.;]{0,60}?" + OUTPERFORM.pattern +
            r"[^.;]{0,30}?\b" + re.escape(b_lab) + r"\b", re.I
        )
        for p in s["paragraphs"]:
            if not OUTPERFORM.search(p["text"]):
                continue
            m = pat.search(p["text"])
            if not m:
                continue
            sent_s, sent_e = _sentence_around(p["text"], m.start(), m.end())
            a, b = L.clause_window(p["text"], sent_s, sent_e, anchor=a_lab, limit=280)
            graph.edge(a_nid, b_nid, "outperforms", "method->method",
                       L._condition(p["text"][sent_s:sent_e]), sid, p["paragraph_id"],
                       p["text"][a:b].strip(),
                       _strength_label(section_strength(p["section"])),
                       section=p["section"])
            break

    # claims (bounded): first-person findings in abstract / results / discussion
    claims = 0
    for p in s["paragraphs"]:
        if claims >= 6:
            break
        st = section_strength(p["section"])
        if st not in ("direct", "abstract"):
            continue
        for (cs, ce) in split_sentences(p["text"]):
            sent = p["text"][cs:ce]
            if not re.search(r"\b(?:we (?:show|find|found|demonstrate|observe|report|"
                             r"propose|introduce|conclude)|our (?:results|method|approach|"
                             r"analysis) (?:show|demonstrate|outperform|achiev|indicat))",
                             sent, re.I):
                continue
            label = L._claim_label(sent)
            if len(label) < 40:
                continue
            cid = f"c:{slug(sid, 10)}:{slug(label, 34)}"
            a, b = L.clause_window(p["text"], cs, ce, anchor=label[:40], limit=260)
            quote = p["text"][a:b].strip()
            graph.node(cid, "claim", label, sid, p["paragraph_id"], quote, "author_claim",
                       section=p["section"], claim_kind="finding")
            graph.edge(study_id, cid, "supports", "study->claim", L._condition(sent),
                       sid, p["paragraph_id"], quote, "author_claim", section=p["section"])
            claims += 1
            break

    # author groups cited in text (bounded, only when a method cue sits nearby)
    seen = set()
    for p in s["paragraphs"]:
        for m in re.finditer(r"\b([A-Z][A-Za-z\-]{2,20})\s+et al\.", p["text"]):
            name = m.group(1) + " et al."
            if norm_key(name) in seen:
                continue
            seen.add(norm_key(name))
            aid = f"a:{slug(name, 26)}"
            a, b = max(0, m.start() - 60), min(len(p["text"]), m.end() + 60)
            graph.node(aid, "author", name, sid, p["paragraph_id"],
                       p["text"][a:b].strip(), "citation_marker", role="cited_group")


def _all_text(s):
    return "\n".join(p["text"] for p in s["paragraphs"])


def _label_ok(label, ntype):
    l = fold(label)
    if len(l) < 2 or len(l) > 44:
        return False
    if l[-1] in "-./,;:":
        return False
    if l.lower() in BLOCK:
        return False
    if re.match(r"^[a-z]", l) and not STRONG.match(l):
        return False
    if ntype in ("method", "dataset", "task") and re.search(
        r"\b(?:for|and|the|of|with|to|by|in|on)\b", l, re.I
    ):
        return False
    if ntype == "dataset" and l.lower() in DATASET_BAD:
        return False
    return True


def _ordered_pairs(methods):
    """All ordered pairs of method nodes, longest labels first (most specific)."""
    ranked = sorted(methods, key=lambda kv: -len(kv[1]))
    for i, a in enumerate(ranked):
        for b in ranked:
            if a[0] != b[0]:
                yield a, b


def _sentence_around(text, start, end):
    lo = max(text.rfind(". ", 0, start), text.rfind("\n", 0, start))
    hi = text.find(". ", end)
    lo = 0 if lo < 0 else lo + 1
    hi = len(text) if hi < 0 else hi + 1
    return lo, hi


def _strength_label(strength):
    return {
        "direct": "author_claim_direct",
        "method": "methods_section",
        "abstract": "author_claim_abstract",
        "background": "background_mention",
        "body": "narrative_mention",
    }.get(strength, strength)


def _method_relation(m):
    sent, sec = m["sent"], (m["section"] or "").lower()
    strength = m["strength"]
    if COMPARE_WORD.search(sent) and not re.search(r"\bwe (?:use|used|apply|applied)\b", sent, re.I):
        return "compares_with"
    if USE_WORD.search(sent) and (FIRST_PERSON.search(sent) or "method" in sec or "material" in sec):
        return "uses"
    if "method" in sec or "material" in sec:
        return "uses"
    if strength in ("background",) or (CITATION.search(sent) and not FIRST_PERSON.search(sent)):
        return "cites_as_background"
    if m["cue"] == "definition" and strength in ("abstract", "direct"):
        return "uses"
    return None

