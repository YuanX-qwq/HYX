#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Turn two publisher JATS XML files into a case input directory.

The official arena cases already ship paragraph ids. Publisher JATS from PMC does
*not* carry <p id="...">, so this helper derives a stable, documented id scheme
(``p0001``.. ordered by document order) and says so in the manifest. Anything
produced from a derived id is marked ``pid_scheme: "derived_sequential"`` so a
reviewer can never mistake it for an organiser-assigned JATS paragraph id.

Usage:
  python3 scripts/build_demo_corpus.py --primary a.xml --secondary b.xml \
      --out examples/demo/input --case-id DEMO-SC-BATCH --topic "..."
"""
import argparse
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

NS = {"j": "http://jats.nlm.nih.gov"}


def localname(tag):
    return tag.split("}")[-1]


def text_of(node):
    """Flatten a JATS node to plain text, keeping inline math readable."""
    parts = []

    def walk(n):
        tag = localname(n.tag)
        if tag in ("xref",):
            # keep citation markers out of the sentence text but do not lose words
            pass
        if tag in ("italic", "bold", "sup", "sub", "monospace", "styled-content"):
            inner = "".join(n.itertext())
            if tag == "sup":
                parts.append("^" + inner)
            elif tag == "sub":
                parts.append("_" + inner)
            else:
                parts.append(inner)
            return
        if n.text:
            parts.append(n.text)
        for c in n:
            walk(c)
            if c.tail:
                parts.append(c.tail)

    walk(node)
    s = "".join(parts)
    s = s.replace("\u00a0", " ")
    s = re.sub(r"[ \t]+", " ", s)
    return s.strip()


def front_meta(root):
    meta = {"doi": "", "title": "", "authors": [], "year": "", "journal": "", "license": ""}
    for el in root.iter():
        tag = localname(el.tag)
        if tag == "article-title" and not meta["title"]:
            meta["title"] = text_of(el)
        elif tag == "article-id" and el.get("pub-id-type") == "doi" and not meta["doi"]:
            meta["doi"] = (el.text or "").strip()
        elif tag == "license":
            txt = (el.get("xlink:href") or "").strip() if el.get("xlink:href") else ""
            lic = " ".join("".join(el.itertext()).split())
            meta["license"] = txt or lic[:120]
        elif tag == "journal-title" and not meta["journal"]:
            meta["journal"] = text_of(el)
        elif tag == "year" and not meta["year"]:
            meta["year"] = (el.text or "").strip()
    # author names, paired inside each <contrib>
    authors = []
    for contrib in root.iter():
        if localname(contrib.tag) != "contrib":
            continue
        sur = given = ""
        for el in contrib.iter():
            tag = localname(el.tag)
            if tag == "surname" and not sur:
                sur = " ".join((el.text or "").split())
            elif tag == "given-names" and not given:
                given = " ".join((el.text or "").split())
        if sur:
            authors.append((given + " " + sur).strip())
    if authors:
        meta["authors"] = authors
    return meta


def parse_jats(path):
    tree = ET.parse(path)
    root = tree.getroot()
    meta = front_meta(root)
    paras = []

    def add(section, text):
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) < 40:
            return
        paras.append({"section": section, "text": text})

    # abstract
    for ab in root.iter():
        if localname(ab.tag) == "abstract":
            title = ""
            for ch in ab:
                if localname(ch.tag) == "title":
                    title = text_of(ch)
            for p in ab.iter():
                if localname(p.tag) == "p":
                    add(title or "Abstract", text_of(p))
            break

    body = None
    for el in root:
        if localname(el.tag) == "body":
            body = el
            break
    if body is None:
        for el in root.iter():
            if localname(el.tag) == "body":
                body = el
                break

    order = []

    def walk_sec(node, prefix, depth):
        sec_title = ""
        for ch in node:
            if localname(ch.tag) == "title":
                sec_title = text_of(ch)
                break
        label = f"{prefix} {sec_title}".strip() if prefix else sec_title
        for ch in node:
            tag = localname(ch.tag)
            if tag == "title":
                continue
            if tag in ("sec",):
                walk_sec(ch, label, depth + 1)
            elif tag == "p":
                add(label or "Body", text_of(ch))
            elif tag in ("fig", "table-wrap"):
                cap = ""
                for sub in ch.iter():
                    if localname(sub.tag) == "caption":
                        cap = text_of(sub)
                        break
                if cap:
                    add(label or "Body", f"[{tag}] {cap}")

    idx = 0
    for ch in body:
        tag = localname(ch.tag)
        if tag == "sec":
            walk_sec(ch, str(idx + 1) if False else "", 0)
            idx += 1
        elif tag == "p":
            add("Body", text_of(ch))

    for i, p in enumerate(paras, 1):
        p["paragraph_id"] = f"p{i:04d}"
    out = {
        "paragraphs": paras,
        "pid_scheme": "derived_sequential",
        "pid_note": (
            "publisher JATS has no <p id>; ids assigned in document order by "
            "build_demo_corpus.py. Official arena cases ship organiser ids and are "
            "used verbatim."
        ),
    }
    out.update(meta)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--primary", required=True)
    ap.add_argument("--secondary", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--case-id", default="DEMO-CASE")
    ap.add_argument("--topic", default="")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    prim = parse_jats(args.primary)
    sec = parse_jats(args.secondary)

    def write_source(name, role, payload):
        payload = dict(payload)
        payload["source_id"] = f"paper-{role}"
        payload["role"] = role
        blob = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        payload["source_hash"] = hashlib.sha256(blob).hexdigest()
        (out / name).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return payload

    p = write_source("primary-material.json", "primary", prim)
    s = write_source("secondary-material.json", "secondary", sec)

    manifest = {
        "case_id": args.case_id,
        "topic": args.topic,
        "sources": [
            {
                "source_id": p["source_id"],
                "role": "primary",
                "doi": p["doi"],
                "title": p["title"],
                "authors": p["authors"],
                "year": p["year"],
                "journal": p["journal"],
                "license": p["license"],
                "source_hash": p["source_hash"],
                "paragraph_count": len(p["paragraphs"]),
                "file": "primary-material.json",
            },
            {
                "source_id": s["source_id"],
                "role": "secondary",
                "doi": s["doi"],
                "title": s["title"],
                "authors": s["authors"],
                "year": s["year"],
                "journal": s["journal"],
                "license": s["license"],
                "source_hash": s["source_hash"],
                "paragraph_count": len(s["paragraphs"]),
                "file": "secondary-material.json",
            },
        ],
        "pid_scheme": "derived_sequential",
        "root_source": p["source_id"],
        "note": "root DOI/title/authors belong to the primary source only",
    }
    (out / "corpus-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    index = {
        "sources": [
            {
                "source_id": x["source_id"],
                "role": x["role"],
                "paragraph_count": x["paragraph_count"],
                "file": x["file"],
            }
            for x in manifest["sources"]
        ],
        "total_paragraphs": sum(x["paragraph_count"] for x in manifest["sources"]),
    }
    (out / "material.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    case = {
        "case_id": args.case_id,
        "task_id": "product-arena-10-760d1a0b",
        "title": "阅读15｜文献知识图谱构建 (demo corpus)",
        "topic": args.topic,
        "input_dir": out.name,
        "primary": "primary-material.json",
        "secondary": "secondary-material.json",
        "manifest": "corpus-manifest.json",
    }
    (out.parent / "case.json").write_text(
        json.dumps(case, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(json.dumps({
        "case_id": args.case_id,
        "primary_paragraphs": len(p["paragraphs"]),
        "secondary_paragraphs": len(s["paragraphs"]),
        "primary_doi": p["doi"],
        "secondary_doi": s["doi"],
        "out": str(out),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
