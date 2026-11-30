#!/usr/bin/env python3
"""Self-test: reruns the bundled demo and asserts the nanopublication contract.

Checks are structural and evidential, not stylistic: every assertion must have a
subject, a relation, a quoted span that really appears in the source, a page, a
character span inside the source, a unique id, and an export row in both TriG
and CSV. Exit code 0 = all checks pass.
"""
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples" / "demo"
OUT = DEMO / "out"
PY = sys.executable


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def main() -> int:
    subprocess.run([PY, str(ROOT / "tools" / "nanopub.py"), "run", "--case",
                    "case.json", "--paper", "paper_excerpt.txt", "--out", "out"],
                   cwd=str(DEMO), check=True, capture_output=True)
    r = json.loads((OUT / "result.json").read_text(encoding="utf-8"))
    sys.path.insert(0, str(ROOT / "tools"))
    import nanopub  # noqa: E402
    pages = [{"page": 1, "text": (DEMO / "paper_excerpt.txt").read_text(encoding="utf-8")}]
    flow, _mapping, _ = nanopub.build_flow(pages)
    src = norm(flow)  # same de-hyphenation and ligature handling as the pipeline
    trig = (OUT / "nanopubs.trig").read_text(encoding="utf-8")
    failures = []
    ran = [0]

    def ck(cond, msg):
        ran[0] += 1
        if not cond:
            failures.append(msg)

    nps = r["results"]["nanopublications"]
    ck(r["status"] in {"success", "partial"}, f"status not usable: {r['status']}")
    ck(len(nps) >= 10, f"too few assertions for a 2-page excerpt: {len(nps)}")
    ids = [n["nanopub_id"] for n in nps]
    ck(len(ids) == len(set(ids)), "nanopublication ids are not unique")

    for n in nps:
        a, e, p = n["assertion"], n["evidence"], n["provenance"]
        ck(bool(a["subject"].strip()), f"empty subject: {a['text'][:50]}")
        ck(bool(a["predicate"]), f"empty predicate: {a['text'][:50]}")
        ck(bool(e["snippet"].strip()), f"empty evidence: {a['text'][:50]}")
        ck(norm(e["snippet"]) in src, f"evidence not found verbatim in source: {e['snippet'][:60]}")
        ck(isinstance(e["page"], int) and e["page"] >= 1, "evidence page missing")
        ck(len(e["char_span"]) == 2 and e["char_span"][1] > e["char_span"][0],
           "char span not ordered")
        ck(e["scope"] in {"sentence", "cross-sentence"}, "evidence scope not stated")
        ck(bool(p["sha256"]) and p["sha256"] in r["results"]["paper"]["sha256"],
           "provenance sha256 does not match the paper")
        ck(0.0 < n["confidence"]["score"] <= 0.90, "confidence out of range")
        ck(bool(n["confidence"]["basis"]), "confidence without a basis string")
        ck(isinstance(n["checks"], list) and n["checks"], "no quality checks recorded")
        ck(all(c.get("rule") for c in n["checks"]), "check without a rule id")
        ck(n["nanopub_id"].startswith("urn:nanopub:"), "id is not a urn:nanopub URI")
        ck(f"<{n['nanopub_id']}>" in trig, "nanopublication missing from TriG export")

    # TriG: three named graphs per nanopublication
    ck(trig.count("np:hasAssertion") == len(nps), "TriG assertion links count mismatch")
    ck(trig.count("np:hasProvenance") == len(nps), "TriG provenance links count mismatch")
    ck(trig.count("np:hasPublicationInfo") == len(nps), "TriG pubinfo links count mismatch")
    depth = 0
    bad = False
    for ch in re.sub(r'"(?:[^"\\]|\\.)*"', '""', trig):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                bad = True
    ck(depth == 0 and not bad, "TriG braces unbalanced outside string literals")

    with (OUT / "nanopublications.csv").open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    ck(len(rows) == len(nps), f"CSV rows {len(rows)} != assertions {len(nps)}")
    ck(all(row["evidence_snippet"] for row in rows), "CSV row without evidence")
    ck(all(row["nanopub_id"].startswith("urn:nanopub:") for row in rows), "CSV id malformed")

    counts = r["results"]["counts"]
    ck(counts["assertions"] == len(nps), "counts.assertions disagrees with the array")
    ck(counts["skipped_no_subject"] >= 0, "skipped counter missing")
    ck(bool(r["sources"]) and any(s["locator_type"] == "page+offset" for s in r["sources"]),
       "no page+offset source rows")
    ck(isinstance(r["uncertainty"], list), "uncertainty must be a list, even when empty")

    if failures:
        print(f"FAIL ({len(failures)} of {ran[0]})")
        for f in failures[:20]:
            print(" -", f)
        return 1
    print(json.dumps({"ok": True, "assertions": len(nps),
                      "with_high_check": counts["with_high_severity_check"],
                      "status": r["status"], "checks": ran[0]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

