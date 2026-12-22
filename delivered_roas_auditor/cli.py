# SPDX-License-Identifier: MIT
"""Command-line interface: python -m delivered_roas_auditor ads.csv orders.csv"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .core import AuditConfig, audit, parse_ads_csv, parse_orders_csv, totals
from .report import render_bn, render_csv, render_en


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="delivered-roas-auditor",
        description="Recompute ad ROAS on delivered COD cash, not placed orders.")
    parser.add_argument("ads_csv", help="Ads Manager export CSV (campaign, spend, ...)")
    parser.add_argument("orders_csv",
                        help="Order outcomes CSV (campaign, status, order_value, ...)")
    parser.add_argument("--level", choices=("campaign", "adset", "ad"), default="campaign",
                        help="Join and report at this level (default: campaign)")
    parser.add_argument("--target-roas", type=float, default=3.0,
                        help="Target delivered ROAS for a SCALE verdict (default: 3.0)")
    parser.add_argument("--min-spend", type=float, default=1000.0,
                        help="Minimum spend before a firm verdict (default: 1000)")
    parser.add_argument("--min-settled", type=int, default=10,
                        help="Minimum delivered+returned orders for a firm verdict (default: 10)")
    parser.add_argument("--lang", choices=("en", "bn"), default="en")
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of text")
    parser.add_argument("--csv-out", metavar="PATH", help="Also write the audit table as CSV")
    parser.add_argument("--strict", action="store_true",
                        help="Exit 1 if any campaign verdict is KILL or NO ORDERS")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    ads = parse_ads_csv(Path(args.ads_csv).read_text(encoding="utf-8-sig"))
    orders = parse_orders_csv(Path(args.orders_csv).read_text(encoding="utf-8-sig"))
    audits = audit(ads, orders, AuditConfig(
        level=args.level,
        target_delivered_roas=args.target_roas,
        min_spend_for_verdict=args.min_spend,
        min_settled_for_verdict=args.min_settled,
    ))
    if args.csv_out:
        Path(args.csv_out).write_text(render_csv(audits), encoding="utf-8")
    if args.json:
        print(json.dumps({"totals": totals(audits),
                          "campaigns": [a.to_dict() for a in audits]},
                         ensure_ascii=False, indent=2))
    else:
        print(render_bn(audits) if args.lang == "bn" else render_en(audits), end="")
    if args.strict and any(a.verdict in ("kill", "no_orders") for a in audits):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
