#!/usr/bin/env python3
"""Property checks for latexkit: run the real pipeline on the bundled example
project (six deliberate faults) in a temporary directory and assert behaviour.

Exit code 0 = all checks passed. If no TeX engine is installed, the compile
checks are skipped and reported as such (never reported as passing).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
KIT = SKILL / "scripts" / "latexkit.py"
DEMO = SKILL / "examples" / "demo"
PY = sys.executable

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, ok, detail))
    print(("PASS " if ok else "FAIL ") + name + (("  " + detail) if detail else ""))


def run_kit(*args: str, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run([PY, str(KIT), *args], cwd=str(cwd),
                          capture_output=True, text=True, timeout=300)


def main() -> int:
    engine = shutil.which("pdflatex")
    tmp = Path(tempfile.mkdtemp(prefix="latexkit-selftest-"))
    try:
        proj = tmp / "draft"
        shutil.copytree(DEMO / "draft", proj)
        case = json.loads((DEMO / "case.json").read_text(encoding="utf-8"))
        case["project_root"] = "draft"
        (tmp / "case.json").write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")

        if not engine:
            check("engine available", False, "pdflatex not found: compile checks skipped")
            print("\n0 compile checks ran; install TeX Live to validate the pipeline")
            return 2

        r = run_kit("run", "--case", "case.json", "--out", "out", cwd=tmp)
        out = tmp / "out"
        result_path = out / "result.json"
        check("run exits 0", r.returncode == 0, (r.stdout + r.stderr)[-300:])
        check("result.json written", result_path.exists())
        if not result_path.exists():
            return 1
        res = json.loads(result_path.read_text(encoding="utf-8"))

        build = res["results"]["build"]
        check("build success", res["status"] == "success", f"status={res['status']}")
        check("no compile errors", len(build["errors"]) == 0, f"{len(build['errors'])} errors")
        check("pdf rendered", (out / "main.pdf").exists() and build["pages"] >= 1,
              f"pages={build.get('pages')}")
        check("preview rendered", (out / "preview-1.png").exists())

        final_tex = "\n".join(p.read_text(encoding="utf-8", errors="replace")
                              for p in (out / "project").rglob("*.tex"))
        check("no scaled tables", "\\resizebox" not in final_tex and "\\scalebox" not in final_tex)
        check("tablarx used for the wide table", "tabularx" in final_tex)
        check("packages added", "\\usepackage{booktabs}" in final_tex
              and "\\usepackage{amsmath}" in final_tex, "booktabs + amsmath")

        log = (out / "main.log").read_text(encoding="utf-8", errors="replace")
        import re as _re
        overfull_pt = [float(m) for m in _re.findall(r"Overfull \\hbox \(([\d.]+)pt too wide\)", log)]
        bad_overfull = [pt for pt in overfull_pt if pt > 5.0]
        check("no overfull boxes beyond tolerance", not bad_overfull,
              f"max={max(overfull_pt) if overfull_pt else 0}pt over {len(overfull_pt)} line(s)")
        check("no undefined refs/cites",
              "undefined" not in log.lower().replace("undefined control", ""),
              "log clean")

        for key in ("case_id", "task_id", "status", "results", "sources",
                    "uncertainty", "changes", "artifacts", "metadata"):
            check(f"contract field {key}", key in res)
        patches = json.loads((out / "patches.json").read_text(encoding="utf-8"))
        check("patches carry evidence",
              all(p.get("evidence") for p in patches["applied"]) and len(patches["applied"]) >= 3,
              f"{len(patches['applied'])} applied")

        # idempotence: repairing an already repaired tree must change nothing
        (tmp / "case2.json").write_text(json.dumps(
            {**case, "project_root": "out/project"}, ensure_ascii=False), encoding="utf-8")
        r2 = run_kit("run", "--case", "case2.json", "--out", "out2", cwd=tmp)
        res2 = json.loads((tmp / "out2" / "result.json").read_text(encoding="utf-8")) \
            if (tmp / "out2" / "result.json").exists() else {}
        p2 = json.loads((tmp / "out2" / "patches.json").read_text(encoding="utf-8")) \
            if (tmp / "out2" / "patches.json").exists() else {"applied": []}
        check("second run idempotent", res2.get("status") == "success" and not p2["applied"],
              f"status={res2.get('status')} patches={len(p2['applied'])}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    total = len(RESULTS)
    print(f"\n{passed}/{total} checks passed")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
