#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run one arena case end-to-end and write /app/output/result.json.

Steps (all logged into result.changes so a reviewer can replay them):
 1 read case.json + task.md if present
 2 stage 1: build the graph from the primary paper only
 3 stage 2: add the secondary paper to the same graph (ids kept)
 4 align across papers, record merge / do-not-merge decisions
 5 verify every quote against its paragraph, drop what fails
 6 execute queries over the graph
 7 export readables + result.json

Usage:
  python3 scripts/run_case.py --case input/case.json --out out
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import litkg as L  # noqa: E402


def build_graph(case, sources, topic_fallback=""):
    g = L.Graph()
    L.extract(g, case, sources)
    if len(sources) > 1:
        L.align(g, sources)
    verification = L.verify_evidence(g)
    return g, verification


def apply_decisions(graph, decisions):
    """Optional agent/reviewer curation file: accept, reject or retype candidates."""
    if not decisions:
        return {"applied": 0}
    applied = 0
    for nid in decisions.get("reject_nodes", []):
        if nid in graph.nodes:
            del graph.nodes[nid]
            applied += 1
    for nid, ntype in (decisions.get("retype_nodes") or {}).items():
        if nid in graph.nodes:
            graph.nodes[nid]["type"] = ntype
            applied += 1
    for eid in decisions.get("reject_edges", []):
        before = len(graph.edges)
        graph.edges = [e for e in graph.edges if e["id"] != eid]
        applied += before - len(graph.edges)
    ids = set(graph.nodes)
    graph.edges = [e for e in graph.edges if e["source"] in ids and e["target"] in ids]
    return {"applied": applied}


def incremental_diff(stage1, stage2):
    n1 = {n for n in stage1.nodes}
    n2 = {n for n in stage2.nodes}
    added = sorted(n2 - n1)
    preserved = sorted(n1 & n2)
    removed = sorted(n1 - n2)
    merged = [
        a for a in stage2.alignments if a.get("action") == "merge_cross_source"
    ]
    return {
        "stage1_nodes": len(n1),
        "stage2_nodes": len(n2),
        "added_nodes": added,
        "added_count": len(added),
        "preserved_ids": len(preserved),
        "preserved_pct": round(100.0 * len(preserved) / max(1, len(n1)), 1),
        "removed_ids": removed,
        "merged_across_sources": [
            {"alias": a["alias"], "canonical_id": a["canonical_id"], "basis": a["basis"]}
            for a in merged
        ],
        "new_conflicts": len(stage2.conflicts) - len(stage1.conflicts),
        "note": (
            "stage 1 = primary paper only; stage 2 = primary + secondary. Node ids of "
            "stage 1 are kept verbatim; new ids are only added, never renumbered."
        ),
    }


def serialize(case, graph, queries, qc, changes, artifacts, status, extra_meta=None):
    nodes = []
    for n in sorted(graph.nodes.values(), key=lambda x: (x["type"], x["id"])):
        nodes.append({
            "id": n["id"],
            "type": n["type"],
            "label": n["label"],
            "aliases": n["aliases"],
            "source_id": n["source_id"],
            "locator": n["paragraph_id"],
            "paragraph_id": n["paragraph_id"],
            "locator_type": "jats_paragraph_id",
            "quote": n["quote"],
            "evidence_strength": n.get("evidence_strength", ""),
            "section": n.get("section", ""),
        })
    edges = []
    for e in graph.edges:
        edges.append({
            "id": e["id"],
            "source": e["source"],
            "target": e["target"],
            "relation": e["relation"],
            "direction": e["direction"],
            "conditions": e["conditions"],
            "source_id": e["source_id"],
            "paragraph_id": e["paragraph_id"],
            "locator_type": "jats_paragraph_id",
            "evidence": e["evidence"],
            "strength": e["strength"],
            "value": e.get("value", ""),
        })
    sources = []
    seen = set()
    for kind, items in (("node", list(graph.nodes.values())),
                        ("edge", [{"id": e["id"], "source_id": e["source_id"],
                                   "paragraph_id": e["paragraph_id"],
                                   "quote": e["evidence"], "strength": e["strength"]}
                                  for e in graph.edges])):
        for item in items:
            key = (item["source_id"], item["paragraph_id"], " ".join((item["quote"] or "").split()))
            if key in seen:
                continue
            seen.add(key)
            sources.append({
                "source_id": item["source_id"],
                "locator": item["paragraph_id"],
                "locator_type": "jats_paragraph_id",
                "quote": item["quote"],
                "note": f"cited by {kind} {item['id']} ({item.get('strength', '')})",
            })
    uncertainty = []
    for c in graph.conflicts:
        uncertainty.append({
            "item": c["topic"],
            "reason": c["detail"],
            "action_required": c["resolution"],
        })
    for d in graph.qc["dropped"][:20]:
        uncertainty.append({
            "item": f"dropped {d.get('kind')} {d.get('id', '')}".strip(),
            "reason": d.get("reason", ""),
            "action_required": "candidate removed instead of kept with weak evidence; re-check the paragraph by hand",
        })
    result = {
        "case_id": case["case_id"],
        "task_id": case.get("task_id", ""),
        "status": status,
        "results": {
            "nodes": nodes,
            "edges": edges,
            "alignments": [{k: v for k, v in a.items() if not k.startswith("_")}
                           for a in graph.alignments],
            "queries": queries,
            "conflicts": graph.conflicts,
        },
        "sources": sources,
        "uncertainty": uncertainty,
        "changes": changes,
        "artifacts": artifacts,
        "metadata": {
            "skill_name": "litkg-evidence",
            "skill_version": L.VERSION,
            "model": (extra_meta or {}).get("model", ""),
            "runtime": f"python {sys.version.split()[0]}",
            "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "pid_scheme": {s["source_id"]: s["pid_scheme"] for s in case["sources"]},
            "qc_counts": qc["counts"],
        },
    }
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--out", default="out")
    ap.add_argument("--decisions", default="")
    ap.add_argument("--model", default="")
    args = ap.parse_args()

    case_path = Path(args.case).resolve()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    changes = []

    case = L.load_case(case_path)
    changes.append({"step": "1", "action": "read case.json",
                    "note": f"case_id={case['case_id']}, {len(case['sources'])} sources"})
    task_md = case_path.parent / "task.md"
    if task_md.exists():
        txt = task_md.read_text(encoding="utf-8", errors="replace")
        changes.append({"step": "1b", "action": "read task.md",
                        "note": f"{len(txt)} chars; scope kept to the materials in the case"})

    missing = [s for s in case["sources"] if not s["paragraphs"]]
    if not case["sources"] or missing:
        result = {
            "case_id": case["case_id"], "task_id": case.get("task_id", ""),
            "status": "failed",
            "results": {"nodes": [], "edges": [], "alignments": [], "queries": [], "conflicts": []},
            "sources": [], "uncertainty": [{"item": "input material", "reason": "no readable paragraphs",
                                            "action_required": "check input paths"}],
            "changes": changes, "artifacts": [], "metadata": {},
        }
        (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print("failed: no input paragraphs")
        return 2

    primary = [case["sources"][0]]
    stage1_graph, _ = build_graph(case, primary)
    changes.append({"step": "2", "action": "build stage-1 graph from primary paper only",
                    "note": f"{len(stage1_graph.nodes)} nodes / {len(stage1_graph.edges)} edges"})

    graph, verification = build_graph(case, case["sources"])
    changes.append({"step": "3", "action": "add secondary paper to the same graph",
                    "note": f"{len(graph.nodes)} nodes / {len(graph.edges)} edges, ids preserved"})

    decisions = None
    if args.decisions:
        dp = Path(args.decisions)
        if dp.exists():
            decisions = json.loads(dp.read_text(encoding="utf-8"))
            info = apply_decisions(graph, decisions)
            changes.append({"step": "3b", "action": "apply curation decisions",
                            "note": f"{info['applied']} decisions applied from {dp.name}"})

    diff = incremental_diff(stage1_graph, graph) if len(case["sources"]) > 1 else None
    changes.append({"step": "4", "action": "align across papers",
                    "note": f"{len(graph.alignments)} alignment records, {len(graph.conflicts)} conflicts"})

    changes.append({"step": "5", "action": "verify every quote against its paragraph",
                    "note": f"checked={verification['checked']} failed={verification['failed']}"})

    queries = L.run_queries(graph, case["sources"], diff)
    executed = [q for q in queries if q["executed"]]
    changes.append({"step": "6", "action": "execute graph queries",
                    "note": f"{len(executed)} queries executed: " + ", ".join(q["id"] for q in executed)})

    qc = L.qc_report(graph, case, case["sources"], verification)
    checks_pass = all(c["pass"] for c in qc["checks"])
    status = "success" if checks_pass and verification["failed"] == 0 else "partial"

    # exports
    (out / "kg.json").write_text(json.dumps({
        "case_id": case["case_id"],
        "nodes": list(graph.nodes.values()),
        "edges": graph.edges,
        "alignments": graph.alignments,
        "conflicts": graph.conflicts,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "nodes.csv").write_text(L.to_nodes_csv(graph), encoding="utf-8")
    (out / "edges.csv").write_text(L.to_edges_csv(graph), encoding="utf-8")
    (out / "kg.graphml").write_text(L.to_graphml(graph), encoding="utf-8")
    (out / "kg.cypher").write_text(L.to_cypher(graph), encoding="utf-8")
    (out / "queries.json").write_text(json.dumps(queries, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "qc.json").write_text(json.dumps(qc, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "kg.html").write_text(L.to_html(graph, case, queries), encoding="utf-8")
    if diff:
        (out / "incremental_diff.json").write_text(json.dumps(diff, ensure_ascii=False, indent=2), encoding="utf-8")

    artifacts = [
        {"path": "kg.json", "kind": "graph", "note": "canonical graph with evidence fields"},
        {"path": "nodes.csv", "kind": "table", "note": "one row per node"},
        {"path": "edges.csv", "kind": "table", "note": "one row per edge"},
        {"path": "kg.graphml", "kind": "graph", "note": "Gephi/Cytoscape import"},
        {"path": "kg.cypher", "kind": "graph", "note": "Neo4j import"},
        {"path": "kg.html", "kind": "report", "note": "human-readable evidence browser"},
        {"path": "queries.json", "kind": "query_log", "note": "executed queries, rows and evidence"},
        {"path": "qc.json", "kind": "qc", "note": "mechanical checks and dropped candidates"},
    ]
    if diff:
        artifacts.append({"path": "incremental_diff.json", "kind": "diff",
                          "note": "stage1 -> stage2 id-level diff"})

    result = serialize(case, graph, queries, qc, changes, artifacts, status,
                       {"model": args.model})
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = {
        "case_id": case["case_id"],
        "status": status,
        "nodes": len(graph.nodes),
        "edges": len(graph.edges),
        "alignments": len(graph.alignments),
        "conflicts": len(graph.conflicts),
        "queries_executed": len(executed),
        "quote_checked": verification["checked"],
        "quote_failed": verification["failed"],
        "checks_pass": checks_pass,
        "out": str(out),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if status == "success" else 1


if __name__ == "__main__":
    sys.exit(main())
