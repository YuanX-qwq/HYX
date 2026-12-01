#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LaTeX compile-loop helper for the latex-writer-compiler skill.

Usage:
  python latex_compile_helper.py MAIN.tex [--out OUT.json] [--passes N]

Tries latexmk first, then falls back to pdflatex/xelatex + bibtex.
Extracts errors with file:line from the log and returns a machine-readable
summary so the agent can fix the root cause rather than the first message.
"""
import json
import os
import re
import shutil
import subprocess
import sys


def run(cmd, cwd):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=300)
        return p.returncode, p.stdout, p.stderr
    except FileNotFoundError:
        return None, "", f"command not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return None, "", "timeout"


def parse_log(log_text):
    errors = []
    warnings = []
    for line in (log_text or "").splitlines():
        if line.startswith("!"):
            errors.append(line.strip())
        m = re.match(r"^(?:l\.(\d+)\s+)(.*)$", line)
        if m and errors:
            errors[-1] = f"{errors[-1]} (line {m.group(1)}: {m.group(2).strip()})"
        if line.startswith("LaTeX Warning") or line.startswith("Overfull") or line.startswith("Underfull"):
            warnings.append(line.strip())
    return errors, warnings


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return
    main_tex = args[0]
    out = None
    passes = 2
    i = 1
    while i < len(args):
        if args[i] == "--out" and i + 1 < len(args):
            out = args[i + 1]; i += 2
        elif args[i] == "--passes" and i + 1 < len(args):
            passes = int(args[i + 1]); i += 2
        else:
            i += 1
    cwd = os.path.dirname(os.path.abspath(main_tex)) or "."
    base = os.path.splitext(os.path.basename(main_tex))[0]

    result = {"main_tex": main_tex, "success": False, "command": "", "passes": 0, "errors": [], "warnings": [], "pdf": ""}

    # Prefer latexmk
    if shutil.which("latexmk"):
        rc, so, se = run(["latexmk", "-pdf", "-interaction=nonstopmode", "-halt-on-error", base], cwd)
        result["command"] = f"latexmk -pdf -interaction=nonstopmode {base}"
        if rc == 0:
            result["success"] = True
            result["passes"] = passes
            pdf = os.path.join(cwd, base + ".pdf")
            if os.path.exists(pdf):
                result["pdf"] = pdf
            _emit(result, out)
            return
        log_text = ""
        for cand in [os.path.join(cwd, base + ".log")]:
            if os.path.exists(cand):
                log_text = open(cand, encoding="utf-8", errors="replace").read()
        errors, warnings = parse_log(log_text)
        result["errors"], result["warnings"] = errors, warnings
        _emit(result, out)
        return

    # Fallback: pdflatex/xelatex + bibtex loop
    engine = "xelatex" if shutil.which("xelatex") else "pdflatex" if shutil.which("pdflatex") else None
    if not engine:
        result["errors"] = ["no LaTeX engine found (latexmk/xelatex/pdflatex)"]
        _emit(result, out)
        return
    result["command"] = f"{engine} -interaction=nonstopmode {base}"
    log_text = ""
    for n in range(passes):
        rc, so, se = run([engine, "-interaction=nonstopmode", base], cwd)
        log_path = os.path.join(cwd, base + ".log")
        if os.path.exists(log_path):
            log_text = open(log_path, encoding="utf-8", errors="replace").read()
        if os.path.exists(os.path.join(cwd, base + ".aux")):
            run(["bibtex", base], cwd)
        if rc == 0 and "!" not in log_text:
            result["success"] = True
            result["passes"] = n + 1
            pdf = os.path.join(cwd, base + ".pdf")
            if os.path.exists(pdf):
                result["pdf"] = pdf
            break
    result["errors"], result["warnings"] = parse_log(log_text)
    _emit(result, out)


def _emit(result, out):
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if out:
        with open(out, "w", encoding="utf-8") as f:
            f.write(text)
    print(text)


if __name__ == "__main__":
    main()
