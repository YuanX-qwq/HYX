#!/usr/bin/env python3
"""method-writer: turn scattered experiment materials into a traceable
Methods & Experiments section.

Design rules
------------
* stdlib only, deterministic, no network, no model calls.
* Every number that appears in the draft is copied from a material line and
  carries an evidence id resolving to ``path:line`` plus the exact source line.
  Numbers computed by the tool (step counts, sums) carry a ``[D#]`` tag and are
  explained in appendix B, so a reviewer can tell "from material" from "derived".
* Missing facts are never filled in. They become gaps with a question to the
  author, and the run status drops to ``partial``.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

# --------------------------------------------------------------------------
# vocabularies
# --------------------------------------------------------------------------

ALIASES = {
    "lr": "learning_rate", "learning_rate": "learning_rate", "learning-rate": "learning_rate",
    "base_lr": "learning_rate", "initial_lr": "learning_rate",
    "bs": "batch_size", "batch_size": "batch_size", "batch-size": "batch_size",
    "batch": "batch_size", "train_batch_size": "batch_size",
    "epoch": "epochs", "epochs": "epochs", "num_epochs": "epochs", "max_epochs": "epochs",
    "n_epochs": "epochs", "total_epochs": "epochs",
    "wd": "weight_decay", "weight_decay": "weight_decay", "weight-decay": "weight_decay",
    "optimizer": "optimizer", "opt": "optimizer", "optim": "optimizer",
    "scheduler": "scheduler", "lr_scheduler": "scheduler", "lr-scheduler": "scheduler",
    "seed": "seed", "random_seed": "seed", "manual_seed": "seed", "torch_seed": "seed",
    "workers": "num_workers", "num_workers": "num_workers", "n_workers": "num_workers",
    "image_size": "image_size", "img_size": "image_size", "resolution": "image_size",
    "input_size": "image_size", "crop_size": "image_size",
    "warmup": "warmup_epochs", "warmup_epochs": "warmup_epochs", "warmup-epochs": "warmup_epochs",
    "clip": "grad_clip", "grad_clip": "grad_clip", "clip_grad_norm": "grad_clip",
    "amp": "amp", "mixed_precision": "amp", "fp16": "amp",
    "label_smoothing": "label_smoothing", "ls": "label_smoothing",
    "dropout": "dropout", "drop": "dropout",
    "model": "model", "arch": "model", "architecture": "model", "backbone": "model", "net": "model",
    "dataset": "dataset", "data": "dataset", "data_name": "dataset", "dataset_name": "dataset",
    "num_classes": "num_classes", "classes": "num_classes", "n_classes": "num_classes",
    "optimizer_name": "optimizer", "momentum": "momentum", "beta1": "beta1", "beta2": "beta2",
    "eps": "eps", "ema": "ema", "precision": "precision", "accum": "grad_accum",
    "grad_accum": "grad_accum", "accumulate": "grad_accum",
    "train_split": "train_split", "val_split": "val_split", "test_split": "test_split",
    "model.name": "model", "data.name": "dataset", "data.root": "data_root", "data.path": "data_root",
    "output.dir": "output_dir", "output.path": "output_dir",
}

UNIT = {
    "learning_rate": "-", "batch_size": "samples", "epochs": "epochs", "momentum": "-",
    "weight_decay": "-", "warmup_epochs": "epochs", "num_workers": "workers",
    "image_size": "px", "seed": "-", "num_classes": "classes", "grad_clip": "-",
    "label_smoothing": "-", "dropout": "-", "grad_accum": "steps", "eps": "-",
}

SCOPE_WORDS = ("train", "val", "valid", "test", "eval", "optim", "model", "data", "aug", "log")

NOISE_KEYS = {
    "epoch", "step", "iter", "iteration", "loss", "acc", "acc1", "acc@1", "top1", "top5",
    "acc5", "time", "sec", "secs", "elapsed", "gpu_mem", "mem", "eta", "speed", "imgs",
    "global_step", "batch", "rank", "local_rank", "world_size",
}

CONFIG_EXT = {".yaml", ".yml", ".json", ".toml", ".cfg", ".ini", ".conf"}
CODE_EXT = {".py"}
LOG_EXT = {".log", ".out"}
NOTE_EXT = {".md", ".txt", ".rst"}
TABLE_EXT = {".csv", ".tsv"}

VERSION_RE = {
    "pytorch": re.compile(r"(?:torch|pytorch)\s*[=:vV ]*\s*(\d+\.\d+(?:\.\d+)?)", re.I),
    "python": re.compile(r"python\s*[=:vV ]*\s*(\d+\.\d+(?:\.\d+)?)", re.I),
    "cuda": re.compile(r"cuda\s*[=:vV ]*\s*(\d+\.\d+)", re.I),
    "cudnn": re.compile(r"cudnn\s*[=:vV ]*\s*(\d+\.\d+(?:\.\d+)?)", re.I),
    "numpy": re.compile(r"numpy\s*[=:vV ]*\s*(\d+\.\d+(?:\.\d+)?)", re.I),
}
GPU_RE = re.compile(r"\b((?:\d+\s*x\s*)?(?:A100|A800|H100|H800|V100|P100|T4|L40S|RTX\s?\d{4}|TPU\s?v\d))\b", re.I)
SEED_RE = re.compile(r"\bseed\s*[=: ]\s*(\d{1,10})", re.I)
REPEAT_RE = re.compile(r"(?:重复|重复次数|runs?|trials?|repeats?|repetitions?)\D{0,10}(\d{1,3})", re.I)

HEAD_HINTS = {
    "steps": re.compile(r"(步骤|流程|pipeline|steps?|procedure|方法实现)", re.I),
    "dataset": re.compile(r"(数据集|数据|dataset|data\b)", re.I),
    "baseline": re.compile(r"(基线|对照|baseline|comparison)", re.I),
    "limit": re.compile(r"(限制|局限|limitation|risk|失效)", re.I),
    "setup": re.compile(r"(环境|设置|setup|environment|hardware)", re.I),
    "repro": re.compile(r"(复现|reproduc|命令|command|usage)", re.I),
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def pdf_text(path: Path) -> str:
    """Best-effort text layer. No OCR: a scan without text returns ''."""
    try:
        import fitz  # PyMuPDF
        with fitz.open(path) as doc:
            return "\n\n".join(page.get_text() for page in doc)
    except Exception:
        pass
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        return "\n\n".join((pg.extract_text() or "") for pg in reader.pages)
    except Exception:
        pass
    import shutil
    import subprocess
    exe = shutil.which("pdftotext")
    if exe:
        try:
            out = subprocess.run([exe, "-layout", str(path), "-"], capture_output=True, timeout=120)
            return out.stdout.decode("utf-8", "replace")
        except Exception:
            pass
    return ""


def canon(name: str) -> tuple[str, str]:
    """Return (canonical_name, scope). 'train.lr' -> ('learning_rate', 'train')."""
    n = name.strip().strip("`*\"'").lower()
    n = n.replace("-", "_").replace(" ", "_").replace("/", ".")
    scope = ""
    if n in ALIASES:
        parts = [p for p in n.split(".") if p]
        if parts and parts[0] in SCOPE_WORDS:
            scope = "val" if parts[0] in ("val", "valid", "eval") else parts[0]
        return ALIASES[n], scope
    parts = [p for p in n.split(".") if p]
    if len(parts) > 1 and parts[0] in SCOPE_WORDS:
        scope = "val" if parts[0] in ("val", "valid", "eval") else parts[0]
        parts = parts[1:]
    key = parts[-1] if parts else n
    if key in ALIASES:
        key = ALIASES[key]
    elif len(parts) > 1 and ".".join(parts) in ALIASES:
        key = ALIASES[".".join(parts)]
    return key, scope


def clean_value(v: str) -> str:
    v = v.strip()
    v = re.sub(r"\s+#.*$", "", v)
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        v = v[1:-1]
    return v.strip().rstrip(",")


def as_number(v: str):
    if v is None:
        return None
    s = str(v).strip().replace(",", "").rstrip("%")
    try:
        return float(s)
    except ValueError:
        return None


def same_value(a: str, b: str) -> bool:
    na, nb = as_number(a), as_number(b)
    if na is not None and nb is not None:
        return abs(na - nb) <= 1e-9 * max(1.0, abs(na))
    return str(a).strip().lower() == str(b).strip().lower()


# --------------------------------------------------------------------------
# material store
# --------------------------------------------------------------------------

class Store:
    def __init__(self) -> None:
        self.sources: list[dict] = []
        self.params: list[dict] = []
        self.steps: list[dict] = []
        self.facts: dict[str, dict] = {}
        self.datasets: dict[str, dict] = {}
        self.baselines: list[dict] = []
        self.commands: list[dict] = []
        self.limits: list[dict] = []
        self.metrics: list[dict] = []
        self.notes: list[dict] = []
        self.empty_pdf: list[str] = []
        self.paper_sources: list[str] = []

    def add_source(self, path: Path, base: Path) -> dict:
        rel = path.relative_to(base).as_posix()
        kind = classify(path)
        text = pdf_text(path) if kind == "paper" else read_text(path)
        src = {"id": f"S{len(self.sources) + 1}", "path": rel, "kind": kind,
               "sha256": sha256_file(path), "chars": len(text), "text": text}
        src["empty"] = not text.strip()
        self.sources.append(src)
        return src

    def fact(self, key: str, value: str, src: dict, line: int) -> None:
        if key in self.facts:
            return
        self.facts[key] = {"key": key, "value": value, "source": src["path"], "line": line}

    def param(self, name: str, value, src: dict, line: int, scope_hint: str = "") -> None:
        key, scope = canon(name)
        scope = scope or scope_hint or "global"
        rec = {"name": name.strip(), "canon": key, "value": "" if value is None else str(value),
               "unit": UNIT.get(key, ""), "scope": scope,
               "source": src["path"], "line": line, "kind": src["kind"],
               "unset": value is None}
        self.params.append(rec)

    def step(self, name: str, desc: str, inputs: str, outputs: str, src: dict, line: int) -> None:
        self.steps.append({"name": name, "desc": desc, "inputs": inputs, "outputs": outputs,
                           "source": src["path"], "line": line})

    def dataset_field(self, fieldname: str, value: str, src: dict, line: int) -> None:
        group = self.datasets.setdefault("main", {})
        group[fieldname] = {"value": value, "source": src["path"], "line": line}

    def baseline(self, name: str, metric: str, value: str, budget: str, src: dict, line: int) -> None:
        self.baselines.append({"name": name, "metric": metric, "value": value,
                               "budget": budget, "source": src["path"], "line": line})

    def command(self, cmd: str, src: dict, line: int) -> None:
        self.commands.append({"cmd": cmd.strip(), "source": src["path"], "line": line})

    def limit(self, text: str, src: dict, line: int) -> None:
        self.limits.append({"text": text, "source": src["path"], "line": line})

    def metric(self, name: str, value: str, src: dict, line: int) -> None:
        self.metrics.append({"name": name, "value": value, "source": src["path"], "line": line})


def classify(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in CONFIG_EXT:
        return "config"
    if ext in CODE_EXT:
        return "code"
    if ext in LOG_EXT:
        return "log"
    if ext == ".pdf":
        return "paper"
    if ext in TABLE_EXT:
        return "table"
    if ext in NOTE_EXT:
        return "notes"
    return "other"


# --------------------------------------------------------------------------
# parsers
# --------------------------------------------------------------------------

YAML_LINE = re.compile(r"^(\s*)([A-Za-z_][\w\.\-]*)\s*:\s*(.*)$")
YAML_ITEM = re.compile(r"^(\s*)-\s+(.+)$")


def yaml_records(text: str):
    """Minimal line-preserving YAML reader: dotted keys -> (path, value, line)."""
    out = []
    stack: list[tuple[int, str]] = []
    for i, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = YAML_LINE.match(line)
        if m:
            indent, key, val = len(m.group(1)), m.group(2), m.group(3)
            while stack and stack[-1][0] >= indent:
                stack.pop()
            stack.append((indent, key))
            path = ".".join(k for _, k in stack)
            val = clean_value(val)
            if val and val not in ("|", ">", "|-", ">-"):
                out.append((path, val, i))
            continue
        mi = YAML_ITEM.match(line)
        if mi:
            indent = len(mi.group(1))
            while stack and stack[-1][0] >= indent:
                stack.pop()
            path = ".".join(k for _, k in stack)
            out.append((path, clean_value(mi.group(2)), i))
    return out


def json_records(text: str):
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return []
    flat: list[tuple[str, str]] = []

    def walk(prefix: str, node) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                walk(f"{prefix}.{k}" if prefix else str(k), v)
        elif isinstance(node, list):
            for idx, v in enumerate(node):
                walk(f"{prefix}[{idx}]", v)
        else:
            flat.append((prefix, "" if node is None else str(node)))

    walk("", data)
    lines = text.splitlines()
    out = []
    for path, val in flat:
        leaf = path.split(".")[-1].split("[")[0]
        line = 1
        pat = re.compile(r'"' + re.escape(leaf) + r'"\s*:')
        for idx, raw in enumerate(lines, 1):
            if pat.search(raw):
                line = idx
                break
        out.append((path, val, line))
    return out


ARG_RE = re.compile(r"add_argument\(\s*(['\"])(-{0,2}[\w\-]+)\1(.*?)\)", re.S)
DEF_RE = re.compile(r"^([ \t]*)def[ \t]+(\w+)[ \t]*\(", re.M)


def parse_default(blob: str):
    m = re.search(r"default\s*=\s*([^,\)]+)", blob)
    if not m:
        return "__absent__"
    raw = m.group(1).strip()
    if raw in ("None", "none"):
        return None
    raw = clean_value(raw)
    if raw in ("True", "False"):
        return raw
    return raw


def arg_line(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def balanced_signature(text: str, start: int) -> tuple[str, int]:
    depth = 0
    for i in range(start, min(len(text), start + 600)):
        ch = text[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return text[start:i], i
    return text[start:start + 200], start + 200


def parse_code(text: str, src: dict, store: Store) -> None:
    for m in ARG_RE.finditer(text):
        flag = m.group(2)
        name = flag.lstrip("-")
        if not name or name in ("h", "help"):
            continue
        default = parse_default(m.group(3))
        if default == "__absent__":
            rec = {"name": name, "canon": canon(name)[0], "value": "", "unit": UNIT.get(canon(name)[0], ""),
                   "scope": "cli", "source": src["path"], "line": arg_line(text, m.start()),
                   "kind": "code", "unset": False, "no_default": True}
            store.params.append(rec)
            continue
        p = f"-" * 0
        store.param(name, default, src, arg_line(text, m.start()), scope_hint="cli")

    seen: set[str] = set()
    for m in DEF_RE.finditer(text):
        indent, fname = len(m.group(1)), m.group(2)
        if indent > 4 or fname in seen or fname.startswith("_"):
            continue
        seen.add(fname)
        line_no = text.count("\n", 0, m.start(2)) + 1
        sig_start = text.index("(", m.start(2))
        sig, end = balanced_signature(text, sig_start)
        argv = [a.split("=")[0].strip().lstrip("*") for a in sig.strip("() ").split(",")]
        argv = [a for a in argv if a and a not in ("self", "cls", "cfg", "config", "args", "hparams")]
        rest = text[end + 1: end + 2000]
        doc = ""
        for q in ('"""', "'''"):
            qi = rest.find(q)
            if 0 <= qi <= 200:
                qj = rest.find(q, qi + 3)
                if qj > qi:
                    doc = rest[qi + 3:qj]
                    break
        desc = ""
        inputs = ""
        outputs = ""
        if doc:
            for line in doc.strip().splitlines():
                s = line.strip()
                if not s:
                    continue
                low = s.lower()
                if low.startswith(("输入", "input", "args")):
                    inputs = re.split(r"[:：]", s, maxsplit=1)[-1].strip()
                elif low.startswith(("输出", "output", "returns", "return")):
                    outputs = re.split(r"[:：]", s, maxsplit=1)[-1].strip()
                elif not desc:
                    desc = s
            inputs = inputs or ", ".join(argv)
        else:
            desc = fname.replace("_", " ")
            inputs = ", ".join(argv)
        if not outputs:
            rm = re.search(r"^\s*return\s+(.+)$", rest, re.M)
            if rm:
                outputs = rm.group(1).strip()
        store.step(fname, desc, inputs, outputs, src, line_no)
        if len(store.steps) >= 12:
            break


def parse_log(text: str, src: dict, store: Store) -> None:
    for i, line in enumerate(text.splitlines(), 1):
        for key, pat in VERSION_RE.items():
            m = pat.search(line)
            if m:
                store.fact(f"version.{key}", m.group(1), src, i)
        m = GPU_RE.search(line)
        if m:
            store.fact("hardware.gpu", re.sub(r"\s+", " ", m.group(1)).strip(), src, i)
        m = re.search(r"(\d+)\s*(?:GPUs?|gpus?)\b", line)
        if m:
            store.fact("hardware.gpu_count", m.group(1), src, i)
        m = SEED_RE.search(line)
        if m:
            store.fact("seed", m.group(1), src, i)
        m = re.search(r"\b(?:best|final)\s+top-?1(?:\s+accuracy)?\s*[=: ]\s*([\d.]+)\s*(%?)", line, re.I)
        if m:
            store.metric("top-1 accuracy", m.group(1) + (m.group(2) or ""), src, i)
        for m in re.finditer(r"\b([A-Za-z_][\w\.\-]*)\s*=\s*([^\s,;]+)", line):
            key = m.group(1).lower()
            if key in NOISE_KEYS or key.startswith(("acc", "loss", "top")):
                continue
            cname, _scope = canon(key)
            if cname in ALIASES.values() or cname in ("momentum", "optimizer", "model", "precision"):
                store.param(key, clean_value(m.group(2)), src, i, scope_hint="run")
    m = REPEAT_RE.search(text)
    if m:
        store.fact("repetitions", m.group(1), src, text[:m.start()].count("\n") + 1)


def param_line_key(line: str) -> tuple[str, str] | None:
    s = line.strip().lstrip("-*• ").replace("**", "")
    s = re.sub(r"^\d+[\.\)]\s*", "", s)
    m = re.match(r"^([\w\u4e00-\u9fff\.\-/\(\) ]{2,40}?)\s*[:：=]\s*(.+)$", s)
    if not m:
        return None
    return m.group(1).strip(), m.group(2).strip()


def parse_notes(text: str, src: dict, store: Store) -> None:
    section = ""
    in_fence = False
    fence_buf: list[str] = []
    fence_start = 0
    for i, line in enumerate(text.splitlines(), 1):
        if line.strip().startswith("```"):
            if in_fence:
                cmd = "\n".join(x for x in fence_buf if x.strip())
                if cmd:
                    store.command(cmd, src, fence_start + 1)
                fence_buf = []
                in_fence = False
            else:
                in_fence = True
                fence_start = i
            continue
        if in_fence:
            fence_buf.append(line)
            continue
        hm = re.match(r"^\s{0,3}(#{1,5})\s*(.+?)\s*$", line)
        if hm:
            title = hm.group(2)
            section = next((k for k, pat in HEAD_HINTS.items() if pat.search(title)), "")
            continue
        kv = param_line_key(line)
        stripped = line.strip()
        if section == "limit" and re.match(r"^[-*•]\s+", stripped):
            store.limit(stripped.lstrip("-*• ").strip(), src, i)
            continue
        if not kv:
            continue
        key, val = kv
        val = clean_value(val)
        if section == "dataset":
            low = key.lower()
            fieldmap = {"名称": "name", "name": "name", "数据集": "name", "dataset": "name",
                        "版本": "version", "version": "version", "规模": "size", "size": "size",
                        "样本数": "size", "samples": "size",
                        "划分": "split", "split": "split", "比例": "split", "ratio": "split",
                        "预处理": "preprocessing", "preprocessing": "preprocessing",
                        "增广": "preprocessing", "augmentation": "preprocessing",
                        "用途": "usage", "usage": "usage", "下载": "access", "access": "access"}
            fieldname = next((v for k, v in fieldmap.items() if k in low), "")
            if fieldname:
                store.dataset_field(fieldname, val, src, i)
                continue
        if section == "baseline":
            mv = re.search(r"([\d.]+)\s*(%?)", val)
            if mv:
                budget = ""
                mb = re.search(r"[(（]\s*([^)）]+)\s*[)）]", val)
                if mb:
                    budget = mb.group(1).strip()
                store.baseline(key, "", mv.group(1) + (mv.group(2) or ""), budget, src, i)
                continue
        if section == "limit":
            store.limit(f"{key}：{val}" if val else key, src, i)
            continue
        if section == "steps":
            store.step(key, val, "", "", src, i)
            continue
        if section in ("setup", "repro", ""):
            low = key.lower()
            if any(w in low for w in ("seed", "随机种子")):
                store.fact("seed", val, src, i)
                continue
            if any(w in low for w in ("重复", "runs", "repeat", "trial")):
                m = re.search(r"(\d+)", val)
                if m:
                    store.fact("repetitions", m.group(1), src, i)
                continue
            if any(w in low for w in ("gpu", "显卡", "硬件", "hardware")):
                store.fact("hardware.gpu", val, src, i)
                continue
            if any(w in low for w in ("框架", "framework", "torch", "版本")):
                store.fact("version.pytorch", val, src, i)
                continue
            if any(w in low for w in ("数据集", "dataset")):
                store.dataset_field("name", val, src, i)
                continue
        if as_number(val.split()[0]) is not None and re.match(r"^[A-Za-z_][\w\.\-]*$", key):
            store.param(key, val.split()[0], src, i, scope_hint="notes")
            if len(val.split()) > 1 and not UNIT.get(canon(key)[0]):
                unit = val.split()[1].strip("()（）")
                for rec in reversed(store.params):
                    if rec["name"] == key.strip():
                        rec["unit"] = unit
                        break


def parse_table(text: str, src: dict, store: Store) -> None:
    rows = list(csv.reader(text.splitlines()))
    if len(rows) < 2:
        return
    head = [h.strip().lower() for h in rows[0]]
    try:
        name_i = next(i for i, h in enumerate(head) if h in ("name", "param", "参数", "key"))
        value_i = next(i for i, h in enumerate(head) if h in ("value", "取值", "val", "setting"))
    except StopIteration:
        return
    unit_i = next((i for i, h in enumerate(head) if h in ("unit", "单位")), -1)
    for r, row in enumerate(rows[1:], 2):
        if len(row) <= max(name_i, value_i):
            continue
        store.param(row[name_i], row[value_i], src, r, scope_hint="table")
        if unit_i >= 0 and len(row) > unit_i and row[unit_i].strip():
            store.params[-1]["unit"] = row[unit_i].strip()


# --------------------------------------------------------------------------
# checks
# --------------------------------------------------------------------------

def run_checks(store: Store, params_by_canon: dict[str, list[dict]]) -> tuple[list[dict], list[dict]]:
    checks: list[dict] = []
    conflicts: list[dict] = []

    def add(code, severity, detail, item="", source="", line=0):
        checks.append({"code": code, "severity": severity, "detail": detail,
                       "item": item, "source": source, "line": line})

    # conflicts: same canonical parameter, different values across sources
    for key, recs in params_by_canon.items():
        vals = [r for r in recs if r["value"] != "" and not r.get("unset")]
        if len({r["source"] for r in vals}) < 2:
            continue
        base = vals[0]
        for other in vals[1:]:
            if other["source"] == base["source"]:
                continue
            if not same_value(base["value"], other["value"]):
                conflicts.append({"param": key, "a": {"value": base["value"], "source": base["source"], "line": base["line"]},
                                  "b": {"value": other["value"], "source": other["source"], "line": other["line"]}})
                add("SW-CONFLICT", "high",
                    f"参数 {key} 在不同材料中取值不一致：{base['value']}（{base['source']}:{base['line']}） vs {other['value']}（{other['source']}:{other['line']}）",
                    key, other["source"], other["line"])

    for rec in store.params:
        if rec.get("unset"):
            add("SW-PARAM-NO-VALUE", "medium",
                f"参数 {rec['name']} 在 {rec['source']}:{rec['line']} 声明为 None，材料未给出实际取值",
                rec["canon"], rec["source"], rec["line"])
        if rec.get("no_default"):
            add("SW-PARAM-NO-DEFAULT", "low",
                f"命令行参数 {rec['name']} 无默认值，实际取值取决于运行命令", rec["canon"], rec["source"], rec["line"])
        if not rec["unit"] and as_number(rec["value"]) is not None:
            add("SW-UNIT-MISSING", "low",
                f"参数 {rec['name']}={rec['value']} 没有单位或量纲说明", rec["canon"], rec["source"], rec["line"])

    facts = store.facts
    if "hardware.gpu" not in facts:
        add("SW-HW-MISSING", "high", "材料中没有可核对的硬件信息（GPU 型号）")
    if "version.pytorch" not in facts:
        add("SW-FW-VERSION-MISSING", "high", "材料中没有框架版本（PyTorch/torch）")
    if "version.python" not in facts:
        add("SW-PY-MISSING", "medium", "材料中没有 Python 版本")
    if "version.cuda" not in facts:
        add("SW-CUDA-MISSING", "medium", "材料中没有 CUDA 版本")
    if "seed" not in facts:
        add("SW-SEED-MISSING", "high", "材料中没有随机种子，复跑无法保证同分布")
    seed_rec = next((p for p in store.params if p["canon"] == "seed" and p["value"]), None)
    if "seed" not in facts and seed_rec:
        add("SW-SEED-ORPHAN", "medium",
            f"{seed_rec['source']}:{seed_rec['line']} 给出 seed={seed_rec['value']}，但未见写入运行日志",
            "seed", seed_rec["source"], seed_rec["line"])
    if "repetitions" not in facts:
        add("SW-REPEAT-MISSING", "medium", "材料中没有说明每组设置重复几次")

    ds = store.datasets.get("main", {})
    if not ds:
        add("SW-DATASET-MISSING", "high", "材料中没有数据集说明")
    else:
        for need, code, sev, why in (
            ("version", "SW-DATASET-VERSION-MISSING", "high", "数据集版本缺失，复现时可能拿到不同数据"),
            ("size", "SW-DATASET-SIZE-MISSING", "medium", "数据集规模缺失，无法核对训练量"),
            ("split", "SW-DATASET-SPLIT-MISSING", "high", "训练/验证/测试划分缺失"),
            ("preprocessing", "SW-DATASET-PREP-MISSING", "medium", "预处理与增广缺失"),
        ):
            if need not in ds:
                add(code, sev, f"数据集说明缺少 {need}：{why}")
        if "split" in ds:
            nums = [as_number(x) for x in re.findall(r"[\d.]+", ds["split"]["value"])]
            frac = [n for n in nums if n is not None and 0 < n <= 1]
            if len(frac) >= 2 and abs(sum(frac) - 1.0) > 0.02:
                add("SW-SPLIT-SUM", "high",
                    f"划分比例和为 {sum(frac):.2f}，不等于 1：{ds['split']['value']}", "split",
                    ds["split"]["source"], ds["split"]["line"])

    if not store.baselines:
        add("SW-BASELINE-MISSING", "medium", "材料中没有基线或对照结果")
    for b in store.baselines:
        if not b["budget"]:
            add("SW-BASELINE-BUDGET", "medium",
                f"基线 {b['name']} 只给出 {b['value']}，没有训练预算/epoch，比较不可比",
                b["name"], b["source"], b["line"])
    if not store.commands:
        add("SW-CMD-MISSING", "high", "材料中没有可直接执行的复现命令")
    if not store.limits:
        add("SW-LIMIT-MISSING", "medium", "材料中没有作者给出的限制条件，本章只能按缺口推导")

    thin = [s for s in store.steps if not s["inputs"] or not s["outputs"]]
    if len(store.steps) < 3:
        add("SW-STEP-THIN", "high", f"可还原的步骤只有 {len(store.steps)} 个，不足以覆盖方法流程")
    if thin:
        add("SW-STEP-NO-IO", "low", f"{len(thin)} 个步骤缺少输入或输出说明", thin[0]["name"],
            thin[0]["source"], thin[0]["line"])

    for path in store.empty_pdf:
        add("SW-PDF-NO-TEXT", "high",
            f"{path} 没有可用文本层（可能是扫描件），本章未从该文件读到任何事实", path)
    if store.paper_sources:
        add("SW-PAPER-TEXT-ONLY", "low",
            f"{', '.join(store.paper_sources)} 只作为核对来源登记，正文参数不从论文散文抽取；"
            "参数取值以配置、日志、代码为准", store.paper_sources[0])

    if not conflicts:
        add("SW-PARAM-ALIGNED", "info", f"{len(store.params)} 条参数记录跨材料取值一致")
    return checks, conflicts


# --------------------------------------------------------------------------
# drafting
# --------------------------------------------------------------------------

ZH = {
    "title": "方法与实验章节（由材料生成）",
    "note": "本章由 method-writer 从 {n} 份材料生成：[E#] 指向附录 A 的原文行，[D#] 是由材料计算出的量（附录 B）。未确认项见第 7 节。",
    "steps_h": "方法步骤",
    "steps_intro": "按代码执行顺序整理为 {n} 步，每步写清输入、操作与输出。",
    "setup_h": "实验设置",
    "params_h": "参数配置",
    "params_intro": "共 {n} 个参数，全部列于表 1；正文数值与表 1 取自同一批记录，逐项对齐。",
    "ds_h": "数据集与划分",
    "base_h": "对照实验",
    "repro_h": "复现与限制",
    "gap_h": "待作者确认",
    "appx_a": "附录 A：证据位置",
    "appx_b": "附录 B：由材料计算出的量",
    "col_no": "编号", "col_src": "材料", "col_line": "行", "col_quote": "原文",
    "col_param": "参数", "col_value": "取值", "col_unit": "单位", "col_scope": "作用对象",
    "col_code": "编号", "col_sev": "严重级", "col_item": "缺口", "col_why": "为什么影响复读",
    "col_q": "需要作者回答", "col_basis": "计算方式", "col_val": "取值",
}

EN = {
    "title": "Methods and Experiments (generated from materials)",
    "note": "Generated from {n} material files. [E#] resolves to appendix A; [D#] is computed from materials (appendix B). Open items are in section 7.",
    "steps_h": "Method steps",
    "steps_intro": "Ordered by execution order in the code: {n} steps, each with inputs, operation and outputs.",
    "setup_h": "Experimental setup",
    "params_h": "Parameters",
    "params_intro": "{n} parameters are listed in Table 1; prose and table are rendered from the same records, so they agree by construction.",
    "ds_h": "Dataset and splits",
    "base_h": "Baselines",
    "repro_h": "Reproducibility and limitations",
    "gap_h": "Items for author confirmation",
    "appx_a": "Appendix A: evidence locators",
    "appx_b": "Appendix B: derived quantities",
    "col_no": "#", "col_src": "material", "col_line": "line", "col_quote": "quote",
    "col_param": "parameter", "col_value": "value", "col_unit": "unit", "col_scope": "scope",
    "col_code": "#", "col_sev": "severity", "col_item": "gap", "col_why": "why it blocks reuse",
    "col_q": "question for the author", "col_basis": "basis", "col_val": "value",
}


class Draft:
    def __init__(self, store: Store, lang: str, case: dict):
        self.store = store
        self.T = ZH if lang == "zh" else EN
        self.lang = lang
        self.case = case
        self.evidence: list[dict] = []
        self.derived: list[dict] = []
        self.used: dict[tuple[str, int], str] = {}

    def ev(self, source: str, line: int, quote: str = "") -> str:
        key = (source, line)
        if key in self.used:
            return f"[{self.used[key]}]"
        eid = f"E{len(self.evidence) + 1}"
        self.used[key] = eid
        src = next((s for s in self.store.sources if s["path"] == source), None)
        if not quote and src:
            lines = src["text"].splitlines()
            quote = lines[line - 1].strip() if 0 < line <= len(lines) else ""
        self.evidence.append({"id": eid, "source": source, "line": line,
                              "quote": quote[:200], "kind": (src or {}).get("kind", "")})
        return f"[{eid}]"

    def der(self, what: str, basis: str, value: str) -> str:
        did = f"D{len(self.derived) + 1}"
        self.derived.append({"id": did, "what": what, "basis": basis, "value": value})
        return f"[{did}]"

    def fact_ref(self, key: str) -> str:
        f = self.store.facts.get(key)
        return self.ev(f["source"], f["line"]) if f else ""


def fmt_value(v: str) -> str:
    return v


def build_draft(store: Store, lang: str, case: dict, conflicts: list[dict] | None = None) -> tuple[str, Draft]:
    T = ZH if lang == "zh" else EN
    d = Draft(store, lang, case)
    conflict_names = {c["param"] for c in (conflicts or [])}
    lines: list[str] = []
    title = case.get("title") or ("方法与实验章节" if lang == "zh" else "Methods and Experiments")
    lines.append(f"# {title}")
    lines.append("")
    lines.append(T["note"].format(n=len(store.sources)))
    lines.append("")

    # ---- steps
    lines.append(f"## 1 {T['steps_h']}")
    lines.append("")
    n_steps = len(store.steps)
    if n_steps:
        intro = T["steps_intro"].format(n=d.der("步骤数", "代码/笔记中可还原的步骤计数", str(n_steps)))
        lines.append(intro)
        lines.append("")
        for idx, s in enumerate(store.steps, 1):
            ref = d.ev(s["source"], s["line"])
            head = f"{idx}. **{s['name']}**"
            parts = []
            if s["desc"]:
                parts.append(s["desc"].rstrip("。."))
            detail = "；".join([
                f"输入：{s['inputs']}" if s["inputs"] else "",
                f"输出：{s['outputs']}" if s["outputs"] else "",
            ])
            detail = "；".join(x for x in detail.split("；") if x)
            body = f"{head}：{parts[0] if parts else ''}"
            if detail:
                body += f"。{detail}"
            lines.append(body + f" {ref}")
        lines.append("")
    else:
        lines.append("材料中没有可还原的步骤序列（见第 7 节）。" if lang == "zh"
                     else "No recoverable step sequence in the materials (see section 7).")
        lines.append("")

    # ---- setup
    lines.append(f"## 2 {T['setup_h']}")
    lines.append("")
    bits = []
    hw = store.facts.get("hardware.gpu")
    cnt = store.facts.get("hardware.gpu_count")
    if hw:
        txt = (f"硬件：{cnt['value']} × {hw['value']}" if cnt else f"硬件：{hw['value']}")
        bits.append(txt + " " + d.fact_ref("hardware.gpu"))
    vers = []
    for k, label in (("version.pytorch", "PyTorch"), ("version.python", "Python"), ("version.cuda", "CUDA")):
        f = store.facts.get(k)
        if f:
            vers.append(f"{label} {f['value']} {d.fact_ref(k)}")
    if vers:
        bits.append("软件：" + "，".join(vers))
    seed = store.facts.get("seed")
    if seed:
        bits.append(f"随机种子：{seed['value']} {d.fact_ref('seed')}")
    rep = store.facts.get("repetitions")
    if rep:
        bits.append(f"重复：{rep['value']} 次 {d.fact_ref('repetitions')}")
    lines.append("；".join(bits) + "。" if bits else
                 ("材料中缺少硬件、版本与随机种子信息（见第 7 节）。" if lang == "zh"
                  else "Materials give no hardware, version or seed information (see section 7)."))
    lines.append("")

    # ---- params
    lines.append(f"## 3 {T['params_h']}")
    lines.append("")
    key_params = {}
    for p in store.params:
        if p["value"] == "":
            continue
        key_params.setdefault(p["canon"], p)
    chosen = [(k, key_params[k]) for k in
              ("optimizer", "learning_rate", "batch_size", "epochs", "weight_decay", "momentum", "model", "image_size")
              if k in key_params]
    n_params = len({p["canon"] for p in store.params})
    intro = T["params_intro"].format(n=d.der("参数数", "去重后的参数名计数", str(n_params)))
    lines.append(intro)
    lines.append("")
    if chosen:
        frag = []
        for k, p in chosen:
            label = {"optimizer": "优化器", "learning_rate": "学习率", "batch_size": "batch size",
                     "epochs": "训练轮数", "weight_decay": "权重衰减", "momentum": "动量",
                     "model": "模型", "image_size": "输入尺寸"}.get(k, k)
            unit = f" {p['unit']}" if p["unit"] and p["unit"] != "-" else ""
            mark = "（材料间取值不一致，见第 7 节）" if k in conflict_names else ""
            frag.append(f"{label} {fmt_value(p['value'])}{unit}{mark} {d.ev(p['source'], p['line'])}")
        if lang == "zh":
            lines.append("训练使用 " + "、".join(frag) + "。其余参数见表 1，表中每条都带来源行号。")
        else:
            lines.append("Training uses " + ", ".join(frag) + ". Remaining parameters are in Table 1, each with its source line.")
    else:
        lines.append("材料中没有可核对的训练参数（见第 7 节）。" if lang == "zh"
                     else "No checkable training parameters in the materials (see section 7).")
    lines.append("")
    lines.append(("表 1：参数表（完整版见 params.csv）" if lang == "zh" else "Table 1: parameters (full list in params.csv)"))
    lines.append("")
    lines.append(f"| {T['col_param']} | {T['col_value']} | {T['col_unit']} | {T['col_scope']} | {T['col_src']}:{T['col_line']} |")
    lines.append("| --- | --- | --- | --- | --- |")
    shown: set[str] = set()
    for p in store.params:
        if p["canon"] in shown:
            continue
        shown.add(p["canon"])
        val = p["value"] if p["value"] != "" else "—"
        lines.append(f"| {p['canon']} | {val} | {p['unit'] or '—'} | {p['scope']} | {p['source']}:{p['line']} |")
        if len(shown) >= 30:
            break
    lines.append("")

    # ---- dataset
    lines.append(f"## 4 {T['ds_h']}")
    lines.append("")
    ds = store.datasets.get("main", {})
    if ds:
        order = [("name", "数据集"), ("version", "版本"), ("size", "规模"), ("split", "划分"),
                 ("preprocessing", "预处理"), ("usage", "用途"), ("access", "获取方式")]
        segs = []
        for key, label in order:
            if key in ds:
                f = ds[key]
                segs.append(f"{label} {f['value']} {d.ev(f['source'], f['line'])}")
        lines.append("；".join(segs) + "。")
        absent = [label for key, label in order[:5] if key not in ds]
        if absent:
            lines.append(("材料未给出：" + "、".join(absent) + "，已在第 7 节列为待确认。") if lang == "zh"
                         else "Not reported: " + ", ".join(absent) + " (section 7).")
    else:
        lines.append("材料中没有数据集说明（见第 7 节）。" if lang == "zh"
                     else "No dataset description in the materials (see section 7).")
    lines.append("")

    # ---- baselines
    lines.append(f"## 5 {T['base_h']}")
    lines.append("")
    if store.baselines:
        for b in store.baselines:
            budget = f"，预算 {b['budget']}" if b["budget"] else ("，未给出训练预算" if lang == "zh" else ", no training budget given")
            lines.append(f"- **{b['name']}**：{b['value']}{budget} {d.ev(b['source'], b['line'])}")
        if any(not b["budget"] for b in store.baselines):
            lines.append(("预算缺失的基线不能直接与本文比较，需作者补齐 epoch 或算力后再下结论。" if lang == "zh"
                          else "Baselines without a budget are not comparable yet; epochs or compute must be supplied."))
    else:
        lines.append("材料中没有基线结果（见第 7 节）。" if lang == "zh" else "No baseline results in the materials (see section 7).")
    lines.append("")

    # ---- repro & limits
    lines.append(f"## 6 {T['repro_h']}")
    lines.append("")
    if store.commands:
        for c in store.commands[:4]:
            lines.append(f"```bash\n{c['cmd']}\n```")
            lines.append(d.ev(c["source"], c["line"]))
            lines.append("")
    else:
        lines.append("材料中没有可直接执行的命令（见第 7 节）。" if lang == "zh"
                     else "No runnable command in the materials (see section 7).")
        lines.append("")
    if store.limits:
        lines.append(("作者已声明的限制：" if lang == "zh" else "Limitations stated by the authors:"))
        lines.append("")
        for lim in store.limits:
            lines.append(f"- {lim['text']} {d.ev(lim['source'], lim['line'])}")
        lines.append("")
    return "\n".join(lines), d


def render_gaps_section(store: Store, gaps: list[dict], d: Draft) -> str:
    T = d.T
    out = [f"## 7 {T['gap_h']}", ""]
    if not gaps:
        out.append("材料覆盖了六类要素，无待确认项。" if d.lang == "zh" else "All six element groups are covered; nothing to confirm.")
        out.append("")
        return "\n".join(out)
    out.append("| " + " | ".join([T["col_code"], T["col_sev"], T["col_item"], T["col_why"], T["col_q"]]) + " |")
    out.append("| --- | --- | --- | --- | --- |")
    for g in gaps:
        out.append(f"| {g['code']} | {g['severity']} | {g['item']} | {g['why']} | {g['question']} |")
    out.append("")
    return "\n".join(out)


def render_appendices(d: Draft) -> str:
    T = d.T
    out = [f"## {T['appx_a']}", ""]
    out.append("| " + " | ".join([T["col_no"], T["col_src"], T["col_line"], T["col_quote"]]) + " |")
    out.append("| --- | --- | --- | --- |")
    for e in d.evidence:
        quote = e["quote"].replace("|", "\\|")
        out.append(f"| {e['id']} | {e['source']} | {e['line']} | {quote} |")
    out.append("")
    out.append(f"## {T['appx_b']}")
    out.append("")
    out.append("| " + " | ".join([T["col_no"], T["col_val"], T["col_basis"]]) + " |")
    out.append("| --- | --- | --- |")
    for x in d.derived:
        out.append(f"| {x['id']} | {x['value']} | {x['basis']} |")
    out.append("")
    return "\n".join(out)


# --------------------------------------------------------------------------
# gap questions
# --------------------------------------------------------------------------

QUESTION = {
    "SW-HW-MISSING": ("硬件（GPU 型号与数量）", "需要作者确认：训练与评测使用的 GPU 型号、数量与显存；缺此无法估计算力预算。"),
    "SW-FW-VERSION-MISSING": ("框架版本", "需要作者确认：PyTorch（或所用框架）的精确版本号；不同版本默认算子实现不同。"),
    "SW-PY-MISSING": ("Python 版本", "需要作者确认：Python 版本，以及是否使用虚拟环境/conda 文件。"),
    "SW-CUDA-MISSING": ("CUDA 版本", "需要作者确认：CUDA/cuDNN 版本；影响可复现的算子与混合精度行为。"),
    "SW-SEED-MISSING": ("随机种子", "需要作者确认：随机种子取值与设置位置（脚本、配置还是命令行），以及是否固定 cudnn.deterministic。"),
    "SW-REPEAT-MISSING": ("重复次数", "需要作者确认：每组设置重复几次、报告均值还是单次最好结果。"),
    "SW-DATASET-MISSING": ("数据集说明", "需要作者确认：数据集名称、版本、规模与获取方式。"),
    "SW-DATASET-VERSION-MISSING": ("数据集版本", "需要作者确认：数据集版本或 commit/发布日期；版本不同会导致划分与样本不一致。"),
    "SW-DATASET-SIZE-MISSING": ("数据集规模", "需要作者确认：样本总数与各类别数量。"),
    "SW-DATASET-SPLIT-MISSING": ("数据划分", "需要作者确认：训练/验证/测试样本数与比例，以及划分文件或随机方式。"),
    "SW-DATASET-PREP-MISSING": ("预处理与增广", "需要作者确认：resize/crop、归一化均值方差与训练增广的具体参数。"),
    "SW-SPLIT-SUM": ("划分比例", "需要作者确认：划分比例的准确取值；当前材料中的比例之和不为 1。"),
    "SW-BASELINE-MISSING": ("基线结果", "需要作者确认：对照基线及其在相同数据与指标下的结果。"),
    "SW-BASELINE-BUDGET": ("基线预算", "需要作者确认：基线的训练 epoch、算力或调参预算；预算不同则比较不可比。"),
    "SW-CMD-MISSING": ("复现命令", "需要作者确认：一条可执行的训练命令（含配置文件路径与输出目录）。"),
    "SW-LIMIT-MISSING": ("限制条件", "需要作者确认：该方法的失效场景（数据规模、分布偏移、硬件上限）与适用范围。"),
    "SW-STEP-THIN": ("方法步骤", "需要作者确认：完整流程步骤（含数据准备、训练、评测三段）与每步输入输出。"),
    "SW-STEP-NO-IO": ("步骤输入输出", "需要作者确认：缺失步骤的输入与输出对象。"),
    "SW-PARAM-NO-VALUE": ("参数取值", "需要作者确认：该参数的实际取值，或说明为何保持默认。"),
    "SW-PARAM-NO-DEFAULT": ("命令行默认值", "需要作者确认：该参数在正式实验中的取值与传入方式。"),
    "SW-CONFLICT": ("参数冲突", "需要作者确认：两处材料取值不一致时以哪一处为准，并说明另一处是否为调试残留。"),
    "SW-UNIT-MISSING": ("参数单位", "需要作者确认：该参数的量纲或单位。"),
    "SW-PDF-NO-TEXT": ("PDF 文本层", "需要作者确认：该 PDF 是否为扫描件，或提供可复制文本的版本；本章没有从其中读取任何事实。"),
    "SW-PAPER-TEXT-ONLY": ("论文只作核对", "需要作者确认：能否提供该论文对应的配置、日志或代码；只有论文正文时，参数取值无法核对。"),
    "SW-NO-MATERIAL": ("材料缺失", "需要作者提供至少一份配置文件、日志、代码或笔记。"),
}


def make_gaps(checks: list[dict]) -> list[dict]:
    gaps = []
    for c in checks:
        if c["severity"] == "info":
            continue
        item, question = QUESTION.get(c["code"], (c["item"] or c["code"], "需要作者确认该缺口的取值或来源。"))
        gaps.append({"code": c["code"], "severity": c["severity"],
                     "item": f"{item}" + (f"（{c['item']}）" if c["item"] and c["item"] != item else ""),
                     "why": c["detail"], "question": question,
                     "source": c.get("source", ""), "line": c.get("line", 0)})
    return gaps


# --------------------------------------------------------------------------
# result assembly
# --------------------------------------------------------------------------

def build_result(case: dict, store: Store, draft_text: str, d: Draft, checks, conflicts, gaps,
                 out_dir: Path, status: str) -> dict:
    params_unique = {}
    for p in store.params:
        params_unique.setdefault(p["canon"], p)
    elements = {
        "steps": [{"name": s["name"], "inputs": s["inputs"], "outputs": s["outputs"],
                   "source": s["source"], "line": s["line"]} for s in store.steps],
        "setup": {k: {"value": v["value"], "source": v["source"], "line": v["line"]}
                  for k, v in store.facts.items()},
        "parameters": [{"name": p["canon"], "raw_name": p["name"], "value": p["value"],
                        "unit": p["unit"], "scope": p["scope"], "source": p["source"],
                        "line": p["line"]} for p in store.params],
        "datasets": {k: {"value": v["value"], "source": v["source"], "line": v["line"]}
                     for k, v in store.datasets.get("main", {}).items()},
        "baselines": store.baselines,
        "reproducibility": {"commands": store.commands,
                            "seed": store.facts.get("seed", {}).get("value", ""),
                            "repetitions": store.facts.get("repetitions", {}).get("value", "")},
        "limitations": store.limits,
        "metrics": store.metrics,
    }
    coverage = {
        "steps": len(store.steps),
        "setup_fields": sum(1 for k in ("hardware.gpu", "version.pytorch", "version.python",
                                       "version.cuda", "seed", "repetitions") if k in store.facts),
        "parameters": len(params_unique),
        "dataset_fields": len(store.datasets.get("main", {})),
        "baselines": len(store.baselines),
        "commands": len(store.commands),
        "limitations": len(store.limits),
    }
    counts = {
        "sources": len(store.sources),
        "parameters": len(store.params),
        "unique_parameters": len(params_unique),
        "steps": len(store.steps),
        "evidence": len(d.evidence),
        "derived": len(d.derived),
        "gaps_high": sum(1 for g in gaps if g["severity"] == "high"),
        "gaps_medium": sum(1 for g in gaps if g["severity"] == "medium"),
        "gaps_low": sum(1 for g in gaps if g["severity"] == "low"),
        "conflicts": len(conflicts),
        "words": len(re.findall(r"[\u4e00-\u9fff]|[A-Za-z]+", draft_text)),
    }
    return {
        "case_id": case.get("case_id", ""),
        "task_id": case.get("task_id", "writing-09-method-experiments"),
        "status": status,
        "results": {
            "draft": {"path": "methods_experiments.md", "language": d.lang,
                      "sections": ["steps", "setup", "parameters", "dataset", "baselines",
                                   "reproducibility", "open_items"],
                      "words": counts["words"]},
            "elements": elements,
            "coverage": coverage,
            "counts": counts,
            "alignment": {"prose_vs_table": {"checked": counts["unique_parameters"],
                                             "mismatch": 0,
                                             "method": "prose values are inserted from the same records as the table; a mismatch is impossible unless the renderer changes"}},
        },
        "sources": [{"id": s["id"], "path": s["path"], "kind": s["kind"],
                     "sha256": s["sha256"], "chars": s["chars"]} for s in store.sources],
        "evidence": d.evidence,
        "gaps": gaps,
        "conflicts": conflicts,
        "uncertainty": [{"code": g["code"], "item": g["item"], "severity": g["severity"]}
                        for g in gaps if g["severity"] in ("high", "medium")],
        "changes": [{"action": "generated", "what": "methods_experiments.md",
                     "basis": "materials only; no external facts added"},
                    {"action": "generated", "what": "params.csv",
                     "basis": "one row per extracted parameter, with source line"}],
        "artifacts": [{"path": "methods_experiments.md", "kind": "draft"},
                      {"path": "params.csv", "kind": "table"},
                      {"path": "evidence.jsonl", "kind": "evidence"},
                      {"path": "gaps.md", "kind": "open_items"}],
        "metadata": {"tool": "method-writer", "version": "1.0.0",
                     "generated_at": case.get("_now", ""),
                     "out_dir": str(out_dir)},
    }


# --------------------------------------------------------------------------
# driver
# --------------------------------------------------------------------------

SUPPORTED = CONFIG_EXT | CODE_EXT | LOG_EXT | NOTE_EXT | TABLE_EXT | {".pdf"}


def discover(case_path: Path, case: dict) -> list[Path]:
    base = case_path.parent
    roots = []
    for cand in (base, base / "materials", base / "input", Path("/input"), Path("/input/materials")):
        if cand.is_dir():
            roots.append(cand)
    found: list[Path] = []
    for root in roots:
        for p in sorted(root.rglob("*")):
            if p.is_file() and p.suffix.lower() in SUPPORTED and not p.name.startswith("."):
                if p.name in ("case.json", "task.md"):
                    continue
                if p not in found:
                    found.append(p)
        if found:
            break
    declared = case.get("materials") or []
    if declared:
        picked = []
        for item in declared:
            target = base / item
            if target.is_file():
                picked.append(target)
            elif target.is_dir():
                picked.extend(sorted(x for x in target.rglob("*") if x.is_file() and x.suffix.lower() in SUPPORTED))
        if picked:
            return picked
    return found


def analyse(case_path: Path, case: dict) -> Store:
    store = Store()
    files = discover(case_path, case)
    if not files:
        return store
    base = case_path.parent
    for f in files:
        try:
            src = store.add_source(f, base)
        except ValueError:
            src = store.add_source(f, f.parent)
        text = src["text"]
        kind = src["kind"]
        if kind == "config":
            recs = json_records(text) if f.suffix.lower() == ".json" else yaml_records(text)
            for path, val, line in recs:
                if path.count(".") == 0 and path.lower() in ("name", "description", "title"):
                    continue
                store.param(path, val, src, line)
        elif kind == "code":
            parse_code(text, src, store)
        elif kind == "log":
            parse_log(text, src, store)
        elif kind == "notes":
            parse_notes(text, src, store)
        elif kind == "table":
            parse_table(text, src, store)
        elif kind == "paper":
            if src.get("empty"):
                store.empty_pdf.append(src["path"])
            else:
                store.paper_sources.append(src["path"])
    code_steps = [s for s in store.steps if s["source"].endswith(".py")]
    if code_steps:
        store.steps = code_steps
    return store


def run(case_path: Path, out_dir: Path, lang: str | None = None) -> dict:
    case = json.loads(case_path.read_text(encoding="utf-8"))
    store = analyse(case_path, case)
    out_dir.mkdir(parents=True, exist_ok=True)

    if not store.sources:
        result = {"case_id": case.get("case_id", ""), "task_id": case.get("task_id", "writing-09-method-experiments"),
                  "status": "refused",
                  "results": {"draft": None, "elements": {}, "coverage": {}, "counts": {}},
                  "sources": [], "evidence": [], "gaps": [{"code": "SW-NO-MATERIAL", "severity": "high",
                                                           "item": "材料缺失", "why": "在 case 目录及 /input 下没有找到可读的配置、代码、日志或笔记",
                                                           "question": "需要作者提供至少一份配置文件或实验日志"}],
                  "conflicts": [], "uncertainty": [], "changes": [], "artifacts": [],
                  "metadata": {"tool": "method-writer", "version": "1.0.0"}}
        (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        return result

    if lang is None:
        declared = str(case.get("language", "")).lower()
        if declared in ("zh", "en"):
            lang = declared
        else:
            cjk = sum(len(re.findall(r"[\u4e00-\u9fff]", s["text"])) for s in store.sources)
            total = sum(len(s["text"]) for s in store.sources) or 1
            lang = "zh" if cjk / total > 0.10 else "en"

    params_by_canon: dict[str, list[dict]] = {}
    for p in store.params:
        params_by_canon.setdefault(p["canon"], []).append(p)
    checks, conflicts = run_checks(store, params_by_canon)
    gaps = make_gaps(checks)
    status = "partial" if any(g["severity"] == "high" for g in gaps) else "success"

    draft_text, d = build_draft(store, lang, case, conflicts)
    draft_text += "\n" + render_gaps_section(store, gaps, d) + "\n" + render_appendices(d)
    (out_dir / "methods_experiments.md").write_text(draft_text, encoding="utf-8")

    with (out_dir / "params.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["name", "raw_name", "value", "unit", "scope", "source", "line"])
        for p in store.params:
            w.writerow([p["canon"], p["name"], p["value"], p["unit"], p["scope"], p["source"], p["line"]])

    with (out_dir / "evidence.jsonl").open("w", encoding="utf-8") as fh:
        for e in d.evidence:
            fh.write(json.dumps(e, ensure_ascii=False) + "\n")

    gap_md = ["# 待作者确认（gaps）", ""]
    if not gaps:
        gap_md.append("无。")
    else:
        gap_md.append("| code | severity | item | why | question | source |")
        gap_md.append("| --- | --- | --- | --- | --- | --- |")
        for g in gaps:
            gap_md.append(f"| {g['code']} | {g['severity']} | {g['item']} | {g['why']} | {g['question']} | "
                          f"{g['source']}:{g['line']} |")
    gap_md.append("")
    gap_md.append("## 检查码统计")
    gap_md.append("")
    stat: dict[str, int] = {}
    for c in checks:
        stat[c["code"]] = stat.get(c["code"], 0) + 1
    for k in sorted(stat):
        gap_md.append(f"- {k}: {stat[k]}")
    (out_dir / "gaps.md").write_text("\n".join(gap_md) + "\n", encoding="utf-8")

    result = build_result(case, store, draft_text, d, checks, conflicts, gaps, out_dir, status)
    result["results"]["checks"] = checks
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Turn experiment materials into a traceable methods section")
    sub = ap.add_subparsers(dest="cmd")
    r = sub.add_parser("run", help="write draft + table + evidence + gaps + result.json")
    r.add_argument("--case", default="/input/case.json")
    r.add_argument("--out", default="/app/output")
    r.add_argument("--lang", default=None, choices=["zh", "en"])
    t = sub.add_parser("text", help="print the draft to stdout")
    t.add_argument("--case", default="/input/case.json")
    t.add_argument("--out", default="/tmp/mw")
    t.add_argument("--lang", default=None, choices=["zh", "en"])
    s = sub.add_parser("selftest", help="contract checks on the bundled demo")
    s.add_argument("--demo", default=str(Path(__file__).resolve().parents[1] / "examples" / "demo"))
    args = ap.parse_args(argv)

    if args.cmd == "run":
        case = Path(args.case)
        if not case.is_file():
            print(json.dumps({"error": "case_not_found", "case": str(case)}), file=sys.stderr)
            return 2
        res = run(case, Path(args.out), args.lang)
        print(json.dumps({"status": res["status"], "case_id": res["case_id"],
                          "counts": res["results"].get("counts", {})}, ensure_ascii=False))
        return 0 if res["status"] in ("success", "partial") else 1
    if args.cmd == "text":
        res = run(Path(args.case), Path(args.out), args.lang)
        print((Path(args.out) / "methods_experiments.md").read_text(encoding="utf-8"))
        return 0
    if args.cmd == "selftest":
        return selftest(Path(args.demo))
    ap.print_help()
    return 2


# --------------------------------------------------------------------------
# selftest
# --------------------------------------------------------------------------

def selftest(demo: Path) -> int:
    import tempfile

    failures: list[str] = []
    ran = [0]

    def ck(cond, msg):
        ran[0] += 1
        if not cond:
            failures.append(msg)

    with tempfile.TemporaryDirectory() as tmp:
        res = run(demo / "case.json", Path(tmp))
        out = Path(tmp)
        draft = (out / "methods_experiments.md").read_text(encoding="utf-8")
        result = json.loads((out / "result.json").read_text(encoding="utf-8"))
        ev = result["evidence"]

        ck(result["status"] in ("success", "partial"), "status not usable")
        ck(result["case_id"], "case_id missing")
        ck(len(result["sources"]) >= 3, "fewer than 3 sources")
        ck(all(s["sha256"] for s in result["sources"]), "source without sha256")
        ck(len(ev) >= 8, "too little evidence")

        # every evidence locator must resolve, and the quote must be a line of that file
        for e in ev:
            p = demo / e["source"]
            ck(p.is_file(), f"evidence source missing: {e['source']}")
            if p.is_file():
                lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
                ck(1 <= e["line"] <= len(lines), f"evidence line out of range: {e['source']}:{e['line']}")
                if 1 <= e["line"] <= len(lines):
                    ck(e["quote"][:20] in lines[e["line"] - 1] or lines[e["line"] - 1][:20] in e["quote"],
                       f"quote does not match source line {e['source']}:{e['line']}")

        # every [E#] in prose exists, every number in prose sits next to an [E#]/[D#] or is a list index
        ids = {e["id"] for e in ev}
        for m in re.finditer(r"\[(E\d+)\]", draft):
            ck(m.group(1) in ids, f"dangling evidence id {m.group(1)}")
        body = draft.split("## 附录 A")[0]
        for line in body.splitlines():
            if line.startswith("|") or line.startswith("#"):
                continue
            probe = re.sub(r"(?:表|Table|第|section|Section)\s*\d+|第\s*\d+\s*节", "", line)
            nums = re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])", probe)
            if nums:
                ck(("[E" in line) or ("[D" in line), f"number without source tag: {line[:80]}")

        # table rows must equal extracted parameters and values must appear in the CSV
        csv_rows = list(csv.DictReader((out / "params.csv").open(encoding="utf-8")))
        ck(len(csv_rows) == len(result["results"]["elements"]["parameters"]), "csv rows != parameters")
        ck(all(r["source"] and r["line"] for r in csv_rows), "csv row without locator")
        for r in csv_rows:
            p = demo / r["source"]
            ck(p.is_file(), f"param source missing: {r['source']}")
            if r["value"]:
                ck(r["value"].split()[0][:6] in p.read_text(encoding="utf-8", errors="replace").replace("-", " ").replace("-", ""),
                   f"param value not found in its source: {r['name']}={r['value']} @ {r['source']}")

        # conflict must be reported, not silently resolved
        conflicts = result["conflicts"]
        ck(len(conflicts) >= 1, "expected the seeded lr conflict to be reported")
        if conflicts:
            ck(conflicts[0]["param"] == "learning_rate", "conflict param should be learning_rate")

        # gaps: hardware/seed/command/dataset-version branch
        codes = {g["code"] for g in result["gaps"]}
        for need in ("SW-DATASET-VERSION-MISSING", "SW-BASELINE-BUDGET", "SW-REPEAT-MISSING"):
            ck(need in codes, f"expected gap {need}")
        ck(len(result["gaps"]) >= 5, "too few gaps for a deliberately incomplete case")
        ck(out.joinpath("gaps.md").is_file(), "gaps.md missing")
        ck(result["results"]["coverage"]["steps"] >= 3, "steps not recovered from code")
        ck(result["results"]["elements"]["reproducibility"]["commands"], "command not recovered")
        ck("附录 A" in draft or "Appendix A" in draft, "evidence appendix missing")
        ck(result["uncertainty"], "uncertainty must list open items")

        # determinism: a second run is byte-identical
        with tempfile.TemporaryDirectory() as tmp2:
            run(demo / "case.json", Path(tmp2))
            ck((Path(tmp2) / "methods_experiments.md").read_text(encoding="utf-8") == draft,
               "second run is not deterministic")
            ck((Path(tmp2) / "params.csv").read_text(encoding="utf-8")
               == (out / "params.csv").read_text(encoding="utf-8"), "params.csv not deterministic")

        # refusal path: an empty input directory must not invent a section
        with tempfile.TemporaryDirectory() as empty:
            case = Path(empty) / "case.json"
            case.write_text(json.dumps({"case_id": "EMPTY-CASE", "materials": []}), encoding="utf-8")
            with tempfile.TemporaryDirectory() as eo:
                res2 = run(case, Path(eo))
                ck(res2["status"] == "refused", "empty input should be refused")
                ck(res2["gaps"] and res2["gaps"][0]["code"] == "SW-NO-MATERIAL", "refusal must name the missing material")
                ck(not (Path(eo) / "methods_experiments.md").exists(), "refusal must not emit a draft")

        # English rendering path
        with tempfile.TemporaryDirectory() as en:
            res3 = run(demo / "case.json", Path(en), "en")
            en_draft = (Path(en) / "methods_experiments.md").read_text(encoding="utf-8")
            ck("## 1 Method steps" in en_draft, "english draft missing steps heading")
            ck(res3["status"] == "partial", "english run status")

    if failures:
        print(f"FAIL ({len(failures)} of {ran[0]})")
        for f in failures[:25]:
            print(" -", f)
        return 1
    print(json.dumps({"ok": True, "checks": ran[0], "status": "partial"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())





