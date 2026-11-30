#!/usr/bin/env python3
"""Entry wrapper: resolve case/manuscript/library paths, run the pipeline,
print a one-line summary and exit non-zero when the run failed outright."""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def pick(cands):
    for c in cands:
        if c and Path(c).exists():
            return Path(c)
    return None


def main() -> int:
    case_path = pick([os.environ.get("CASE_PATH"), "/input/case.json",
                      ROOT / "examples" / "demo" / "case.json"])
    out_dir = Path(os.environ.get("OUT_DIR") or ("/app/output" if Path("/app").exists()
                                                else ROOT / "examples" / "demo" / "out"))
    if case_path is None:
        print(json.dumps({"status": "failed", "reason": "case.json not found"}))
        return 2
    sys.path.insert(0, str(ROOT / "scripts"))
    import refcite  # noqa: E402

    case = json.loads(case_path.read_text(encoding="utf-8"))
    base = case_path.parent
    ms = pick([base / case["manuscript"]] if case.get("manuscript") else []) \
        or pick(sorted(base.glob("*.md")) + sorted(base.glob("*.tex")))
    lib = pick([base / case["library"]] if case.get("library") else []) \
        or pick(sorted(base.glob("*.bib")) + sorted(base.glob("*.ris")))
    if not ms or not lib:
        print(json.dumps({"status": "failed", "reason": "manuscript or library missing"}))
        return 2
    style = case.get("target_style") or "GB/T 7714-2015"
    res = refcite.pipeline(ms, lib, out_dir, case, style)
    print(json.dumps({"status": res["status"], "out": str(out_dir),
                      "counts": res["metadata"]["counts"]}, ensure_ascii=False))
    return 0 if res["status"] in {"success", "partial"} else 1


if __name__ == "__main__":
    sys.exit(main())
