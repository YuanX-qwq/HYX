#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Self-test for the litkg-evidence skill. No network, no third-party packages.

Builds a two-paper synthetic corpus whose correct graph is known by construction,
runs the real pipeline on it, and asserts the properties the challenge grades:

  T1 every node and edge quote is a verbatim substring of its cited paragraph
  T2 a shared metric term is merged across papers and keeps both source locators
  T3 an identically named dataset is *not* merged, and the reason is recorded
  T4 stage-1 node ids survive the incremental update unchanged
  T5 at least three queries really executed and every row carries evidence
  T6 the run is deterministic (same ids and counts on a second run)

Usage: python3 tests/selftest.py [--keep]
Exit code 0 only when every check passes.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable

P1 = [
    ("p1", "Abstract", "We introduce FooCorr, a batch correction method for single-cell data. "
                        "On the PBMC dataset, FooCorr reached an adjusted Rand index (ARI) of 0.81, "
                        "and it outperformed Harmony on the same benchmark."),
    ("p2", "Methods", "We used Harmony to build the baseline embedding and ComBat to remove "
                       "linear batch shifts. The PBMC dataset contains 8098 cells from two donors."),
    ("p3", "Results", "FooCorr improved over ComBat in all simulated settings and preserved "
                       "cell-type separation."),
]

P2 = [
    ("p1", "Abstract", "We benchmark BarNet against Harmony on the PBMC dataset. "
                        "BarNet reached an adjusted Rand index (ARI) of 0.74 in our cohort."),
    ("p2", "Methods", "Harmony was applied to the principal components with default settings; "
                       "the PBMC dataset here comes from a different donor panel."),
]


def write_corpus(base: Path):
    inp = base / "input"
    inp.mkdir(parents=True)
    for name, sid, role, rows, doi, title in (
        ("primary-material.json", "paper-primary", "primary", P1, "10.0000/demo.1", "FooCorr: a demo method"),
        ("secondary-material.json", "paper-secondary", "secondary", P2, "10.0000/demo.2", "BarNet benchmark"),
    ):
        payload = {
            "source_id": sid, "doi": doi, "title": title,
            "authors": ["Ada Demo", "Bo Example"], "year": "2026",
            "license": "CC BY 4.0", "role": role, "pid_scheme": "provided",
            "paragraphs": [{"paragraph_id": p, "section": s, "text": t} for p, s, t in rows],
        }
        (inp / name).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    manifest = {"sources": [
        {"source_id": "paper-primary", "role": "primary", "doi": "10.0000/demo.1"},
        {"source_id": "paper-secondary", "role": "secondary", "doi": "10.0000/demo.2"},
    ]}
    (inp / "corpus-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (inp / "material.json").write_text(json.dumps({"sources": ["paper-primary", "paper-secondary"]}), encoding="utf-8")
    case = {"case_id": "SELFTEST-001", "task_id": "product-arena-10-760d1a0b",
            "input_dir": "input", "primary": "primary-material.json",
            "secondary": "secondary-material.json", "manifest": "corpus-manifest.json"}
    (base / "case.json").write_text(json.dumps(case, indent=2), encoding="utf-8")
    return base / "case.json"


def run(case: Path, out: Path):
    cmd = [PY, str(ROOT / "scripts" / "run_case.py"), "--case", str(case), "--out", str(out)]
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="litkg-selftest-"))
    checks = []

    def check(name, ok, detail=""):
        checks.append((name, bool(ok), detail))
        print(("PASS " if ok else "FAIL ") + name + ((" :: " + str(detail)) if detail and not ok else ""))

    try:
        case = write_corpus(tmp / "case")
        out1 = tmp / "out1"
        p = run(case, out1)
        if p.returncode not in (0, 1) or not (out1 / "result.json").exists():
            print(p.stdout)
            print(p.stderr)
            check("pipeline runs", False, "no result.json")
            return 1
        res = json.loads((out1 / "result.json").read_text(encoding="utf-8"))
        paras = {}
        for f in ("primary-material.json", "secondary-material.json"):
            doc = json.loads((tmp / "case" / "input" / f).read_text(encoding="utf-8"))
            for para in doc["paragraphs"]:
                paras[(doc["source_id"], para["paragraph_id"])] = para["text"]

        def squash(s):
            return "".join((s or "").split())

        bad = []
        for n in res["results"]["nodes"]:
            if squash(n["quote"]) not in squash(paras.get((n["source_id"], n["paragraph_id"]), "")):
                bad.append(("node", n["id"]))
        for e in res["results"]["edges"]:
            if squash(e["evidence"]) not in squash(paras.get((e["source_id"], e["paragraph_id"]), "")):
                bad.append(("edge", e["id"]))
        check("T1 quotes verbatim", not bad, bad[:5])

        ari = [n for n in res["results"]["nodes"] if n["type"] == "metric" and n["label"] == "ARI"]
        merged = len(ari) == 1
        if ari:
            edges = [e for e in res["results"]["edges"] if e["target"] == ari[0]["id"]]
            srcs = {e["source_id"] for e in edges}
            merged = merged and len(srcs) == 2
        check("T2 shared metric merged, both sources bound", merged,
              [(n["id"], n["source_id"]) for n in ari])

        ds = [n for n in res["results"]["nodes"] if n["type"] == "dataset" and "pbmc" in n["label"].lower()]
        same_name = [e for e in res["results"]["edges"] if e["relation"] == "same_name_as"]
        conflict = [c for c in res["results"]["conflicts"] if "pbmc" in c["topic"].lower()]
        check("T3 same-named dataset kept apart", len(ds) == 2 and same_name and conflict,
              {"datasets": [n["id"] for n in ds], "same_name_edges": len(same_name), "conflicts": len(conflict)})

        # incremental: rebuild primary only and compare ids
        case1 = json.loads(case.read_text(encoding="utf-8"))
        case1["secondary"] = ""
        case1["input_dir"] = "input"
        p1path = tmp / "case" / "case1.json"
        p1path.write_text(json.dumps(case1), encoding="utf-8")
        out2 = tmp / "out_stage1"
        p = run(p1path, out2)
        stage1 = json.loads((out2 / "result.json").read_text(encoding="utf-8"))
        ids1 = {n["id"] for n in stage1["results"]["nodes"]}
        ids2 = {n["id"] for n in res["results"]["nodes"]}
        check("T4 stage-1 ids preserved", ids1.issubset(ids2) and len(ids1) > 0,
              sorted(ids1 - ids2)[:5])

        qs = res["results"]["queries"]
        executed = [q for q in qs if q.get("executed")]
        with_rows = [q for q in executed if q["results"]]
        evidenced = [q for q in with_rows if q.get("evidence")]
        check("T5 >=3 executed queries with evidence", len(executed) >= 3 and len(with_rows) >= 3 and len(evidenced) >= 3,
              {"executed": len(executed), "with_rows": len(with_rows), "with_evidence": len(evidenced)})

        out3 = tmp / "out2"
        run(case, out3)
        r3 = json.loads((out3 / "result.json").read_text(encoding="utf-8"))
        same = ([n["id"] for n in res["results"]["nodes"]] == [n["id"] for n in r3["results"]["nodes"]]
                and [(e["source"], e["target"], e["relation"]) for e in res["results"]["edges"]]
                == [(e["source"], e["target"], e["relation"]) for e in r3["results"]["edges"]])
        check("T6 deterministic output", same)
    finally:
        if args.keep:
            print("kept:", tmp)
        else:
            shutil.rmtree(tmp, ignore_errors=True)

    failed = [c for c in checks if not c[1]]
    print(f"\n{len(checks) - len(failed)}/{len(checks)} checks passed")
    return 0 if not failed else 2


if __name__ == "__main__":
    sys.exit(main())
