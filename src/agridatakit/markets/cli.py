"""Markets data jobs: sync AGMARKNET prices, backfill prices from CSV, import a directory CSV.

Run from a checkout with ``scripts/sync_mandi_prices.py`` or, from an installed package (for
example inside the Docker image), with ``python -m agridatakit.markets``:

    python -m agridatakit.markets                      # sync configured states (default command)
    python -m agridatakit.markets sync --states "Andhra Pradesh,Telangana"
    python -m agridatakit.markets status
    python -m agridatakit.markets import-prices history.csv --source "agmarknet.gov.in report, downloaded 2026-12-01"
    python -m agridatakit.markets import-directory list.csv --kind processor \
        --source-name "..." --source-url https://... --source-date 2026-12-01

Exit code: 0 ok, 1 partial (some state/commodity failed), 2 failed or misconfigured.
The API key is read from DATA_GOV_IN_API_KEY (environment or .env); it is never printed.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from agridatakit.markets.directory import import_directory_csv
from agridatakit.markets.price_store import import_prices_csv, store_status
from agridatakit.markets.sync import SyncError, sync_agmarknet


def _list(text: str | None) -> list[str] | None:
    if text is None:
        return None
    return [part.strip() for part in text.split(",") if part.strip()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command")

    p_sync = sub.add_parser("sync", help="Pull AGMARKNET daily prices from data.gov.in (default).")
    p_sync.add_argument("--states", help="Comma-separated; default RICE_MARKETS_SYNC_STATES or RICE_DEFAULT_STATE.")
    p_sync.add_argument("--commodities", help="Comma-separated AGMARKNET names; default all commodities.")

    sub.add_parser("status", help="Show what the price store holds.")

    p_prices = sub.add_parser("import-prices", help="Backfill price history from a CSV with AGMARKNET columns.")
    p_prices.add_argument("csv_path")
    p_prices.add_argument("--source", required=True, help="Where the file came from (URL / report, date).")

    p_dir = sub.add_parser("import-directory", help="Import a directory CSV (pack houses, cold storages, ...).")
    p_dir.add_argument("csv_path")
    p_dir.add_argument("--kind", choices=["pack_house", "cold_storage", "processor", "buyer"])
    p_dir.add_argument("--source-name")
    p_dir.add_argument("--source-url")
    p_dir.add_argument("--source-date", help="YYYY-MM-DD the source was fetched or published.")
    p_dir.add_argument("--replace-source", action="store_true", help="Delete this source's old rows first.")

    args = parser.parse_args(argv)
    command = args.command or "sync"
    try:
        if command == "sync":
            result = asyncio.run(
                sync_agmarknet(states=_list(getattr(args, "states", None)), commodities=_list(getattr(args, "commodities", None)))
            )
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return {"ok": 0, "partial": 1}.get(result["status"], 2)
        if command == "status":
            print(json.dumps(store_status(), indent=2, ensure_ascii=False))
            return 0
        if command == "import-prices":
            print(json.dumps(import_prices_csv(args.csv_path, source=args.source), indent=2))
            return 0
        if command == "import-directory":
            result = import_directory_csv(
                args.csv_path, source_url=args.source_url, source_date=args.source_date,
                source_name=args.source_name, kind=args.kind, replace_source=args.replace_source,
            )
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
    except (SyncError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 2

