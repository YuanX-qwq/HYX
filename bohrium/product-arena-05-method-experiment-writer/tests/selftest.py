#!/usr/bin/env python3
"""Contract self-test. Delegates to the tool's own selftest so there is one
implementation, and exits non-zero on any failed assertion."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import method_writer  # noqa: E402

if __name__ == "__main__":
    sys.exit(method_writer.selftest(ROOT / "examples" / "demo"))
