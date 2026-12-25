# SPDX-License-Identifier: MIT
"""Command line entry point for basha-bhara-guard."""
from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from datetime import date

from .core import Policy, audit, parse_date, read_csv, render_csv, render_text


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="basha-bhara-guard",
        description="Offline Bangladesh tenancy ledger audit: advance cap, receipts, "
                    "late/partial rent, increase timing, notice and advance refunds.",
    )
    p.add_argument("csv", help="path to the tenancy CSV file (or - for stdin)")
    p.add_argument("--as-of", default=None, help="audit date YYYY-MM-DD (default: today)")
    p.add_argument("--advance-cap-months", type=float, default=1.0,
                   help="flag advance above this many months of rent (default 1)")
    p.add_argument("--min-increase-months", type=float, default=24.0,
                   help="flag a rent increase sooner than this after the previous point (default 24)")
    p.add_argument("--max-increase-pct", type=float, default=None,
                   help="optionally flag increases above this percent")
    p.add_argument("--notice-days", type=int, default=60, help="expected notice days (default 60)")
    p.add_argument("--refund-days", type=int, default=30,
                   help="days after move-out before an unpaid refund is overdue (default 30)")
    p.add_argument("--lang", choices=["en", "bn"], default="en", help="draft message language")
    p.add_argument("--format", choices=["text", "json", "csv"], default="text")
    p.add_argument("--strict", action="store_true", help="exit 1 if any unit is flagged")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    text = sys.stdin.read() if args.csv == "-" else open(args.csv, encoding="utf-8-sig").read()
    as_of = parse_date(args.as_of) if args.as_of else date.today()
    if as_of is None:
        print(f"error: could not parse --as-of {args.as_of!r}", file=sys.stderr)
        return 2
    policy = Policy(
        advance_cap_months=args.advance_cap_months,
        min_increase_months=args.min_increase_months,
        notice_days=args.notice_days,
        refund_days=args.refund_days,
        max_increase_pct=args.max_increase_pct,
    )
    report = audit(read_csv(text), as_of, policy)
    if args.format == "json":
        payload = dict(report)
        payload["results"] = [dataclasses.asdict(r) for r in report["results"]]  # type: ignore[union-attr]
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif args.format == "csv":
        print(render_csv(report), end="")
    else:
        print(render_text(report, args.lang))
    if args.strict and report["flagged_units"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
