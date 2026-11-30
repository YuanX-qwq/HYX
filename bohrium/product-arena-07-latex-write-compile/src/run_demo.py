#!/usr/bin/env python3
"""Reproduce the bundled demo run end to end.

Copies nothing itself: latexkit already works on a copy. This wrapper only
drives the CLI with the bundled example case, writes execution/results/demo/,
and mirrors the build summary into execution/run.log so the run can be audited
line by line.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
CASE = SKILL / "examples" / "demo" / "case.json"
OUT = SKILL / "execution" / "results" / "demo"
LOG = SKILL / "execution" / "run.log"


def main() -> int:
    t0 = datetime.now(timezone.utc)
    r = subprocess.run([sys.executable, str(SKILL / "scripts" / "latexkit.py"),
                        "run", "--case", str(CASE), "--out", str(OUT)],
                       cwd=str(SKILL / "examples" / "demo"),
                       capture_output=True, text=True, timeout=900)
    res = json.loads((OUT / "result.json").read_text(encoding="utf-8"))
    build = res["results"]["build"]
    LOG.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# latex-write-compile demo run  {t0.isoformat(timespec='seconds')}",
        f"$ python3 scripts/latexkit.py run --case examples/demo/case.json --out execution/results/demo",
        f"exit={r.returncode} status={res['status']} pages={build['pages']} passes={build['passes']}",
        build.get("logs", ""),
        f"errors={len(build['errors'])} overfull={len(build.get('overfull', []))}",
        f"artifacts: {', '.join(a['path'] for a in res['artifacts'])}",
    ]
    LOG.write_text("\n".join(x for x in lines if x) + "\n", encoding="utf-8")
    for d in (SKILL / "examples" / "demo").glob("work-build*"):
        shutil.rmtree(d, ignore_errors=True)
    print(json.dumps({"status": res["status"], "pages": build["pages"],
                      "passes": build["passes"], "out": str(OUT)}, ensure_ascii=False))
    return 0 if res["status"] == "success" else 1


if __name__ == "__main__":
    sys.exit(main())
