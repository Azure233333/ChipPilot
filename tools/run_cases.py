"""Run ChipPilot's three offline acceptance cases from the repository."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from chippilot.reconcile import reconcile

BASE = ROOT / "examples" / "reconcile"
# Each expectation is checked against the actual report, including pin evidence.
CASES = {
    "1": ("原接线", "firmware", "original.net", 4, {},
          {"PB1": ("matched", "ok")}),
    "2": ("硬件改脚", "firmware", "rerouted.net", 3,
          {"cross-pin-unconfigured": "warning", "cross-pin-unconnected": "warning"},
          {"PA7": ("net-unconfigured", ""), "PB1": ("net-unconnected", "ok")}),
    "3": ("固件方向错误", "wrong-mode", "original.net", 4,
          {"gpio-mode-mismatch": "error"}, {"PB1": ("matched", "mode-mismatch")}),
}


def check_case(key):
    label, src, net, matched, issues, expected = CASES[key]
    print(f"\n[{key}] {label}  {src} + {net}")
    report = reconcile(str(BASE / src), str(BASE / net), mcu_designator="U1")
    stats = report["stats"]
    coverage = (stats["matched_pins"], stats["expected_pins"])
    rows = {r["pin"]: (r["status"], r["gpio"]) for r in report["extra"]["pinTable"]}
    problems = sorted((i["code"], i["severity"]) for i in report["issues"]
                      if i["severity"] in ("error", "warning"))
    counts = report["summary"]
    print(f"    引脚覆盖 {coverage[0]}/{coverage[1]}  错误 {counts['errors']}  警告 {counts['warnings']}")
    for pin in expected:
        print("   ", pin, *rows.get(pin, ("未找到",)))
    for code, level in problems:
        print("   ", level, code)
    ok = (report["extra"]["cross"]["available"] and coverage == (matched, 4)
          and problems == sorted(issues.items())
          and all(rows.get(p) == value for p, value in expected.items()))
    if not ok:
        print("    预期", (matched, 4), issues, expected)
    return ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=["all", *CASES], nargs="?", default="all")
    selected = parser.parse_args().case
    keys = list(CASES) if selected == "all" else [selected]
    passed = 0
    for key in keys:
        try:
            ok = check_case(key)
        except Exception as exc:
            print(f"    无法完成解析 {exc}")
            ok = False
        print("    PASS" if ok else "    FAIL")
        passed += int(ok)
    print(f"\n{passed}/{len(keys)} PASS")
    return int(passed != len(keys))


if __name__ == "__main__":
    sys.exit(main())
