"""Shared helpers for the GreenRay tools: project path, machine name, RESULTS.md sections."""
from __future__ import annotations

import datetime as _dt
import os
import platform
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

RESULTS_HEADER = """# GreenRay results

This file is written by tools/eval_real.py and tools/bench.py. Numbers here are
measured, never typed by hand. It is the only source for any accuracy or speed
claim in the demo, the deck and the submission.

"""


def machine_name() -> str:
    """Laptop model + CPU + RAM, read from the OS (no network)."""
    model = ""
    try:
        if sys.platform.startswith("win"):
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "$c=Get-CimInstance Win32_ComputerSystem; \"$($c.Manufacturer) $($c.Model)\""],
                capture_output=True, text=True, timeout=20).stdout.strip()
            model = out
        elif sys.platform.startswith("linux"):
            dmi = Path("/sys/class/dmi/id")
            parts = [(dmi / f).read_text().strip() for f in ("sys_vendor", "product_name")
                     if (dmi / f).is_file()]
            model = " ".join(parts)
    except Exception:
        model = ""
    cpu = platform.processor() or ""
    if not cpu and Path("/proc/cpuinfo").is_file():
        m = re.search(r"model name\s*:\s*(.+)", Path("/proc/cpuinfo").read_text())
        cpu = m.group(1).strip() if m else ""
    ram = ""
    try:
        if sys.platform.startswith("win"):
            import ctypes

            class _Mem(ctypes.Structure):
                _fields_ = [("len", ctypes.c_ulong), ("load", ctypes.c_ulong),
                            ("total", ctypes.c_ulonglong), ("avail", ctypes.c_ulonglong),
                            ("tpf", ctypes.c_ulonglong), ("apf", ctypes.c_ulonglong),
                            ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong),
                            ("ave", ctypes.c_ulonglong)]
            mem = _Mem()
            mem.len = ctypes.sizeof(_Mem)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem))
            ram = f"{mem.total / 2**30:.0f} GB RAM"
        elif hasattr(os, "sysconf"):
            ram = f"{os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') / 2**30:.0f} GB RAM"
    except (ValueError, OSError):
        ram = ""
    bits = [b for b in (model or platform.node(), cpu, f"{os.cpu_count()} logical CPUs", ram,
                        f"{platform.system()} {platform.release()}") if b]
    return ", ".join(bits)


def today() -> str:
    return _dt.date.today().isoformat()


def write_section(path: Path, key: str, markdown: str) -> None:
    """Replace (or append) the block between <!-- BEGIN key --> and <!-- END key -->."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = path.read_text(encoding="utf-8") if path.is_file() else RESULTS_HEADER
    block = f"<!-- BEGIN {key} -->\n{markdown.rstrip()}\n<!-- END {key} -->"
    pattern = re.compile(rf"<!-- BEGIN {re.escape(key)} -->.*?<!-- END {re.escape(key)} -->", re.S)
    text = pattern.sub(lambda _m: block, text) if pattern.search(text) else text.rstrip() + "\n\n" + block + "\n"
    path.write_text(text, encoding="utf-8")


def percentile(values, q: float) -> float:
    vals = sorted(values)
    if not vals:
        return float("nan")
    k = (len(vals) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(vals) - 1)
    return vals[lo] + (vals[hi] - vals[lo]) * (k - lo)
