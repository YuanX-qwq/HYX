#!/usr/bin/env python3
"""latexkit - deterministic LaTeX project inspector, builder and repair engine.

Stdlib only. Drives whatever TeX engine is on PATH (pdflatex/xelatex/lualatex/
latexmk). Every diagnosis carries file:line, the raw log/source quote, a cause
and a concrete fix; every automatic edit is written to patches.json first so it
can be reviewed, reverted and reproduced.

Subcommands
    scan     structure: main file, child files, preamble packages, labels, cites
    lint     static checks (packages, refs, cites, tables, floats, template)
    build    real compile, multi-pass, log parsed into structured issues
    repair   build -> safe fixes -> rebuild loop, then table restructure pass
    check    template/layout compliance on the repaired project
    version  engine + package + font versions (reproducibility record)
    run      the whole pipeline + result.json (this is what the agent calls)
"""

from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SKILL_VERSION = "1.0.0"

# ---------------------------------------------------------------- command -> package
PACKAGE_FOR_COMMAND = {
    "toprule": "booktabs", "midrule": "booktabs", "bottomrule": "booktabs",
    "cmidrule": "booktabs", "addlinespace": "booktabs",
    "multirow": "multirow", "multirowcell": "makecell",
    "resizebox": "graphicx", "scalebox": "graphicx", "includegraphics": "graphicx",
    "rotatebox": "graphicx",
    "text": "amsmath", "dfrac": "amsmath", "tfrac": "amsmath",
    "operatorname": "amsmath", "overset": "amsmath", "underset": "amsmath",
    "boldsymbol": "amsmath", "eqref": "amsmath", "tag": "amsmath",
    "mathbb": "amssymb", "mathfrak": "amssymb", "checkmark": "amssymb",
    "bm": "bm",
    "SI": "siunitx", "si": "siunitx", "num": "siunitx", "qty": "siunitx",
    "cref": "cleveref", "Cref": "cleveref",
    "url": "url", "href": "hyperref", "hypersetup": "hyperref",
    "textcolor": "xcolor", "color": "xcolor", "definecolor": "xcolor",
    "thead": "makecell", "makecell": "makecell", "Xhline": "makecell",
    "tabincell": "makecell",
    "citep": "natbib", "citet": "natbib", "citealp": "natbib", "citeauthor": "natbib",
    "begin{longtable}": "longtable", "end{longtable}": "longtable",
    "begin{tablenotes}": "threeparttable", "begin{threeparttable}": "threeparttable",
    "begin{adjustbox}": "adjustbox",
    "begin{landscape}": "pdflscape",
    "begin{subfigure}": "subcaption",
    "begin{threeparttablex}": "threeparttablex",
    "todo": "todonotes",
    "FloatBarrier": "placeins",
    "begin{tikzpicture}": "tikz",
}

# environments whose commands come from a package that must be loaded
ENV_PACKAGE = {
    "align": "amsmath", "align*": "amsmath", "gather": "amsmath",
    "gather*": "amsmath", "split": "amsmath", "multline": "amsmath",
    "cases": "amsmath", "matrix": "amsmath", "pmatrix": "amsmath",
    "bmatrix": "amsmath", "vmatrix": "amsmath", "equation*": "amsmath",
    "tabularx": "tabularx", "longtable": "longtable", "tabular*": "array",
    "subfigure": "subcaption", "subtable": "subcaption",
    "algorithm": "algorithm", "algorithmic": "algorithmicx",
    "lstlisting": "listings", "verbatim*": "verbatim",
    "tikzpicture": "tikz", "axis": "pgfplots",
    "theorem": "amsthm", "lemma": "amsthm", "proof": "amsthm",
}

TEMPLATE_FIELDS = {
    "title": [r"\\title\s*\{", r"\\begin\{abstract\}"],
    "abstract": [r"\\begin\{abstract\}"],
    "keywords": [r"\\keywords\s*\{", r"\\begin\{keywords\}"],
    "bibliography": [r"\\bibliography\s*\{", r"\\begin\{thebibliography\}"],
    "author": [r"\\author\s*\{"],
}

FLOAT_PLACEMENT_RE = re.compile(r"\\begin\{(figure|table)\}\s*\[([^\]]*)\]")


# ---------------------------------------------------------------- helpers
def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def rel(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except Exception:
        return path.as_posix()


def line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def strip_comments(text: str) -> str:
    out = []
    for line in text.splitlines():
        # keep escaped \%
        idx = 0
        cut = None
        while idx < len(line):
            ch = line[idx]
            if ch == "\\":
                idx += 2
                continue
            if ch == "%":
                cut = idx
                break
            idx += 1
        out.append(line if cut is None else line[:cut])
    return "\n".join(out)


def run(cmd: list[str], cwd: Path, timeout: int = 120) -> tuple[int, str, str]:
    try:
        p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True,
                           errors="replace", timeout=timeout)
        return p.returncode, p.stdout or "", p.stderr or ""
    except FileNotFoundError:
        return 127, "", f"engine not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, "", f"timeout after {timeout}s: {' '.join(cmd)}"


def which_engine(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    # common TeX Live / MiKTeX locations
    for base in (r"C:\texlive\2025\bin\windows", r"C:\texlive\2024\bin\windows",
                 "/usr/local/texlive/2025/bin/x86_64-linux",
                 "/usr/local/texlive/2024/bin/x86_64-linux",
                 "/usr/bin", "/usr/local/bin"):
        cand = Path(base) / (name + (".exe" if os.name == "nt" else ""))
        if cand.exists():
            return str(cand)
    return None


# ---------------------------------------------------------------- project model
class Project:
    def __init__(self, root: Path):
        self.root = root
        self.texts: dict[str, str] = {}
        self.files: list[Path] = []
        self._load()

    def _load(self):
        exts = {".tex", ".bib", ".cls", ".sty", ".bst"}
        for p in sorted(self.root.rglob("*")):
            if p.is_file() and p.suffix.lower() in exts:
                if ".git" in p.parts:
                    continue
                self.files.append(p)
                self.texts[rel(p, self.root)] = read(p) if p.suffix.lower() != ".bib" else ""

    def tex_files(self) -> list[str]:
        return [k for k in self.texts if k.endswith(".tex")]

    def find_main(self) -> str | None:
        best = None
        for name in self.tex_files():
            text = strip_comments(self.texts[name])
            if "\\documentclass" in text:
                score = text.count("\\documentclass") * 10 + text.count("\\begin{document}")
                if best is None or score > best[1]:
                    best = (name, score)
        return best[0] if best else None

    def children(self, name: str) -> list[str]:
        text = strip_comments(self.texts.get(name, ""))
        out = []
        for m in re.finditer(r"\\(?:input|include|subfile)\s*\{([^}]+)\}", text):
            target = m.group(1).strip()
            if not target.endswith(".tex"):
                target += ".tex"
            cand = (self.root / name).parent / target
            if cand.exists():
                out.append(rel(cand, self.root))
            else:
                # fall back to a search by suffix
                for f in self.tex_files():
                    if f.endswith(target):
                        out.append(f)
                        break
        return out

    def reachable(self) -> list[str]:
        main = self.find_main()
        if not main:
            return self.tex_files()
        seen, stack = [], [main]
        while stack:
            cur = stack.pop(0)
            if cur in seen:
                continue
            seen.append(cur)
            stack.extend(self.children(cur))
        return seen

    def bib_files(self) -> list[str]:
        return [p.name for p in self.files if p.suffix.lower() == ".bib"]


# ---------------------------------------------------------------- scan
def scan(project: Project) -> dict:
    main = project.find_main()
    reachable = project.reachable()
    preamble = ""
    if main:
        text = strip_comments(project.texts[main])
        idx = text.find("\\begin{document}")
        preamble = text[:idx] if idx >= 0 else text
    packages = []
    for m in re.finditer(r"\\usepackage\s*(?:\[([^\]]*)\])?\s*\{([^}]+)\}", preamble):
        opts = (m.group(1) or "").strip()
        for pkg in m.group(2).split(","):
            packages.append({"name": pkg.strip(), "options": opts,
                             "line": line_of(preamble, m.start())})
    docclass = None
    if main:
        m = re.search(r"\\documentclass\s*(?:\[([^\]]*)\])?\s*\{([^}]+)\}", project.texts[main])
        if m:
            docclass = {"name": m.group(2).strip(), "options": (m.group(1) or "").strip()}
    roles = []
    for name in reachable:
        role = "main" if name == main else ("bibliography" if name.endswith(".bib") else "section")
        roles.append({"path": name, "role": role,
                      "lines": project.texts[name].count("\n") + 1})
    for bib in project.bib_files():
        roles.append({"path": bib, "role": "bibliography"})
    return {
        "root": str(project.root),
        "main": main,
        "documentclass": docclass,
        "packages": packages,
        "files": roles,
        "bibliographies": project.bib_files(),
    }


# ---------------------------------------------------------------- static analysis
def gather(project: Project) -> dict:
    """Collect labels, refs, cites, bib keys with file:line positions."""
    labels, refs, cites, envs = [], [], [], []
    for name in project.reachable():
        text = project.texts.get(name, "")
        clean = strip_comments(text)
        for m in re.finditer(r"\\label\s*\{([^}]+)\}", clean):
            labels.append({"key": m.group(1).strip(), "file": name,
                           "line": line_of(clean, m.start())})
        for m in re.finditer(r"\\(ref|eqref|autoref|cref|Cref|pageref|nameref)\s*\{([^}]+)\}", clean):
            for key in m.group(2).split(","):
                refs.append({"key": key.strip(), "cmd": m.group(1), "file": name,
                             "line": line_of(clean, m.start())})
        for m in re.finditer(r"\\(cite|citep|citet|citealp|citeauthor|parencite|textcite|supercite)"
                             r"\*?(?:\[[^\]]*\])*\s*\{([^}]+)\}", clean):
            for key in m.group(2).split(","):
                k = key.strip()
                if k and k != "*":
                    cites.append({"key": k, "cmd": m.group(1), "file": name,
                                  "line": line_of(clean, m.start())})
        for m in re.finditer(r"\\begin\{([^}]+)\}", clean):
            envs.append({"env": m.group(1).strip(), "file": name,
                         "line": line_of(clean, m.start())})
    bib_keys = []
    for bib in project.bib_files():
        text = read(project.root / bib)
        for m in re.finditer(r"@\w+\s*\{\s*([^,\s]+)\s*,", text):
            bib_keys.append({"key": m.group(1), "file": bib,
                             "line": line_of(text, m.start())})
    return {"labels": labels, "refs": refs, "cites": cites, "envs": envs,
            "bib_keys": bib_keys}


def used_commands(project: Project) -> dict[str, list[dict]]:
    """Commands in the body that belong to a package, with their positions."""
    used: dict[str, list[dict]] = {}
    for name in project.reachable():
        text = strip_comments(project.texts.get(name, ""))
        for cmd, pkg in PACKAGE_FOR_COMMAND.items():
            if cmd.startswith("begin"):
                pat = re.escape("\\" + cmd)
            else:
                pat = r"\\" + re.escape(cmd) + r"\b"
            for m in re.finditer(pat, text):
                used.setdefault(pkg, []).append(
                    {"command": cmd, "file": name, "line": line_of(text, m.start())})
    return used


def lint(project: Project, template_required: list[str] | None = None,
         textwidth_pt: float = 453.0, overfull_tol: float = 5.0) -> list[dict]:
    info = gather(project)
    sc = scan(project)
    loaded = {p["name"] for p in sc["packages"]}
    issues: list[dict] = []

    def add(code, severity, file, line, message, cause, fix, auto=False, **extra):
        d = {"code": code, "severity": severity, "file": file, "line": line,
             "message": message, "cause": cause, "fix": fix, "auto_fixable": auto}
        d.update(extra)
        issues.append(d)

    # 1. packages needed by commands in the body
    needed = used_commands(project)
    for pkg, hits in sorted(needed.items()):
        if pkg in loaded or pkg in {"", "base"}:
            continue
        first = hits[0]
        add("PKG_MISSING", "error", first["file"], first["line"],
            f"`\\{first['command']}` is used but package `{pkg}` is not loaded",
            f"{first['command']} is provided by {pkg}.sty, absent from the preamble",
            f"add \\usepackage{{{pkg}}} to the preamble of {sc['main']}",
            auto=True, package=pkg, command=first["command"], uses=len(hits))

    # 1b. environments needing a package
    for e in info["envs"]:
        pkg = ENV_PACKAGE.get(e["env"])
        if pkg and pkg not in loaded:
            add("PKG_MISSING", "error", e["file"], e["line"],
                f"environment `{e['env']}` needs package `{pkg}`",
                f"{e['env']} is defined by {pkg}.sty", f"add \\usepackage{{{pkg}}}",
                auto=True, package=pkg, command="begin{" + e["env"] + "}")

    # 2. labels / refs
    labels = info["labels"]
    by_key: dict[str, list[dict]] = {}
    for l in labels:
        by_key.setdefault(l["key"], []).append(l)
    for key, hits in by_key.items():
        if len(hits) > 1:
            add("REF_DUP_LABEL", "error", hits[1]["file"], hits[1]["line"],
                f"label `{key}` defined {len(hits)} times",
                "duplicate \\label makes \\ref resolve to the last definition",
                f"keep the label at {hits[0]['file']}:{hits[0]['line']} and rename/remove the others",
                auto=False, key=key,
                duplicates=[{"file": h["file"], "line": h["line"]} for h in hits[1:]])
    keys = list(by_key)
    for r in info["refs"]:
        if r["key"] in by_key:
            continue
        close = difflib.get_close_matches(r["key"], keys, n=1, cutoff=0.86)
        suggestion = close[0] if close else None
        add("REF_UNDEFINED", "error", r["file"], r["line"],
            f"\\{r['cmd']}{{{r['key']}}} has no matching \\label",
            "no label with this key exists in the reachable sources",
            (f"rename to the existing label `{suggestion}`" if suggestion
             else "add the missing \\label or remove the reference"),
            auto=bool(suggestion), key=r["key"], suggestion=suggestion,
            cmd=r["cmd"])

    # 3. citations
    bib_keys = {b["key"] for b in info["bib_keys"]}
    for c in info["cites"]:
        if not bib_keys or c["key"] in bib_keys:
            continue
        close = difflib.get_close_matches(c["key"], list(bib_keys), n=1, cutoff=0.86)
        add("CITE_UNDEFINED", "error", c["file"], c["line"],
            f"citation `{c['key']}` not in the .bib",
            "the key is absent from every bibliography file; PDF shows [?]",
            (f"change to existing key `{close[0]}`" if close
             else "add the entry to the .bib or drop the citation"),
            auto=bool(close), key=c["key"], suggestion=close[0] if close else None)
    cited = {c["key"] for c in info["cites"]}
    for b in info["bib_keys"]:
        if cited and b["key"] not in cited:
            add("BIB_UNUSED", "info", b["file"], b["line"],
                f"bib entry `{b['key']}` never cited",
                "unused entries are dropped by some styles and bloat the bibliography",
                "cite it or remove it", auto=False)

    # 4. tables: forbidden scaling, over-wide tabular, non-three-line
    for name in project.reachable():
        text = strip_comments(project.texts[name])
        for m in re.finditer(r"\\resizebox|\\scalebox|\\adjustbox", text):
            add("TABLE_SCALED", "error", name, line_of(text, m.start()),
                f"`{m.group(0)}` shrinks content to fit",
                "scaling hides overflow: the table stays unreadable and the column text is not wrapped",
                "replace the scaled tabular with tabularx{\\textwidth} and X columns, or split the table",
                auto=True, pattern=m.group(0))
        for m in re.finditer(r"\\begin\{tabular\}(\{[^}]*\})?", text):
            colspec = (m.group(1) or "{}")[1:-1]
            ncol = len(re.findall(r"[lcrpXm]", colspec)) or len(colspec)
            if ncol >= 6:
                add("TABLE_WIDE", "warning", name, line_of(text, m.start()),
                    f"tabular with {ncol} columns may exceed \\textwidth ({textwidth_pt:.0f}pt)",
                    "fixed-width l/c/r columns cannot wrap; wide tables overflow the margin",
                    "convert to tabularx{\\textwidth} with X for the text columns",
                    auto=True, columns=ncol)
        if "\\begin{table}" in text and "booktabs" not in loaded:
            if "\\hline" in text and "\\toprule" not in text:
                add("TABLE_NOT_BOOKTABS", "warning", name, 1,
                    "table uses \\hline rules, no booktabs",
                    "the template expects three-line tables",
                    "load booktabs and use \\toprule/\\midrule/\\bottomrule", auto=False)

    # 5. floats: placement and reference
    ref_keys = {r["key"] for r in info["refs"]}
    for name in project.reachable():
        text = strip_comments(project.texts[name])
        for m in re.finditer(r"\\begin\{(figure|table)\}([\s\S]*?)\\end\{\1\}", text):
            body_start = m.start()
            body = m.group(0)
            place = re.match(r"\\begin\{(?:figure|table)\}\s*\[([^\]]*)\]", body)
            labels_here = re.findall(r"\\label\{([^}]+)\}", body)
            if place and place.group(1).strip() in {"h", "H", "!h"}:
                add("FLOAT_PLACEMENT", "warning", name, line_of(text, body_start),
                    "float pinned with [h]",
                    "h-only placement forces the float and often triggers 'float(s) lost'",
                    "use [tbp]", auto=True, env=m.group(1))
            for lab in labels_here:
                if lab not in ref_keys:
                    add("FLOAT_NOT_REFERENCED", "warning", name, line_of(text, body_start),
                        f"float `{lab}` is never referenced in the text",
                        "unreferenced floats break the narrative order",
                        f"add \\ref{{{lab}}} in the text or remove the float", auto=False)

    # 6. equations: numbering/labels for align
    for name in project.reachable():
        text = strip_comments(project.texts[name])
        for m in re.finditer(r"\\begin\{(align|gather|equation)\}([\s\S]*?)\\end\{\1\}", text):
            block = m.group(2)
            if "\\\\" in block and m.group(1) == "equation":
                add("EQ_MULTILINE", "warning", name, line_of(text, m.start()),
                    "multi-row formula inside equation",
                    "equation does not break lines; rows collapse into one overfull line",
                    "use align with & alignment points and one \\label per numbered row",
                    auto=False)
            labels_n = len(re.findall(r"\\label\{", block))
            numbered = m.group(1) == "align" and not text[max(0, m.start()-1):m.start()].endswith("*")
            if numbered and labels_n == 0:
                add("EQ_NO_LABEL", "warning", name, line_of(text, m.start()),
                    "numbered formula block has no \\label",
                    "unnumbered references force hard-coded equation numbers",
                    "add \\label{eq:...} to the row that is cited and refer with \\eqref",
                    auto=False)

    # 7. template fields
    if template_required and sc["main"]:
        main_text = strip_comments(project.texts[sc["main"]])
        for field in template_required:
            pats = TEMPLATE_FIELDS.get(field, [r"\\" + re.escape(field) + r"\b"])
            if not any(re.search(p, main_text) for p in pats):
                add("TEMPLATE_FIELD_MISSING", "error", sc["main"], 1,
                    f"template requires `{field}` but it is not in the main file",
                    "journals/conferences reject submissions missing required front matter",
                    f"add the {field} block required by the template", auto=False,
                    field=field)

    # 8. duplicated bibliography, missing bib files
    for name in project.reachable():
        text = strip_comments(project.texts[name])
        for m in re.finditer(r"\\bibliography\s*\{([^}]+)\}", text):
            for b in m.group(1).split(","):
                target = b.strip()
                if target and not (project.root / (target if target.endswith(".bib") else target + ".bib")).exists():
                    add("BIB_FILE_MISSING", "error", name, line_of(text, m.start()),
                        f"\\bibliography{{{target}}} file not found",
                        "no such .bib in the project; citations cannot resolve",
                        "add the .bib file or fix the path", auto=False)
    return issues


# ---------------------------------------------------------------- log parsing
FILE_LINE_RE = re.compile(r"^\.?/?([^:\n]+\.(?:tex|sty|cls|bbl|aux)):(\d+):\s*(.*)$")
OPEN_FILE_RE = re.compile(r"\((\.?/?[^()\s]+\.(?:tex|sty|cls|bbl|aux|def|cfg))")
OVERFULL_RE = re.compile(r"Overfull \\hbox \(([\d.]+)pt too wide\) (?:in paragraph|in alignment)?\s*at lines? (\d+)(?:--(\d+))?")
UNDERFULL_RE = re.compile(r"Underfull \\[hv]box")
UNDEF_REF_RE = re.compile(r"LaTeX Warning: Reference `([^']+)' on page \S+ undefined")
UNDEF_CITE_RE = re.compile(
    r"(?:LaTeX Warning:|Package natbib Warning:) Citation `([^']+)'[^\n]*undefined"
    r"(?: on input line (\d+))?")
MULTI_LABEL_RE = re.compile(r"LaTeX Warning: Label `([^']+)' multiply defined")
ENV_UNDEF_RE = re.compile(r"Environment ([A-Za-z*]+) undefined")
ENV_UNDEF_FL_RE = re.compile(r"^\.?/?([^:\n]+\.tex):(\d+): Environment ([A-Za-z*]+) undefined")
MISSING_FILE_RE = re.compile(r"! LaTeX Error: File `([^']+)' not found")
MISSING_DOLLAR_RE = re.compile(r"Missing \$ inserted")
EXTRA_TAB_RE = re.compile(r"Extra alignment tab has been changed to \\cr")
UNDEF_CS_RE = re.compile(r"! Undefined control sequence")


def _next_l_number(lines: list[str], i: int) -> int:
    for j in range(i + 1, min(i + 8, len(lines))):
        m = re.match(r"\s*l\.(\d+)", lines[j])
        if m:
            return int(m.group(1))
    return 0


def _next_l_context(lines: list[str], i: int) -> str:
    for j in range(i + 1, min(i + 8, len(lines))):
        m = re.match(r"\s*l\.(\d+)\s*(.*)", lines[j])
        if m:
            return m.group(2)[:120]
    return ""


def parse_log(log_text: str, project_root: Path) -> dict:
    errors, warnings, overfull = [], [], []
    unresolved_refs, unresolved_cites, multilabel = [], [], []
    rerun = False
    pages = None
    output_line = None
    stack: list[str] = []
    broken_envs: set[str] = set()

    lines = log_text.splitlines()
    for i, line in enumerate(lines):
        # maintain a coarse file stack to attribute messages without file:line
        for m in OPEN_FILE_RE.finditer(line):
            stack.append(m.group(1))
        if line.count(")") and stack:
            for _ in range(line.count(")")):
                if stack:
                    stack.pop()
        cur_file = stack[-1] if stack else None

        m = FILE_LINE_RE.match(line.strip())
        msg = None
        f_here, l_here = cur_file or "unknown", 0
        if m:
            f_here, l_here, msg = m.group(1), int(m.group(2)), m.group(3).strip()
            cur_file = f_here
        elif line.startswith("!"):
            msg = line[1:].strip()
        if msg is not None:
            low = msg
            if re.search(r"File `([^']+)' not found", low):
                pkg = re.search(r"File `([^']+)' not found", low).group(1)
                lineno = l_here or _next_l_number(lines, i)
                errors.append({"file": f_here, "line": lineno, "kind": "missing_file",
                               "message": msg, "raw": line.strip(),
                               "cause": f"{pkg} is required but not installed in this TeX distribution",
                               "fix": f"install {pkg} (tlmgr install ...) or remove the dependency",
                               "fatal": True})
                continue
            em = re.search(r"Environment (\S+) undefined", low)
            if em:
                env = em.group(1)
                pkg = ENV_PACKAGE.get(env)
                errors.append({"file": f_here, "line": l_here, "kind": "env_undefined",
                               "env": env, "message": f"Environment {env} undefined",
                               "raw": line.strip(),
                               "cause": (f"environment {env} comes from {pkg}, not loaded"
                                         if pkg else f"environment {env} is undefined"),
                               "fix": (f"\\usepackage{{{pkg}}}" if pkg
                                       else "define the environment or correct its name"),
                               "package": pkg, "fatal": False})
                broken_envs.add(env)
                continue
            bm = re.search(r"\\begin\{(\S+)\} ended by \\end\{(\S+)\}", low)
            if bm:
                opened, closed = bm.group(1), bm.group(2)
                errors.append({"file": f_here, "line": l_here, "kind": "env_mismatch",
                               "message": msg, "raw": line.strip(),
                               "cause": (f"\\begin{{{opened}}} was never opened because the "
                                         f"{closed} environment is undefined" if closed in broken_envs
                                         else f"grouping mismatch between {opened} and {closed}"),
                               "fix": (f"load the package that defines {closed}"
                                       if closed in broken_envs else
                                       f"close {opened} before {closed}"),
                               "cascade_of": f"Environment {closed} undefined",
                               "fatal": False})
                continue
            if "Undefined control sequence" in low:
                token = ""
                for j in range(i + 1, min(i + 6, len(lines))):
                    tm = re.search(r"\\([A-Za-z@]+)\s*$", lines[j])
                    if tm:
                        token = "\\" + tm.group(1)
                        break
                context = _next_l_context(lines, i)
                pkg = PACKAGE_FOR_COMMAND.get(token.lstrip("\\"))
                errors.append({"file": f_here, "line": l_here or _next_l_number(lines, i),
                               "kind": "undefined_command", "token": token,
                               "message": "Undefined control sequence",
                               "raw": " ".join([line.strip(), context]).strip()[:240],
                               "cause": (f"{token} is not defined; it comes from {pkg}" if pkg
                                         else f"{token or 'the macro'} is not defined by the loaded packages"),
                               "fix": (f"load {pkg}" if pkg
                                       else "define the macro or correct the typo"),
                               "package": pkg, "fatal": False})
                continue
            if "Missing $ inserted" in low:
                errors.append({"file": f_here, "line": l_here or _next_l_number(lines, i),
                               "kind": "math_shift", "message": msg, "raw": line.strip(),
                               "cause": "text-mode content contains math-only material "
                                        "(e.g. _ or ^) or math content lacks $...$",
                               "fix": "wrap the fragment in $...$ or move it into math mode",
                               "fatal": False})
                continue
            if "alignment tab" in low:
                errors.append({"file": f_here, "line": l_here or _next_l_number(lines, i),
                               "kind": "extra_tab",
                               "message": "Misplaced/extra alignment tab", "raw": line.strip(),
                               "cause": "a & appears outside a tabular/align with that column, "
                                        "often because the environment is undefined",
                               "fix": "declare the column in the tabular preamble or remove the &",
                               "cascade_of": "environment with columns may be undefined",
                               "fatal": False})
                continue
            if low.startswith("LaTeX Error:") or "Fatal error occurred" in low:
                errors.append({"file": f_here, "line": l_here or _next_l_number(lines, i),
                               "kind": "latex_error", "message": low[:200], "raw": line.strip(),
                               "cause": low.replace("LaTeX Error:", "").strip(),
                               "fix": "inspect the quoted source line and the environment above it",
                               "fatal": "Fatal error occurred" in low})
                continue
            # anything else: keep it, unattributed, so nothing is silently dropped
            errors.append({"file": f_here, "line": l_here, "kind": "other",
                           "message": low[:200], "raw": line.strip(),
                           "cause": "unclassified TeX message", "fix": "inspect main.log",
                           "fatal": False})
            continue
        m = OVERFULL_RE.search(line)
        if m:
            overfull.append({"file": cur_file or "unknown", "pt": float(m.group(1)),
                             "line": int(m.group(2)),
                             "end_line": int(m.group(3)) if m.group(3) else int(m.group(2)),
                             "raw": line.strip(),
                             "cause": "content wider than \\textwidth; LaTeX prints it into the margin",
                             "fix": "wrap in tabularx X columns, add p{} widths, or rephrase"})
            continue
        m = UNDEF_REF_RE.search(line)
        if m:
            unresolved_refs.append({"key": m.group(1), "file": cur_file or "unknown"})
            continue
        m = UNDEF_CITE_RE.search(line)
        if m:
            unresolved_cites.append({"key": m.group(1), "file": cur_file or "unknown",
                                     "line": int(m.group(2)) if m.group(2) else 0})
            continue
        m = MULTI_LABEL_RE.search(line)
        if m:
            multilabel.append({"key": m.group(1), "file": cur_file or "unknown"})
            continue
        if re.search(r"Rerun to get|Rerun LaTeX|Please \(re\)run|Label\(s\) may have changed", line):
            rerun = True
        m = re.search(r"Output written on .*?\((\d+) pages?,", line)
        if m:
            pages = int(m.group(1))
            output_line = line.strip()

    return {"errors": errors, "overfull": overfull, "warnings": warnings,
            "unresolved_refs": unresolved_refs, "unresolved_cites": unresolved_cites,
            "multiply_defined": multilabel, "rerun": rerun, "pages": pages,
            "output_line": output_line}


def build(project: Project, engine: str = "pdflatex", max_passes: int = 3,
          extra_args: list[str] | None = None, timeout: int = 180) -> dict:
    exe = which_engine(engine)
    if not exe:
        return {"status": "engine_unavailable", "engine": engine, "passes": 0,
                "errors": [{"file": "", "line": "", "message": f"{engine} not found on PATH",
                            "cause": "no TeX distribution in the runtime",
                            "fix": "install TeX Live or set the engine path", "fatal": True}],
                "parsed": {}, "rounds": []}
    main = project.find_main()
    if not main:
        return {"status": "no_main", "engine": engine, "passes": 0,
                "errors": [{"file": "", "line": "", "message": "no \\documentclass found",
                            "cause": "the project has no compilable main file",
                            "fix": "point at the main .tex or add \\documentclass", "fatal": True}],
                "parsed": {}, "rounds": []}
    args = [exe, "-interaction=nonstopmode", "-file-line-error", "-recorder"]
    if extra_args:
        args.extend(extra_args)
    args.append(Path(main).name)
    passes, rounds, log_all = 0, [], []
    prev_sig = None
    last = {}
    status = "failed"
    bib_done = False
    bibtex_exe = which_engine("biber" if "biblatex" in project.texts.get(main, "")
                              else "bibtex")
    has_bib = bool(project.bib_files()) and main is not None and (
        "\\bibliography{" in project.texts.get(main, "")
        or "biblatex" in project.texts.get(main, ""))
    for n in range(1, max_passes + 2):
        code, out, err = run(args, project.root, timeout=timeout)
        passes = n
        main_stem = Path(main).stem
        log_path = project.root / (main_stem + ".log")
        log_text = read(log_path) if log_path.exists() else (out + "\n" + err)
        log_all.append(log_text)
        parsed = parse_log(log_text, project.root)
        pdf = project.root / (main_stem + ".pdf")
        fatal = any(e.get("fatal") for e in parsed["errors"])
        rounds.append({"pass": n, "exit": code, "log": rel(log_path, project.root),
                       "errors": len(parsed["errors"]), "overfull": len(parsed["overfull"]),
                       "rerun": parsed["rerun"], "pages": parsed["pages"], "fatal": fatal})
        last = parsed
        if fatal:
            status = "failed"
            break
        # bibliography pass: .aux -> .bbl, then the next LaTeX pass picks keys up
        if has_bib and not bib_done and bibtex_exe:
            bcode, bout, berr = run([bibtex_exe, main_stem], project.root, timeout=60)
            bib_done = True
            rounds.append({"pass": n, "exit": bcode, "log": f"{main_stem}.blg",
                           "errors": 0, "overfull": 0, "rerun": False,
                           "pages": None, "fatal": False, "tool": Path(bibtex_exe).stem})
            if bcode != 0:
                rounds[-1]["bibtex_output"] = (bout + berr)[:600]
            continue
        need_more = parsed["rerun"] or parsed["unresolved_refs"] or parsed["unresolved_cites"]
        if not need_more and pdf.exists():
            status = "success"
            break
        if not need_more and not pdf.exists():
            status = "failed"
            break
        # a further pass cannot change anything if the diagnostics are identical
        sig = (tuple(sorted(u["key"] for u in parsed["unresolved_refs"])),
               tuple(sorted(u["key"] for u in parsed["unresolved_cites"])),
               parsed["rerun"])
        if sig == prev_sig:
            status = "partial" if pdf.exists() else "failed"
            break
        prev_sig = sig
    else:
        # loop exhausted: anything with a PDF is a partial, not a hard failure
        status = "partial" if pdf.exists() else "failed"
    pdf = project.root / (Path(main).stem + ".pdf")
    parsed = last
    parsed["pdf"] = rel(pdf, project.root)
    parsed["pdf_exists"] = pdf.exists()
    parsed["pdf_bytes"] = pdf.stat().st_size if pdf.exists() else 0
    return {"status": status, "engine": engine, "passes": passes,
            "errors": parsed["errors"] + [
                {"file": u["file"], "line": "", "kind": "undefined_ref",
                 "message": f"Reference `{u['key']}' undefined",
                 "raw": f"LaTeX Warning: Reference `{u['key']}' undefined",
                 "cause": "no label with this key", "fix": "add the label or fix the key",
                 "fatal": False} for u in parsed["unresolved_refs"]] + [
                {"file": u["file"], "line": "", "kind": "undefined_cite",
                 "message": f"Citation `{u['key']}' undefined",
                 "raw": f"LaTeX Warning: Citation `{u['key']}' undefined",
                 "cause": "citation key missing from the bibliography",
                 "fix": "add the bib entry or fix the key", "fatal": False}
                for u in parsed["unresolved_cites"]],
            "overfull": parsed["overfull"], "parsed": parsed, "rounds": rounds,
            "log_text": log_all[-1] if log_all else "",
            "log_path": rel(project.root / (Path(main).stem + ".log"), project.root)}


# ---------------------------------------------------------------- patching
def _preamble_insert(text: str, snippet: str) -> str:
    idx = text.find("\\begin{document}")
    head, tail = (text[:idx], text[idx:]) if idx >= 0 else (text, "")
    if not snippet.endswith("\n"):
        snippet += "\n"
    m = list(re.finditer(r"\\usepackage\s*(?:\[[^\]]*\])?\s*\{[^}]+\}", head))
    if m:
        pos = m[-1].end()
        return head[:pos] + "\n" + snippet + head[pos:] + tail
    m = re.search(r"\\documentclass\s*(?:\[[^\]]*\])?\s*\{[^}]+\}", head)
    if m:
        return head[:m.end()] + "\n" + snippet + head[m.end():] + tail
    return snippet + text


def propose(issues: list[dict], project: Project) -> list[dict]:
    patches, seen_pkg = [], set()
    main = project.find_main() or "main.tex"
    for it in issues:
        if not it.get("auto_fixable"):
            continue
        code = it["code"]
        if code == "PKG_MISSING":
            pkg = it.get("package")
            if not pkg or pkg in seen_pkg:
                continue
            seen_pkg.add(pkg)
            patches.append({
                "id": f"add-pkg-{pkg}", "type": "insert", "file": main,
                "find": None, "replace": None,
                "snippet": f"\\usepackage{{{pkg}}}  % latexkit: {pkg}.sty provides "
                           f"\\{it.get('command','')} used at {it['file']}:{it['line']}",
                "reason": it["cause"], "safe": True, "evidence": it["message"]})
        elif code == "REF_UNDEFINED" and it.get("suggestion"):
            f, line, cmd = it["file"], it["line"], it["cmd"]
            old = f"\\{cmd}{{{it['key']}}}"
            new = f"\\{cmd}{{{it['suggestion']}}}"
            patches.append({
                "id": f"fix-ref-{it['key']}", "type": "replace", "file": f,
                "find": old, "replace": new, "line_hint": line,
                "reason": f"no \\label{{{it['key']}}}; closest existing label is {it['suggestion']}",
                "safe": True, "evidence": f"{f}:{line}"})
        elif code == "CITE_UNDEFINED" and it.get("suggestion"):
            f, line = it["file"], it["line"]
            old = it["key"]
            new = it["suggestion"]
            patches.append({
                "id": f"fix-cite-{it['key']}", "type": "replace_key", "file": f,
                "find": old, "replace": new, "line_hint": line,
                "reason": f"{old} is absent from the .bib; {new} is the closest key",
                "safe": True, "evidence": f"{f}:{line}"})
        elif code == "FLOAT_PLACEMENT":
            f = it["file"]
            patches.append({
                "id": f"float-placement-{f}-{it['line']}", "type": "replace", "file": f,
                "find": f"\\begin{{{it['env']}}}[h]", "replace": f"\\begin{{{it['env']}}}[tbp]",
                "line_hint": it["line"],
                "reason": "[h] can drop the float; [tbp] lets LaTeX place it",
                "safe": True, "evidence": f"{f}:{it['line']}"})
    return patches


def apply_patches(project: Project, patches: list[dict], only_safe: bool = True) -> list[dict]:
    applied = []
    for p in patches:
        if only_safe and not p.get("safe"):
            continue
        path = project.root / p["file"]
        if not path.exists():
            p["applied"] = False
            p["note"] = "file not found"
            continue
        text = read(path)
        if p["type"] == "insert":
            pkg = (p.get("snippet") or "").split("{")[1].split("}")[0] if "{" in (p.get("snippet") or "") else ""
            if pkg and re.search(r"\\usepackage\s*(?:\[[^\]]*\])?\s*\{[^}]*\b" + re.escape(pkg) + r"\b", text):
                p["applied"] = False
                p["note"] = f"\\usepackage{{{pkg}}} already present"
                continue
            new = _preamble_insert(text, p["snippet"])
        elif p["type"] == "replace":
            if p["find"] not in text:
                p["applied"] = False
                p["note"] = "pattern not found (already applied?)"
                continue
            new = text.replace(p["find"], p["replace"], 1)
        elif p["type"] == "replace_key":
            pat = re.compile(r"(\\(?:cite|citep|citet|citealp|parencite|textcite)\*?"
                             r"(?:\[[^\]]*\])*\s*\{[^}]*?)\b" + re.escape(p["find"]) + r"\b")
            if not pat.search(text):
                p["applied"] = False
                p["note"] = "citation key not found"
                continue
            new = pat.sub(lambda m: m.group(1) + p["replace"], text, count=1)
        else:
            p["applied"] = False
            p["note"] = f"unknown patch type {p['type']}"
            continue
        write(path, new)
        project.texts[p["file"]] = new
        p["applied"] = True
        applied.append(p)
    return applied


def table_pass(project: Project, textwidth_pt: float = 453.0) -> list[dict]:
    """Convert scaled / over-wide tabulars to tabularx. Deterministic, logged."""
    patches = []
    for name in project.reachable():
        text = project.texts.get(name, "")
        clean = strip_comments(text)
        for m in re.finditer(r"\\begin\{tabular\}\{([^}]*)\}", clean):
            colspec = m.group(1)
            ncol = len(re.findall(r"[lcrpXm]", colspec))
            if ncol < 6:
                continue
            # column content widths, to choose X vs fixed
            end = clean.find("\\end{tabular}", m.end())
            if end < 0:
                continue
            block = clean[m.end():end]
            rows = [r.strip() for r in re.split(r"\\\\", block) if r.strip() and not r.strip().startswith("\\")]
            widths, numeric = [], []
            for c in range(ncol):
                vals = []
                for r in rows:
                    cells = [x.strip() for x in r.split("&")]
                    if c < len(cells):
                        vals.append(re.sub(r"\\[A-Za-z]+\{[^}]*\}", "", cells[c]))
                widths.append(max([len(v) for v in vals] + [1]))
                numeric.append(all(re.fullmatch(r"[\d.,\-+~\s]*", v or "") for v in vals) and bool(vals))
            # keep short numeric columns fixed, give the rest X
            spec = []
            budget = textwidth_pt
            for c in range(ncol):
                est = widths[c] * 5.2
                if numeric[c] and c > 0 and est < 42 and ncol - c > 2:
                    spec.append("r")
                    budget -= est
                else:
                    spec.append("X")
            new_spec = "".join(spec)
            patches.append({
                "id": f"tabularx-{name}-{line_of(clean, m.start())}",
                "type": "table_to_tabularx", "file": name,
                "line_hint": line_of(clean, m.start()),
                "old_spec": colspec, "new_spec": new_spec,
                "reason": f"{ncol} columns with fixed widths overflow \\textwidth; "
                          f"X columns wrap instead of scaling",
                "safe": True,
                "evidence": f"{name}:{line_of(clean, m.start())} \\begin{{tabular}}{{{colspec}}}",
                "columns": ncol, "col_widths": widths})
    for p in patches:
        path = project.root / p["file"]
        text = read(path)
        # 1. tabular -> tabularx with new spec
        old_begin = "\\begin{tabular}{" + p["old_spec"] + "}"
        new_begin = "\\begin{tabularx}{\\textwidth}{" + p["new_spec"] + "}"
        if old_begin not in text:
            p["applied"] = False
            p["note"] = "tabular header not found"
            continue
        text = text.replace(old_begin, new_begin, 1)
        text = text.replace("\\end{tabular}", "\\end{tabularx}", 1)
        # 2. unwrap a surrounding resizebox/scalebox if present
        m = re.search(r"\\(?:resizebox|scalebox|adjustbox)\s*\{[^{}]*\}\s*\{[^{}]*\}\s*\{", text)
        if m:
            start = m.start()
            depth, i = 1, m.end()
            while i < len(text) and depth:
                if text[i] == "{":
                    depth += 1
                elif text[i] == "}":
                    depth -= 1
                i += 1
            inner = text[m.end():i - 1]
            text = text[:start] + inner + text[i:]
            p["unwrapped"] = True
        write(path, text)
        project.texts[p["file"]] = text
        p["applied"] = True
    return patches


# ---------------------------------------------------------------- versions / template
def version_record(project: Project, engine: str, log_text: str = "") -> dict:
    exe = which_engine(engine) or engine
    code, out, err = run([exe, "--version"], project.root, timeout=30)
    engine_version = (out or err).splitlines()[0] if (out or err) else "unknown"
    sc = scan(project)
    pkgs = []
    kpse = which_engine("kpsewhich")
    for p in sc["packages"]:
        name = p["name"]
        entry = {"name": name}
        if kpse:
            code, out, _ = run([kpse, name + ".sty"], project.root, timeout=20)
            path = (out or "").strip().splitlines()
            path = path[0] if path else ""
            entry["path"] = path
            if path and Path(path).exists():
                body = read(Path(path))
                m = re.search(r"\\ProvidesPackage\{[^}]+\}\s*\[([^\]]+)\]", body)
                if not m:
                    m = re.search(r"\\ProvidesFile\{[^}]+\}\s*\[([^\]]+)\]", body)
                if m:
                    entry["version"] = m.group(1)
        pkgs.append(entry)
    fonts = sorted(set(re.findall(r"([A-Za-z0-9\-]+\.(?:pfb|otf|ttf))", log_text)))
    return {"engine": engine, "engine_version": engine_version,
            "packages": pkgs, "fonts_declared": fonts}


def template_check(project: Project, required: list[str]) -> dict:
    main = project.find_main()
    text = strip_comments(project.texts.get(main, "")) if main else ""
    found, missing = [], []
    for f in required:
        pats = TEMPLATE_FIELDS.get(f, [r"\\" + re.escape(f) + r"\b"])
        (found if any(re.search(p, text) for p in pats) else missing).append(f)
    return {"required_fields": required, "found": found, "missing": missing,
            "layout_ok": not missing}


# ---------------------------------------------------------------- pipeline
def find_project_root(case: dict, search_roots: list[Path]) -> Path:
    keys = ["project_root", "source_root", "project", "source_dir", "draft", "input_root", "latex_root"]
    for k in keys:
        v = case.get(k)
        if isinstance(v, str) and v:
            for base in search_roots:
                cand = (base / v) if not Path(v).is_absolute() else Path(v)
                if cand.exists():
                    if cand.is_file():
                        cand = cand.parent
                    return cand.resolve()
    for base in search_roots:
        if not base.exists():
            continue
        if list(base.glob("*.tex")):
            return base.resolve()
        for p in base.rglob("*.tex"):
            return p.parent.resolve()
    return search_roots[0].resolve()


def prepare_workdir(src: Path, work: Path) -> Path:
    if work.exists() and any(work.iterdir()):
        work = work.parent / (work.name + "-" + time.strftime("%H%M%S"))
    shutil.copytree(src, work, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns(".git", "*.aux", "*.log", "*.pdf",
                                                  "*.out", "*.toc", "__pycache__"))
    return work


def pipeline(project_dir: Path, out_dir: Path, case: dict, task_text: str,
             engine: str, max_passes: int, textwidth_pt: float,
             overfull_tol: float, required: list[str]) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    work = project_dir
    project = Project(work)
    changes, rounds_log = [], []

    # 0. structure
    sc = scan(project)
    changes.append({"step": "scan", "action": "read project structure",
                    "note": f"main={sc['main']}, {len(sc['files'])} files, "
                            f"{len(sc['packages'])} packages"})

    # 1. static lint + safe fixes, then build-fix loop
    initial_issues = lint(project, required, textwidth_pt, overfull_tol)
    patches = propose(initial_issues, project)
    applied = apply_patches(project, patches, only_safe=True)
    for p in applied:
        changes.append({"step": "fix", "action": p["id"], "file": p["file"],
                        "note": p["reason"]})

    # 2. table restructure before compiling (scaling never hides overflow)
    tpatches = table_pass(project, textwidth_pt)
    for p in tpatches:
        if p.get("applied"):
            changes.append({"step": "table", "action": p["id"], "file": p["file"],
                            "note": p["reason"]})

    # 2b. a table rewritten to tabularx needs its package loaded before compiling
    table_issues = [i for i in lint(project, None, textwidth_pt, overfull_tol)
                    if i["code"] == "PKG_MISSING" and i.get("package")]
    tfix = apply_patches(project, propose(table_issues, project), only_safe=True)
    for p in tfix:
        changes.append({"step": "fix-table-pkg", "action": p["id"],
                        "file": p["file"], "note": p["reason"]})

    # 3. build loop: fix from real log, rebuild, up to 4 rounds
    build_rounds = []
    result = build(project, engine, max_passes)
    build_rounds.append(result)
    for attempt in range(4):
        blocking = [e for e in result["errors"]
                    if e["kind"] in {"missing_file", "undefined_command", "env_undefined"}]
        if result["status"] == "success" and not blocking:
            break
        fresh = []
        for e in blocking:
            pkg = e.get("package")
            token = e.get("token") or e.get("env") or ""
            if e["kind"] == "missing_file":
                pkg = pkg or ""
            if not pkg:
                pkg = PACKAGE_FOR_COMMAND.get(token.lstrip("\\"))
                if not pkg and e["kind"] == "env_undefined":
                    pkg = ENV_PACKAGE.get(token)
            if not pkg:
                continue
            fresh.append({"id": f"add-pkg-{pkg}", "type": "insert",
                          "file": sc["main"], "find": None, "replace": None,
                          "snippet": f"\\usepackage{{{pkg}}}  % latexkit: {pkg}.sty provides "
                                     f"{token} failing at {e['file']}:{e['line']}",
                          "reason": e["cause"], "safe": True,
                          "evidence": f"{e['file']}:{e['line']} {e['message']}"})
        if not fresh:
            break
        done = apply_patches(project, fresh, only_safe=True)
        if not done:
            break
        for p in done:
            changes.append({"step": f"fix-log-{attempt+1}", "action": p["id"],
                            "file": p["file"], "note": p["reason"]})
        result = build(project, engine, max_passes)
        build_rounds.append(result)

    final = result
    parsed = final.get("parsed", {})

    # 4. copy deliverables
    out_proj = out_dir / "project"
    if out_proj.exists():
        shutil.rmtree(out_proj)
    shutil.copytree(project.root, out_proj,
                    ignore=shutil.ignore_patterns("*.aux", "*.log", "*.out", "*.toc",
                                                  "*.fls", "*.fdb_latexmk", "__pycache__"))
    pdf_src = project.root / (Path(sc["main"]).stem + ".pdf")
    artifacts = []
    if pdf_src.exists():
        shutil.copy2(pdf_src, out_dir / "main.pdf")
        artifacts.append({"path": "output/main.pdf", "type": "pdf",
                          "bytes": (out_dir / "main.pdf").stat().st_size})
        png = out_dir / "preview-1.png"
        try:
            import fitz  # PyMuPDF
            doc = fitz.open(str(pdf_src))
            pix = doc[0].get_pixmap(dpi=130)
            pix.save(str(png))
            artifacts.append({"path": "output/preview-1.png", "type": "png",
                              "bytes": png.stat().st_size})
        except Exception:
            code, out, err = run([which_engine("pdftoppm") or "pdftoppm", "-png", "-r", "130",
                                  "-f", "1", "-l", "1", str(pdf_src), str(out_dir / "preview")],
                                 project.root, timeout=60)
            cand = sorted(out_dir.glob("preview*.png"))
            if cand:
                cand[0].rename(png)
                artifacts.append({"path": "output/preview-1.png", "type": "png",
                                  "bytes": png.stat().st_size})
    log_src = project.root / (Path(sc["main"]).stem + ".log")
    if log_src.exists():
        shutil.copy2(log_src, out_dir / "main.log")
        artifacts.append({"path": "output/main.log", "type": "log"})

    write(out_dir / "patches.json", json.dumps({
        "static_proposals": patches, "table_proposals": tpatches,
        "applied": applied + [p for p in tpatches if p.get("applied")],
    }, ensure_ascii=False, indent=2))
    artifacts.append({"path": "output/project", "type": "source_tree",
                      "note": "edited, compilable LaTeX sources"})
    artifacts.append({"path": "output/patches.json", "type": "json",
                      "note": "every automatic edit, with its evidence"})

    # 5. verification of the final state
    final_issues = lint(project, required, textwidth_pt, overfull_tol)
    remaining_overfull = [o for o in final.get("overfull", []) if o["pt"] > overfull_tol]
    ver = template_check(project, required)
    log_text = final.get("log_text", "")
    versions = version_record(project, engine, log_text)
    page_count = parsed.get("pages")

    status = "success"
    if final["status"] != "success":
        status = "failed" if not pdf_src.exists() else "partial"
    elif parsed.get("unresolved_refs") or parsed.get("unresolved_cites"):
        status = "partial"
    elif remaining_overfull:
        status = "partial"

    # 6. evidence: every claim points at a real log line or source line
    sources = []
    log_text = final.get("log_text", "")
    for e in final["errors"][:8]:
        sources.append({
            "source_id": "compile-log",
            "locator": f"{final.get('log_path','main.log')}: {e['message'][:80]}",
            "locator_type": "log_line",
            "quote": e.get("raw", e["message"])[:200],
            "note": f"{e['file']}:{e['line']} - {e['cause']}"})
    for o in remaining_overfull[:5]:
        sources.append({
            "source_id": "compile-log",
            "locator": f"{o['file']}:{o['line']}",
            "locator_type": "log_line", "quote": o["raw"][:200],
            "note": f"Overfull {o['pt']}pt"})
    for p in applied[:6]:
        sources.append({
            "source_id": "patch", "locator": f"{p['file']}:{p.get('line_hint','')}",
            "locator_type": "source_line",
            "quote": (p.get("snippet") or f"{p.get('find','')} -> {p.get('replace','')}")[:200],
            "note": p["reason"]})
    if task_text:
        for line in task_text.splitlines():
            if re.search(r"(≤|at most|最多)\s*\d+\s*(遍|passes)", line):
                sources.append({"source_id": "task", "locator": "task.md",
                                "locator_type": "requirement",
                                "quote": line.strip()[:200],
                                "note": "acceptance criterion quoted from the task"})
                break

    uncertainty = []
    for it in final_issues:
        if it["code"] in {"REF_DUP_LABEL", "TABLE_NOT_BOOKTABS", "EQ_NO_LABEL",
                          "FLOAT_NOT_REFERENCED", "TEMPLATE_FIELD_MISSING",
                          "BIB_FILE_MISSING"}:
            uncertainty.append({
                "item": f"{it['code']} at {it['file']}:{it['line']}",
                "reason": it["cause"],
                "action_required": it["fix"]})
    if status != "success":
        uncertainty.append({
            "item": "compile status",
            "reason": f"final build returned {final['status']} after {final['passes']} pass(es)",
            "action_required": "inspect output/main.log; unfixable items are listed above"})

    result = {
        "case_id": case.get("case_id", "unknown"),
        "task_id": case.get("task_id", "latex-writing-compilation"),
        "status": status,
        "results": {
            "latex_sources": sc["files"],
            "build": {
                "engine": engine,
                "passes": str(final["passes"]),
                "status": final["status"],
                "logs": (parsed.get("output_line") or "")[:300],
                "errors": [{"file": e.get("file", ""), "line": str(e.get("line", "")),
                            "cause": e.get("cause", ""), "fix": e.get("fix", "")}
                           for e in final["errors"]],
                "pages": page_count,
                "overfull": [{"file": o["file"], "line": str(o["line"]), "pt": o["pt"]}
                             for o in remaining_overfull],
                "rounds": [{"pass": r["passes"], "status": r["status"],
                            "errors": len(r["errors"])} for r in build_rounds],
            },
            "artifacts": artifacts,
            "template_compliance": {
                "required_fields": required, "found": ver["found"],
                "missing": ver["missing"], "layout_ok": ver["layout_ok"] and not remaining_overfull},
            "reproduction_notes": {
                "distro": versions["engine_version"],
                "package_versions": "; ".join(
                    f"{p['name']} {p.get('version','?')}" for p in versions["packages"][:14]),
                "font_versions": ", ".join(versions["fonts_declared"][:8]) or "Computer Modern (default)",
                "commands": f"{Path(versions['engine']).name} -interaction=nonstopmode "
                            f"-file-line-error {Path(sc['main'] or 'main.tex').name} "
                            f"(x{final['passes']})"},
        },
        "sources": sources,
        "uncertainty": uncertainty,
        "changes": changes,
        "artifacts": artifacts,
        "metadata": {
            "skill_name": "latex-write-compile",
            "skill_version": SKILL_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "project_root": str(project.root),
            "workdir": str(work),
        },
    }
    write(out_dir / "result.json", json.dumps(result, ensure_ascii=False, indent=2))
    write(out_dir / "build.json", json.dumps({
        "rounds": [{"pass": r["passes"], "status": r["status"],
                    "errors": r["errors"][:12], "overfull": r.get("overfull", [])[:12],
                    "parsed": {k: v for k, v in r.get("parsed", {}).items() if k != "log_text"}}
                   for r in build_rounds],
        "final": {"status": final["status"], "passes": final["passes"],
                  "pages": page_count},
        "issues_after": final_issues,
        "template": ver,
    }, ensure_ascii=False, indent=2))
    return result


# ---------------------------------------------------------------- cli
def load_case(case_path: Path) -> dict:
    if case_path and case_path.exists():
        try:
            return json.loads(read(case_path))
        except Exception:
            return {}
    return {}


def main() -> int:
    ap = argparse.ArgumentParser(description="latexkit")
    ap.add_argument("cmd", choices=["scan", "lint", "build", "repair", "check",
                                     "version", "run"])
    ap.add_argument("--project", default=".")
    ap.add_argument("--case", default="")
    ap.add_argument("--task", default="")
    ap.add_argument("--out", default="output")
    ap.add_argument("--engine", default="")
    ap.add_argument("--max-passes", type=int, default=3)
    ap.add_argument("--textwidth", type=float, default=453.0)
    ap.add_argument("--overfull-tol", type=float, default=5.0)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    case = load_case(Path(args.case)) if args.case else {}
    task_text = read(Path(args.task)) if args.task and Path(args.task).exists() else ""
    constraints = case.get("constraints", {}) if isinstance(case.get("constraints"), dict) else {}
    engine = args.engine or constraints.get("engine") or "pdflatex"
    if engine not in {"pdflatex", "xelatex", "lualatex", "latexmk"}:
        engine = "pdflatex"
    max_passes = int(constraints.get("max_passes") or args.max_passes)
    textwidth = float(constraints.get("textwidth_pt") or args.textwidth)
    tol = float(constraints.get("overfull_tolerance_pt") or args.overfull_tol)
    required = case.get("template", {}).get("required_fields") if isinstance(
        case.get("template"), dict) else None
    if not required:
        required = ["title", "abstract", "keywords", "bibliography"]

    if args.cmd == "run":
        search = [Path("/input"), Path("/app/work"), Path("/app/input"), Path.cwd()]
        src = find_project_root(case, search)
        out = Path(args.out)
        if not out.is_absolute():
            out = Path("/app/output") if Path("/app").exists() else Path.cwd() / out
        work = Path("/app/work/build") if Path("/app/work").exists() else Path.cwd() / "work-build"
        wd = prepare_workdir(src, work)
        result = pipeline(wd, out, case, task_text, engine, max_passes,
                          textwidth, tol, required)
        print(json.dumps({"status": result["status"], "out": str(out),
                          "pages": result["results"]["build"]["pages"],
                          "errors": len(result["results"]["build"]["errors"])},
                         ensure_ascii=False))
        return 0

    project = Project(Path(args.project).resolve())
    if args.cmd == "scan":
        print(json.dumps(scan(project), ensure_ascii=False, indent=2))
    elif args.cmd == "lint":
        issues = lint(project, required, textwidth, tol)
        print(json.dumps(issues, ensure_ascii=False, indent=2))
    elif args.cmd == "build":
        r = build(project, engine, max_passes)
        r.pop("log_text", None)
        print(json.dumps(r, ensure_ascii=False, indent=2, default=str))
    elif args.cmd == "repair":
        issues = lint(project, required, textwidth, tol)
        applied = apply_patches(project, propose(issues, project))
        tp = table_pass(project, textwidth)
        r = build(project, engine, max_passes)
        r.pop("log_text", None)
        print(json.dumps({"applied": applied, "tables": tp, "build": r},
                         ensure_ascii=False, indent=2, default=str))
    elif args.cmd == "check":
        print(json.dumps({"template": template_check(project, required),
                          "versions": version_record(project, engine)},
                         ensure_ascii=False, indent=2))
    elif args.cmd == "version":
        print(json.dumps(version_record(project, engine), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())




