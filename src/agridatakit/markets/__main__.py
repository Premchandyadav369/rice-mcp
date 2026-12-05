"""``python -m agridatakit.markets`` runs the markets data jobs (see ``cli.py``)."""

import sys

from agridatakit.markets.cli import main

sys.exit(main())
