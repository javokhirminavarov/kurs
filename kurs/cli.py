import argparse
import json
import os
import time
import uuid
import sys

from .adapters import SOURCES
from .branches import import_branches
from .db import connect, migrate
from .domain import jsonable, utcnow
from .ingest import demo, fixture_capture, ingest
from .seed import seed
from .snapshots import compare, publish
from .status import pilot_report, sources_status


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Kurs local core; live collection is opt-in")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("migrate", "seed", "import-branches", "demo", "status", "report"):
        sub.add_parser(name)
    collect = sub.add_parser("ingest")
    collect.add_argument("--source", choices=["all", *SOURCES], default="all")
    collect.add_argument("--cycle", choices=["cycle-1", "cycle-2", "cycle-3"], default="cycle-1")
    collect.add_argument("--live", action="store_true")
    collect.add_argument("--key", help="stable retry key; default is fixture cycle or a new live run UUID")
    pub = sub.add_parser("publish")
    pub.add_argument("--mode", choices=["public", "research", "synthetic"], default="public")
    calc = sub.add_parser("compare")
    calc.add_argument("--mode", choices=["public", "research", "synthetic"], default="public")
    calc.add_argument("--currency", default="USD")
    calc.add_argument("--amount", default="100.25")
    calc.add_argument("--direction", choices=["Sotaman", "Sotib olaman"], default="Sotaman")
    runner = sub.add_parser("observe")
    runner.add_argument("--live", action="store_true", required=True)
    runner.add_argument("--cycles", type=int, required=True, help="bounded number of one-minute scheduling ticks")
    resume = sub.add_parser("resume-source")
    resume.add_argument("source", choices=list(SOURCES))
    resume.add_argument("--reason", required=True, help="local review reason for resuming a suspended collector")
    args = parser.parse_args()
    result = None
    if args.command == "migrate":
        migrate(); result = {"migrated": True}
    elif args.command == "seed":
        seed(); result = {"seeded": True}
    elif args.command == "import-branches":
        result = {"imported": import_branches()}
    elif args.command == "demo":
        runs = demo(); result = {"data_kind": "synthetic", "runs": runs, "snapshot_id": publish("synthetic")}
    elif args.command == "ingest":
        result = [ingest(s, args.key or (str(uuid.uuid4()) if args.live else args.cycle),
                         live=args.live, capture=None if args.live else fixture_capture(s, args.cycle))
                  for s in (SOURCES if args.source == "all" else [args.source])]
    elif args.command == "publish":
        result = {"snapshot_id": publish(args.mode)}
    elif args.command == "compare":
        result = compare(args.currency, args.direction, args.amount, mode=args.mode)
    elif args.command == "status":
        result = sources_status()
    elif args.command == "report":
        result = pilot_report()
    elif args.command == "resume-source":
        with connect() as conn, conn.transaction():
            conn.execute("INSERT INTO collector_reviews(source_id,reason) VALUES (%s,%s)", (args.source, args.reason))
            conn.execute("UPDATE sources SET suspended=false WHERE id=%s", (args.source,))
        result = {"source_id": args.source, "collector_resumed": True, "distribution_unchanged": True}
    elif args.command == "observe":
        if os.getenv("KURS_ALLOW_LIVE") != "1" or not 1 <= args.cycles <= 10080:
            parser.error("observe needs KURS_ALLOW_LIVE=1 and 1..10080 scheduling ticks")
        for i in range(args.cycles):
            for source in SOURCES:
                run = ingest(source, "pilot-" + str(uuid.uuid4()), live=True)
                print(json.dumps(jsonable({"at": utcnow(), "source": source, "run": run})), flush=True)
            publish("research")
            if i + 1 < args.cycles:
                time.sleep(60)
        result = pilot_report()
    print(json.dumps(jsonable(result), ensure_ascii=False, indent=2))
    if args.command in ("ingest", "demo"):
        runs = result if isinstance(result, list) else result["runs"]
        if any(r["status"] == "failed" for r in runs):
            raise SystemExit(1)


if __name__ == "__main__":
    main()
