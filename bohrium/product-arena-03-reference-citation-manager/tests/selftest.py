#!/usr/bin/env python3
"""Self-test for reference-citation-manager. Runs the bundled demo and asserts
the contract invariants. Exit code 0 = all checks pass."""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
OUT = ROOT / "examples" / "demo" / "out"


def check(cond, msg, failures):
    if not cond:
        failures.append(msg)


def main() -> int:
    subprocess.run(
        [PY, str(ROOT / "scripts" / "refcite.py"), "run",
         "--case", "case.json", "--out", "out"],
        cwd=ROOT / "examples" / "demo", check=True,
    )
    r = json.loads((OUT / "result.json").read_text(encoding="utf-8"))
    ms = (OUT / "manuscript_revised.md").read_text(encoding="utf-8")
    refs = (OUT / "references.md").read_text(encoding="utf-8")
    res = r["results"]
    counts = r["metadata"]["counts"]
    failures: list[str] = []

    # 1. numbering continuity and citation resolution
    numbers = [x["number"] for x in res["renumbering"]["numbered"]]
    check(numbers == list(range(1, len(numbers) + 1)),
          f"numbering not 1..N: {numbers}", failures)
    for c in res["citations"]:
        check(bool(c["numbers"]), f"citation lost its number: {c['claim_span'][:40]}", failures)
        check(all(n in numbers for n in c["numbers"]),
              f"citation points outside the list: {c}", failures)

    # 2. markers not inside a word, not stranded at paragraph end
    dangling_nums = set(counts["dangling_numbers"])
    for m in re.finditer(r"[\u4e00-\u9fff](\[\d[\d,\-]*\])[\u4e00-\u9fff]", ms):
        nums = {int(x) for x in re.findall(r"\d+", m.group(1))}
        if nums & dangling_nums:
            continue  # an out-of-range marker we deliberately kept and reported
        failures.append(f"marker glued between Chinese characters: {m.group(0)}")
    for c in res["citations"]:
        if c["placement"] == "after-cue-clause":
            num = c["numbers"][0]
            check(re.search(rf"\[{num}[\d,\-]*\][，。；,;]", ms) is not None,
                  f"marker [{num}] does not sit at a clause boundary", failures)
    check("。。" not in ms and "，。" not in ms, "duplicated punctuation in manuscript", failures)
    check("[@" not in ms, "unresolved [@key] marker left in manuscript", failures)

    # 3. rendering hygiene
    check("{" not in refs and "}" not in refs, "BibTeX braces leaked into the reference list",
          failures)
    check(not re.search(r"\[\w+\]//?\.", refs), "empty venue rendered for a conference paper",
          failures)
    listed = re.findall(r"^(\d+)\. ", refs, flags=re.M)
    check([int(x) for x in listed] == numbers, "reference list order != numbering table",
          failures)

    # 4. dedup accounting
    merged = sum(len(g["merged_keys"]) for g in res["dedup"])
    check(counts["records_in"] - merged == counts["records_out"],
          "records_in - merged != records_out", failures)
    check(all(g["basis"] for g in res["dedup"]), "merge without a stated basis", failures)
    check(any(x["basis"] == "R-TITLE-SAME-AUTHOR-DIFF" for x in res["refused_merges"]),
          "homonym pair was not refused", failures)

    # 5. honest status
    check(counts["metadata_errors"] > 0, "demo should expose at least one metadata error",
          failures)
    check(r["status"] == "partial", "status must drop to partial when errors exist", failures)
    check(12 in counts["dangling_numbers"], "out-of-range marker not reported", failures)
    check(any(u["claim"] == "marker [12]" for u in r["uncertainty"]),
          "out-of-range marker missing from uncertainty", failures)

    # 6. every claim/reference pair carries evidence
    check(all(a.get("evidence") for a in res["consistency_checks"]),
          "consistency row without evidence string", failures)

    if failures:
        print(f"FAIL ({len(failures)})")
        for f in failures:
            print(" -", f)
        return 1
    print("OK", json.dumps(counts, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
