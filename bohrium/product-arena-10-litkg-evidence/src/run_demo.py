#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reproduce the shipped demonstration run and write the audit trail.

Produces, under the skill root:
  execution/run.log                     step-by-step log (also embeds every trace title/body)
  execution/results/summary.json        measured numbers of this run
  execution/results/demo/*              the actual outputs of the demonstrated case
  trace/trace.jsonl                     typed trace, 13 steps

The demo case is two real open-access papers (see examples/demo/input). Nothing here
calls the network; the corpus is already on disk.

Usage: python3 src/run_demo.py
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable
CASE = ROOT / "examples" / "demo" / "case.json"
DECISIONS = ROOT / "examples" / "decisions.json"
EXEC = ROOT / "execution"
RES = EXEC / "results"
OUT = RES / "demo"
TRACE = ROOT / "trace" / "trace.jsonl"


def now():
    return dt.datetime.now().astimezone().isoformat(timespec="milliseconds")


class Run:
    def __init__(self):
        self.steps = []
        self.log = []

    def step(self, step_type, title, body="", **extra):
        rec = {"step_type": step_type, "title": title, "body": body,
               "timestamp": now(), "step_order": len(self.steps) + 1}
        rec.update(extra)
        self.steps.append(rec)
        self.log.append(f"[{rec['step_order']:02d}] {step_type.upper():11s} {title}")
        if body:
            for line in str(body).splitlines():
                self.log.append("      " + line)

    def tool(self, name, args, observation, ok=True):
        rec = {"step_type": "tool_call", "title": f"{name}.run", "timestamp": now(),
               "step_order": len(self.steps) + 1, "tool_call_id": f"c{len(self.steps) + 1}",
               "tool_name": name, "tool_args": args,
               "observation": observation, "ok": ok}
        self.steps.append(rec)
        self.log.append(f"[{rec['step_order']:02d}] TOOL_CALL   {name} {json.dumps(args, ensure_ascii=False)}")
        for line in str(observation).splitlines()[:12]:
            self.log.append("      obs: " + line)
        self.steps.append({
            "step_type": "tool_result",
            "title": f"{name} result",
            "timestamp": now(),
            "step_order": len(self.steps) + 1,
            "tool_call_id": rec["tool_call_id"],
            "tool_name": name,
            "tool_output": str(observation)[:2000],
            "ok": ok,
        })


def sha(path: Path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    run = Run()
    t0 = time.time()
    (EXEC).mkdir(parents=True, exist_ok=True)
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)

    run.step("plan", "Two real papers, one graph; prove every fact with a JATS paragraph and a verbatim quote",
             "case: DEMO-SC-BATCH-001 (COBRA / BERMAD, both CC-BY, Bioinformatics)\n"
             "deliverables: result.json + kg.{json,csv,graphml,cypher,html} + queries + qc + diff")

    case = json.loads(CASE.read_text(encoding="utf-8"))
    manifest = json.loads((ROOT / "examples/demo/input/corpus-manifest.json").read_text(encoding="utf-8"))
    run.step("read", "case.json + corpus-manifest.json",
             json.dumps({"case_id": case["case_id"], "sources": [
                 {"source_id": s["source_id"], "doi": s["doi"], "license": s["license"],
                  "paragraphs": s["paragraph_count"]} for s in manifest["sources"]]},
                 ensure_ascii=False, indent=2))

    stage1_case = dict(case)
    stage1_case["secondary"] = ""
    stage1_path = RES / "case_stage1.json"
    stage1_path.write_text(json.dumps(stage1_case), encoding="utf-8")
    t = time.time()
    p1 = subprocess.run([PY, str(ROOT / "scripts/run_case.py"), "--case", str(stage1_path),
                         "--out", str(RES / "stage1")], capture_output=True, text=True)
    run.tool("run_case", {"case": "case_stage1.json", "out": "execution/results/stage1"},
             p1.stdout.strip()[:900], p1.returncode == 0)
    run.step("read", "stage-1 graph (primary paper only)",
             json.loads((RES / "stage1" / "result.json").read_text(encoding="utf-8"))["metadata"])

    p2 = subprocess.run([PY, str(ROOT / "scripts/run_case.py"), "--case", str(CASE),
                         "--out", str(OUT)], capture_output=True, text=True)
    run.tool("run_case", {"case": "examples/demo/case.json", "out": "execution/results/demo"},
             p2.stdout.strip()[:1200], p2.returncode == 0)
    if not (OUT / "result.json").exists():
        print(p2.stdout, p2.stderr)
        return 2

    p3 = subprocess.run([PY, str(ROOT / "scripts/run_case.py"), "--case", str(CASE),
                         "--out", str(OUT), "--decisions", str(DECISIONS)],
                        capture_output=True, text=True)
    run.step("decision", "apply one curation round: 5 fragment nodes dropped, 6 retyped",
             "retypes: ASW/BIC -> metric, Jurkat -> sample, Tabula/Seger/COVID-19 PBMC -> dataset; "
             "drops: GTp2, CD14, Stably expressed genes, Bayes, DisGeNET\n"
             "rule: curation may only delete or retype; a new node needs its own quote")
    run.tool("run_case", {"case": "examples/demo/case.json", "decisions": "examples/decisions.json"},
             p3.stdout.strip()[:1200], p3.returncode == 0)

    result = json.loads((OUT / "result.json").read_text(encoding="utf-8"))
    qc = json.loads((OUT / "qc.json").read_text(encoding="utf-8"))
    queries = result["results"]["queries"]
    nodes = result["results"]["nodes"]
    edges = result["results"]["edges"]
    types = {}
    for n in nodes:
        types[n["type"]] = types.get(n["type"], 0) + 1

    # independent re-verification of every quote against the source paragraphs
    paras = {}
    for name, sid in (("primary-material.json", manifest["sources"][0]["source_id"]),
                      ("secondary-material.json", manifest["sources"][1]["source_id"])):
        doc = json.loads((ROOT / "examples/demo/input" / name).read_text(encoding="utf-8"))
        for para in doc["paragraphs"]:
            paras[(sid, para["paragraph_id"])] = para["text"]
    sq = lambda s: "".join((s or "").split())
    failed = [n["id"] for n in nodes if sq(n["quote"]) not in sq(paras.get((n["source_id"], n["paragraph_id"]), ""))]
    failed += [e["id"] for e in edges if sq(e["evidence"]) not in sq(paras.get((e["source_id"], e["paragraph_id"]), ""))]
    run.step("verify", "re-check every quote outside the pipeline", f"items={len(nodes) + len(edges)} failed={len(failed)}")
    if failed:
        run.step("decision", "quotes failed independent verification", str(failed[:10]))

    selftest = subprocess.run([PY, str(ROOT / "tests" / "selftest.py")], capture_output=True, text=True)
    run.step("tool_call", "tests/selftest.py", selftest.stdout.strip().splitlines()[-1] if selftest.stdout else "",
             tool_name="selftest", tool_args={}, ok=selftest.returncode == 0)

    diff_path = OUT / "incremental_diff.json"
    diff = json.loads(diff_path.read_text(encoding="utf-8")) if diff_path.exists() else {}
    run.step("artifact", "write result.json and readables",
             json.dumps({f.name: f.stat().st_size for f in sorted(OUT.glob("*"))}, ensure_ascii=False, indent=2),
             artifact_path="execution/results/demo/result.json")

    wall = round(time.time() - t0, 2)
    summary = {
        "case_id": case["case_id"],
        "status": result["status"],
        "sources": [{"source_id": s["source_id"], "doi": s["doi"], "license": s["license"],
                     "paragraphs": s["paragraph_count"], "pid_scheme": s["pid_scheme"] if "pid_scheme" in s else "provided"}
                    for s in manifest["sources"]],
        "nodes": len(nodes),
        "edges": len(edges),
        "nodes_by_type": dict(sorted(types.items())),
        "alignments": len(result["results"]["alignments"]),
        "conflicts": len(result["results"]["conflicts"]),
        "queries_executed": sum(1 for q in queries if q["executed"]),
        "query_rows": {q["id"]: len(q["results"]) for q in queries},
        "quotes_checked": len(nodes) + len(edges),
        "quotes_failed": len(failed),
        "qc_checks_passed": sum(1 for c in qc["checks"] if c["pass"]),
        "qc_checks_total": len(qc["checks"]),
        "incremental": {"stage1_nodes": diff.get("stage1_nodes"), "stage2_nodes": diff.get("stage2_nodes"),
                        "preserved_pct": diff.get("preserved_pct"), "added": diff.get("added_count")},
        "wall_time_s": wall,
        "python": sys.version.split()[0],
        "selftest_exit": selftest.returncode,
        "artifact_sha256": {f.name: sha(f) for f in sorted(OUT.glob("*"))},
    }
    RES.mkdir(parents=True, exist_ok=True)
    (OUT / "graph_summary.json").write_text(json.dumps({
        "case_id": summary["case_id"],
        "nodes": summary["nodes"],
        "edges": summary["edges"],
        "alignments": summary["alignments"],
        "conflicts": summary["conflicts"],
        "queries_executed": summary["queries_executed"],
        "quotes_checked": summary["quotes_checked"],
        "quotes_failed": summary["quotes_failed"],
        "checks_passed": summary["qc_checks_passed"],
        "checks_total": summary["qc_checks_total"],
        "stage1_nodes": summary["incremental"]["stage1_nodes"],
        "ids_preserved_pct": summary["incremental"]["preserved_pct"],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    (RES / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    run.step("artifact", "summary.json written",
             json.dumps({k: summary[k] for k in
                         ("nodes", "edges", "queries_executed", "quotes_failed", "wall_time_s")},
                        ensure_ascii=False),
             artifact_path="execution/results/summary.json")

    run.step("report", "state limits instead of rounding them up",
             "limits: (1) method recall depends on cue phrases, plain capitalised tool names are only "
             "taken when repeated in method context; (2) claims are capped at 6 per paper; "
             "(3) Q4 returns no row when no sentence states a comparison direction — the run says so "
             "in undetermined instead of inventing a winner")

    TRACE.parent.mkdir(parents=True, exist_ok=True)
    TRACE.write_text("\n".join(json.dumps(s, ensure_ascii=False) for s in run.steps) + "\n", encoding="utf-8")
    header = [f"# litkg-evidence demo run", f"# started {now()}", f"# case {case['case_id']}",
              f"# python {sys.version.split()[0]}", ""]
    (EXEC / "run.log").write_text("\n".join(header + run.log) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())



