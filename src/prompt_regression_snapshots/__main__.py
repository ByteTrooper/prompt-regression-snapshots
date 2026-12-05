import argparse
import json
import sys

from .core import check_all, update_snapshots


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="prompt-regression-snapshots")
    ap.add_argument("command", choices=["check", "update"])
    ap.add_argument("snapshots", help="snapshot JSON file")
    ap.add_argument("outputs", help="JSON file: {case_id: reply text}")
    a = ap.parse_args(argv)
    with open(a.outputs, encoding="utf-8") as f:
        outputs = json.load(f)
    if a.command == "update":
        n = update_snapshots(a.snapshots, outputs)
        print(f"updated {n} snapshot(s)")
        return 0
    results = check_all(a.snapshots, outputs)
    bad = [r for r in results if not r.passed]
    for r in results:
        print(f"{'PASS' if r.passed else 'FAIL'} {r.case_id} (similarity {r.similarity:.3f})")
        for why in r.reasons:
            print(f"  - {why}")
        if r.diff:
            print("  " + r.diff.replace("\n", "\n  "))
    print(f"{len(results) - len(bad)}/{len(results)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
