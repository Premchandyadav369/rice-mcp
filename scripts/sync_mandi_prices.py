#!/usr/bin/env python3
"""Sync AGMARKNET mandi prices into the local history (and other markets data jobs).

    uv run python scripts/sync_mandi_prices.py                 # sync configured states
    uv run python scripts/sync_mandi_prices.py --help          # all commands

Thin wrapper around ``python -m agridatakit.markets``; see ``docs/MARKETS.md``.
"""

import sys

from agridatakit.markets.cli import main

if __name__ == "__main__":
    sys.exit(main())
