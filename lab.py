"""Run a synthetic experiment or analyze a captured device boot."""
import argparse
import json
from pathlib import Path
import subprocess

from agents import ollama, triage
from diagnostics import electrical, telemetry
from gateway import database, ingest

REPLAY = Path(__file__).parent / "build" / "replay"
# Bus stimulus, independent fixture observations and expected diagnosis.
CASES = {
    "baseline": ("ok", (3.3, 380, 0.3), "nominal"),
    "long-cable": ("crc", (3.29, 1510, 0.4), "slow_edge"),
    "open-jumper": ("bus", (3.28, None, 2e6), "open_sda"),
    "supply-dip": ("bus", (2.84, None, 0.3), "rail"),
    "lost-packet": ("ok", (3.3, 390, 0.3), "transport_gap"),
    "missing-probe": ("crc", (3.29, None, None), "review"),
    "conflicting": ("crc", (3.3, 1370, 0.3), "review"),
    "invalid-temp": ("range", (3.3, 410, 0.3), "range"),
}


def replay(case, generate=None):
    mode, measurements, _ = CASES[case]
    lines = subprocess.check_output([REPLAY, mode], text=True).splitlines()
    db = database()
    try:
        for i, line in enumerate(lines):
            if i == 1 and case in ("lost-packet", "conflicting"):
                continue
            ingest(db, bytes.fromhex(line))
        facts = telemetry(db, 7, 42) | electrical(*measurements)
        return dict(triage(facts, generate), source="synthetic", case=case)
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", nargs="?", choices=[*CASES, "all"], default="long-cable")
    parser.add_argument("--model", help="optional installed Ollama model tag")
    parser.add_argument("--db", type=Path, help="analyze a gateway SQLite capture instead")
    for option in ("rail-v", "rise-ns", "sda-ohm", "node", "boot"):
        parser.add_argument("--" + option, type=int if option in ("node", "boot") else float)
    args = parser.parse_args()
    model = ollama(args.model) if args.model else None
    if args.db:
        if not args.db.is_file() or args.node is None or args.boot is None:
            parser.error("provide an existing --db, --node and --boot")
        db = database(args.db)
        try:
            facts = telemetry(db, args.node, args.boot)
            facts.update(electrical(args.rail_v, args.rise_ns, args.sda_ohm))
            result = dict(triage(facts, model), source="capture", node=args.node, boot=args.boot)
        finally:
            db.close()
    elif any(v is not None for v in (args.rail_v, args.rise_ns, args.sda_ohm, args.node, args.boot)):
        parser.error("measurements require --db")
    elif args.case == "all":
        correct = 0
        for name, (_, _, expected) in CASES.items():
            report = replay(name, model)
            print(f"{name:16} {report['decision']:16} expected {expected}")
            correct += report["decision"] == expected
        print(f"{correct}/{len(CASES)} synthetic decisions match")
        return int(correct != len(CASES))
    else:
        result = replay(args.case, model)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
