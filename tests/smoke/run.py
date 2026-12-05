"""Run every smoke test and print a pass/fail table.  Usage: make smoke-test

Exit code 0 only if nothing FAILED (a KNOWN GAP does not fail the run).
"""

from __future__ import annotations

import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent

GREEN, RED, YELLOW, DIM, BOLD, RESET = (
    ("\033[32m", "\033[31m", "\033[33m", "\033[2m", "\033[1m", "\033[0m")
    if sys.stdout.isatty()
    else ("",) * 6
)


@dataclass
class Row:
    component: str
    check: str
    result: str = "PASS"
    seconds: float = 0.0
    detail: str = ""
    error: str = field(default="", repr=False)


class Collector:
    def __init__(self) -> None:
        self.rows: dict[str, Row] = {}

    def pytest_runtest_logreport(self, report):
        module, _, name = report.nodeid.partition("::")
        component = re.sub(r"^test_\d+_", "", Path(module).stem).replace("_", " ")
        check = re.sub(r"^test_", "", name).replace("_", " ")
        row = self.rows.setdefault(report.nodeid, Row(component, check))
        row.seconds += report.duration
        for key, value in report.user_properties:
            if key == "detail":
                row.detail = value
        if report.when == "call" and hasattr(report, "wasxfail"):
            row.result = "KNOWN GAP" if report.skipped else "PASS"  # xfail / xpass
        elif report.failed:
            row.result = "FAIL"
            row.error = str(report.longrepr).strip().splitlines()[-1][:160]
        elif report.skipped and row.result != "FAIL":
            row.result = "SKIP"


def main() -> int:
    collector = Collector()
    start = time.time()
    code = pytest.main(
        [str(HERE), "-q", "-p", "no:cacheprovider", "--no-header", "-rN", "--tb=line"],
        plugins=[collector],
    )
    rows = list(collector.rows.values())

    colour = {"PASS": GREEN, "FAIL": RED, "KNOWN GAP": YELLOW, "SKIP": DIM}
    w_comp = max(len("Component"), *(len(r.component) for r in rows)) if rows else 10
    w_check = max(len("Check"), *(len(r.check) for r in rows)) if rows else 10
    print(
        f"\n{BOLD}{'Component':<{w_comp}}  {'Check':<{w_check}}  {'Result':<9}  {'Time':>6}  Detail{RESET}"
    )
    print("-" * (w_comp + w_check + 40))
    for r in rows:
        note = r.error if r.result == "FAIL" else r.detail
        print(
            f"{r.component:<{w_comp}}  {r.check:<{w_check}}  "
            f"{colour.get(r.result, '')}{r.result:<9}{RESET}  {r.seconds:5.1f}s  {DIM}{note}{RESET}"
        )

    counts = {k: sum(r.result == k for r in rows) for k in ("PASS", "FAIL", "KNOWN GAP", "SKIP")}
    summary = ", ".join(f"{v} {k.lower()}" for k, v in counts.items() if v)
    ok = counts["FAIL"] == 0 and code in (0, 1) and rows
    verdict = f"{GREEN}ALL SMOKE TESTS PASSED{RESET}" if ok else f"{RED}SMOKE TESTS FAILED{RESET}"
    print(f"\n{verdict}  ({summary}; {time.time() - start:.0f}s)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
