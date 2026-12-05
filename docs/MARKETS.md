# Markets and post-harvest

Code: `src/agridatakit/markets/`, REST routes in `src/rice_mcp/routers/markets.py`, MCP tools in
`src/rice_mcp/mcp_tools/markets.py`, jobs in `scripts/sync_mandi_prices.py`
(= `python -m agridatakit.markets`). Data lives in its own SQLite file, `<RICE_DATA_DIR>/rice_markets.db`.

Read this first: **these tools do arithmetic on reported prices and stated assumptions. They do
not predict prices, and no cost or spoilage number in them has been calibrated against a real
consignment.** A farmer should treat the output as a worked estimate to check against a trader's
or transporter's quote, not as advice to act on alone.

## What was tested how (2026-12-05)

| Part | Status |
| --- | --- |
| AGMARKNET sync from data.gov.in | **Mock-tested only.** `api.data.gov.in` is unreachable from the development sandbox (a real run ended in `ConnectTimeout`, recorded as a failed run, exit code 2, key not leaked). Never run against the real API. |
| Price trends, sell-or-hold | Tested on synthetic stored prices; never on real AGMARKNET history (none could be fetched). |
| OSRM routing | **Live-tested** against `router.project-osrm.org`: Nuzvid → Vijayawada 44.2 km, Nuzvid → Hyderabad 298.6 km (town-centre points). Also mocked for failure cases. |
| Routed market comparison | Live-tested with routed distances but **placeholder prices** (the reference dataset), because no real prices were available. With stored prices: mock-tested only. |
| Load sharing | Tested locally (logic + storage + routes). Not used by real farmers. |
| Directories | Lists fetched from the official pages on 2026-12-05 and imported as published. No business was contacted or checked. |

## 1. Price history and the daily sync

Source: data.gov.in resource `9ef84268-d588-465a-a308-a864a43d0070`, "Current Daily Price of
Various Commodities from Various Markets (Mandi)" (AGMARKNET; Government Open Data License –
India). Record fields: `state, district, market, commodity, variety, grade, arrival_date`
(dd/mm/yyyy), `min_price, max_price, modal_price` (₹ per quintal).

That resource serves **current data only**. History therefore exists only for days on which the
sync ran (plus anything backfilled from CSV). Start the daily job as early as possible; a seasonal
pattern needs a year.

```bash
uv run python scripts/sync_mandi_prices.py                 # states from settings, all commodities
uv run python scripts/sync_mandi_prices.py sync --states "Andhra Pradesh,Telangana" --commodities "Mango,Tomato"
uv run python scripts/sync_mandi_prices.py status          # rows, date range, last run
uv run python scripts/sync_mandi_prices.py import-prices history.csv --source "agmarknet.gov.in report, downloaded 2026-12-01"
```

- Needs `DATA_GOV_IN_API_KEY`. The key is sent as the `api-key` query parameter (the API has no
  header form); the job keeps URLs out of logs and strips the key from every stored or printed error.
- Pages with `offset`/`limit` until a short page or `total` is reached; retries network errors,
  HTTP 429 and 5xx with exponential backoff; does not retry other 4xx.
- Idempotent: the primary key is (state, district, market, commodity, variety, grade,
  arrival_date). A re-run inserts nothing twice, records a revised price as an update, and sets
  `last_fetched_at` (UTC). Each run is logged in `sync_runs`.
- Exit code 0 = ok, 1 = partial (one state/commodity failed), 2 = failed or not configured.
- Rows without a positive modal price or with an unreadable date are skipped and counted.
- Commodity names are AGMARKNET's own (for example a commodity may be listed as
  "Mango (Raw-Ripe)"). The default is to sync all commodities of the configured states, so no
  name has to be guessed.

**Unverified against the real API** (fix by setting the variable if the first real run shows a
problem): the state filter parameter name (`RICE_MARKETS_AGMARKNET_STATE_FILTER_KEY`, default
`filters[state.keyword]`; rows of other states are dropped locally if the filter is ignored), the
maximum page size (`RICE_MARKETS_SYNC_PAGE_SIZE`, default 500), and the exact envelope fields
(`records`, `total`).

### Schedule it

cron (06:30 and 14:30 IST; markets report through the day):

```cron
30 6,14 * * *  cd /opt/rice && /usr/local/bin/uv run python scripts/sync_mandi_prices.py >> /var/log/rice/mandi-sync.log 2>&1
```

systemd:

```ini
# /etc/systemd/system/rice-mandi-sync.service
[Unit]
Description=RICE: sync AGMARKNET mandi prices
After=network-online.target

[Service]
Type=oneshot
WorkingDirectory=/opt/rice
EnvironmentFile=/opt/rice/.env
ExecStart=/usr/local/bin/uv run python scripts/sync_mandi_prices.py
# exit code 1 = partial sync; treat as success so the timer keeps a clean state, but check the log
SuccessExitStatus=1

# /etc/systemd/system/rice-mandi-sync.timer
[Unit]
Description=RICE: sync AGMARKNET mandi prices twice a day

[Timer]
OnCalendar=*-*-* 06:30:00 Asia/Kolkata
OnCalendar=*-*-* 14:30:00 Asia/Kolkata
Persistent=true

[Install]
WantedBy=timers.target
```

`systemctl enable --now rice-mandi-sync.timer`. In Docker, run
`python -m agridatakit.markets sync` from the host's cron with `docker compose exec`, sharing the
data volume with the web container.

## 2. Price trends

`GET /api/markets/prices/trends?commodity=Mango&market=Nuzvid` · MCP `get_mandi_price_trends`

Per market, from stored rows only:

- latest modal price, its arrival date, how many days old it is, and when it was fetched;
- 7-day and 30-day change: latest price against the stored price 7 (30) days earlier, accepting a
  stored day up to 3 (7) days older; otherwise "not available" with the reason;
- 30-day volatility (mean, min, max, standard deviation, coefficient of variation), only with at
  least 5 stored days;
- monthly averages and the highest/lowest month, only if the stored history spans at least 365
  days and 10 calendar months; with one or two years it is labelled as what happened, not a pattern;
- a **naive baseline** (last price carried forward; 7-day average) with its error measured on the
  stored series (mean and worst absolute % error at the chosen horizon, at least 10 pairs).

There is no price forecast. The baseline is a yardstick ("if nothing changes"), and the output
says so. If nothing is stored for the request, the result is `has_history: false` with the names
of similar commodities in the store; no number is produced. Gaps are never filled. When a market
reports several varieties and none is selected, the daily price is their mean and a warning says so.

## 3. Sell now or hold

`POST /api/markets/sell-or-hold` · MCP `sell_now_or_hold`

```
net today      = sellable_now   × price_today × (1 − commission) − (handling + transport) × quantity
net after hold = sellable_later × price_later × (1 − commission) − (handling + transport) × quantity
                 − storage_rate × sellable_now × hold_days
loss % per day = crop rate at 30 °C × Q10 ^ ((temperature − 30) / 10)      (linear in days, capped)
break-even price = price_later at which the two are equal
```

- `price_today` and the price scenarios come from the caller. If omitted and `market` is given,
  the latest stored price (not older than `RICE_MARKETS_STORED_PRICE_MAX_AGE_DAYS`, default 7) and
  the low / median / high of the last 30 stored days are used and labelled "what prices were, not
  a forecast". With no price from either, the call is refused; RICE never assumes a price.
- Cold storage needs the cold store's rate (`storage_cost_inr_per_qtl_per_day`) from the caller.
  RICE has no verified rate. Cold storage is modelled only as a lower temperature (default 13 °C)
  in the same loss formula.
- The crop's daily loss rate comes from the crop dataset (curated, not verified against storage
  trials) unless `spoilage_rate_pct_per_day_30c` is passed.
- The result shows the break-even price rise needed to justify waiting, the outcome under each
  scenario, every input used, and warnings when the hold goes past the dataset's shelf life or the
  loss cap.

## 4. Road distance (OSRM)

`GET /api/markets/route?origin=Nuzvid&destination=Hyderabad` · MCP `get_road_route`

Default server: the public OSRM demo, `https://router.project-osrm.org` (no key). Its usage
policy ([OSRM wiki](https://github.com/Project-OSRM/osrm-backend/wiki/Api-usage-policy) →
[routing.openstreetmap.de](https://routing.openstreetmap.de/about.html) and the
[FOSSGIS terms](https://www.fossgis.de/arbeitsgruppen/osm-server/nutzungsbedingungen/), read
2026-12-05) requires: a User-Agent that identifies the application, at most **one request per
second**, no heavy or bulk use, OpenStreetMap attribution with a "fix the map" link, and it gives
no availability guarantee; heavy-traffic sites may not use it. What RICE does about it:

- sends `RICE_MARKETS_OSRM_USER_AGENT` (**set this to your app name and contact before deploying**);
- spaces requests at least 1 s apart per process, asks for one origin → many markets in a single
  `/table` request, and caches each origin–destination pair for 30 days;
- returns the attribution in `provenance.attribution`; any page that shows a routed distance must
  display it: "Routing data © OpenStreetMap contributors (ODbL)", with links to
  `https://www.openstreetmap.org/copyright` and `https://www.openstreetmap.org/fixthemap`.

For more than a small pilot, run your own OSRM (India extract) and set
`RICE_MARKETS_OSRM_BASE_URL`. `RICE_MARKETS_OSRM_ENABLED=0` turns routing off.

Fallback: if the server fails, times out or finds no route, that leg becomes the old estimate
(straight line × 1.28) with `distance_source: "estimate_straight_line_x1.28"`, the reason, a
warning, and `status: "partial"`. A routed distance is never mixed up with an estimate.

Limits: place names resolve to a town-centre point from the small built-in gazetteer or the
geocoder, not the market yard or the farm gate (pass coordinates for those). OSRM's duration is
for a car; truck hours are computed as road km ÷ assumed truck speed, and the car time is only
shown for reference.

## 5. Routed market comparison

`POST /api/markets/compare-routed` · MCP `compare_markets_net_profit_routed` ·
Python `agridatakit.markets.compare_markets_net_profit_routed`

Drop-in for `compare_markets_net_profit`: same positional parameters, same report fields, same
arithmetic (a test checks that with routing off and the same prices every number is identical).
Differences:

- distance per market is routed (see above); each option carries `distance_source`;
- price per market is the latest stored AGMARKNET price if one is at most 7 days old
  (`price_source: "stored_agmarknet"`, with `price_date`); otherwise it falls back to
  `fetch_mandi_prices` (live, or the reference dataset → `price_source: "reference_placeholder"`,
  a warning that the ranking only illustrates the method, `status: "partial"`, low confidence);
- AGMARKNET publishes no coordinates. A market is located by its name, then its district, in the
  gazetteer and then the geocoder, and only if the match is in the same state. Markets that cannot
  be located are listed in `skipped_markets`, not guessed;
- every assumption can be overridden per call and the resolved set is returned in `assumptions`.

The existing `/api/postharvest/compare` and MCP `compare_markets_net_profit` are unchanged.

## 6. Load sharing

`POST /api/markets/loads`, `GET /api/markets/loads/{id}/matches`,
`POST /api/markets/loads/{id}/cancel`, `POST /api/markets/loads/split-cost` ·
MCP `post_shared_load`, `find_shared_loads` (stdio only by default, like the farm tools)

- A load: origin (place or coordinates), destination market, date, quintals, commodity, optional
  contact. Posting returns `owner_token` once (only its SHA-256 is stored); it is needed to cancel.
- Compatible loads: same destination market (name as typed, ignoring case and punctuation), origin
  within 25 km straight line, date within ±1 day (`radius_km`, `date_window_days`,
  `RICE_MARKETS_LOAD_MATCH_*`). Other commodities are shown and flagged, not hidden.
- Cost split: proportional to weight, in whole rupees that add up to the truck quote. **The quote
  comes from the caller**; RICE does not know what a truck costs or how much it carries. Without a
  quote only percentage shares are returned.
- No payments, no booking, no transporter. Farmers contact each other and arrange the truck.
- Privacy: a contact is stored only if given and shown to matching farmers only with
  `share_contact: true`. Loads are deleted 30 days after their date. Posting and cancelling over
  REST need a farm access token or the admin token (see `docs/SECURITY.md`); cancelling also needs
  the load's `owner_token`. A load is not tied to the farm that posted it, and matches can be read
  by anyone who knows a load ID.
- Not done: matching by road distance or along a route, different spellings of the same market,
  truck capacity planning across more than one truck.

## 7. Directories

`GET /api/markets/directory?kind=pack_house&state=Andhra%20Pradesh&product=Mango` ·
MCP `search_market_directory`

Rule: every entry is copied from a citable source and carries `source_url` and `source_date`; the
import refuses rows without them. Nothing was written from memory.

| Bundled list | Entries | Source (fetched 2026-12-05) | Notes |
| --- | --- | --- | --- |
| APEDA recognised pack houses, all India | 202 (6 in Andhra Pradesh, 4 in Telangana) | <https://agriexchange.apeda.gov.in/AgriDirectory/SProvider> (17 pages) | Name, address, state, products, certificate number, validity. The site showed 203 records; one was an exact duplicate. Expired certificates are flagged in results. |
| NHB Cold Storage MIS report, Andhra Pradesh | 215 | nhb.gov.in `OnlineClient/CSRStateMisProjectRpt.aspx` (full URL in each row) | Name and address; capacity for 3 entries only. No publication date on the page. It lists Hyderabad, Warangal and Khammam addresses under Andhra Pradesh, so it pre-dates the 2014 bifurcation; some units may have closed. |

- Not imported: contact persons and phone numbers (the NHB page shows some). No coordinates exist
  in either source, so "near me" search does not work for the bundled lists; search by state,
  district text, product or pincode prefix.
- **No processors or buyers are bundled.** No official open list of pulp/processing units or
  buyers for Andhra Pradesh was found in the time available. The schema, the import command and
  the search support them (`kind: processor | buyer`); the directory ships empty for those kinds.
- APEDA pack houses are export pack houses, not public markets; a listing does not mean the
  business buys from individual farmers. A listing is not a recommendation.
- Reuse terms: APEDA's AgriExchange disclaimer allows non-commercial, scientific and educational
  use; NHB's page states no terms. These CSVs are government-published facts reproduced with
  attribution, and are not covered by this repository's MIT licence. A commercial deployer should
  check the terms and refresh the lists.

Add or refresh a list (CSV columns: `kind, source_name, entry_id, name, address, district, state,
pincode, products, capacity_mt, phone, latitude, longitude, valid_until, source_url, source_date, notes`):

```bash
uv run python scripts/sync_mandi_prices.py import-directory processors.csv --kind processor \
  --source-name "AP Food Processing Society unit list" --source-url https://... --source-date 2026-12-01 --replace-source
```

## 8. Assumptions

`GET /api/markets/assumptions` · MCP `get_market_assumptions` lists the current values.
**None has been calibrated against real consignments.** They are the starting values that were
already in `intelligence/economics.py`; treat them as placeholders for your own quotes. Each can
be set per call (same name as a parameter) and per deployment (environment variable).

| Assumption | Default | Environment variable | Meaning |
| --- | --- | --- | --- |
| `transport_rate_inr_per_qtl_per_100km` | 115 | `RICE_MARKETS_TRANSPORT_RATE_INR_PER_QTL_PER_100KM` | Freight per quintal per 100 road km (= ₹1.15 per quintal-km). Paid on the full loaded weight. |
| `min_haulage_inr_per_qtl` | 40 | `RICE_MARKETS_MIN_HAULAGE_INR_PER_QTL` | Floor on freight per quintal for short trips. |
| `mandi_commission_pct` | 4 | `RICE_MARKETS_MANDI_COMMISSION_PCT` | Commission and market fee as % of sale value. |
| `handling_inr_per_qtl` | 45 | `RICE_MARKETS_HANDLING_INR_PER_QTL` | Loading, unloading, weighing. |
| `truck_speed_kmh` | 42 | `RICE_MARKETS_TRUCK_SPEED_KMH` | Average loaded-truck speed; turns road km into hours. |
| `loading_wait_hours` | 3 | `RICE_MARKETS_LOADING_WAIT_HOURS` | Loading plus waiting for the auction. |
| `cold_chain_transport_multiplier` | 1.45 | `RICE_MARKETS_COLD_CHAIN_TRANSPORT_MULTIPLIER` | Freight multiplier for a reefer truck. |
| `cold_chain_temp_c` | 13 | `RICE_MARKETS_COLD_CHAIN_TEMP_C` | Produce temperature in a reefer or cold store. |
| `spoilage_q10` | 2.0 | `RICE_MARKETS_SPOILAGE_Q10` | Loss rate multiplies by this per +10 °C. |
| `spoilage_reference_temp_c` | 30 | `RICE_MARKETS_SPOILAGE_REFERENCE_TEMP_C` | Temperature at which the crop's daily loss rate is defined. |
| `spoilage_cap_pct` | 85 | `RICE_MARKETS_SPOILAGE_CAP_PCT` | Upper limit on modelled loss. |
| `default_spoilage_rate_pct_per_day_30c` | 3 | `RICE_MARKETS_DEFAULT_SPOILAGE_RATE_PCT_PER_DAY_30C` | Used when the crop is not in the crop dataset. |
| `default_ambient_temp_c` | 30 | `RICE_MARKETS_DEFAULT_AMBIENT_TEMP_C` | Used when no temperature is given or readable. |
| road circuity factor | 1.28 | (constant in `agridatakit/geo.py`) | Fallback only: straight line × 1.28 when routing fails. |
| crop loss rate at 30 °C, shelf life | per crop | pass `spoilage_rate_pct_per_day_30c` | From the crop dataset; curated, not verified against storage trials. |

The spoilage model is a rule of thumb: a constant percentage of the original quantity lost per
day, scaled by temperature with Q10, capped. Real produce often holds for a few days and then
fails quickly; quality downgrades (a lower grade, not a total loss) are not priced; humidity,
variety, maturity at harvest and packing are ignored.

## Settings

All `RICE_MARKETS_*` variables are read from the environment or `.env`
(`src/agridatakit/markets/settings.py`). Besides the assumptions above:

| Variable | Default | Purpose |
| --- | --- | --- |
| `RICE_MARKETS_DB_PATH` | `<RICE_DATA_DIR>/rice_markets.db` | SQLite file of this package |
| `RICE_MARKETS_SYNC_STATES` | `RICE_DEFAULT_STATE` | Comma-separated states to sync |
| `RICE_MARKETS_SYNC_COMMODITIES` | all | Comma-separated AGMARKNET commodity names |
| `RICE_MARKETS_SYNC_PAGE_SIZE`, `_MAX_PAGES`, `_MAX_RETRIES`, `_BACKOFF_SECONDS`, `_TIMEOUT_SECONDS` | 500, 200, 4, 2, 30 | Paging and retry |
| `RICE_MARKETS_AGMARKNET_RESOURCE_URL` | the resource above | Use another data.gov.in resource with the same fields |
| `RICE_MARKETS_OSRM_BASE_URL`, `_OSRM_USER_AGENT`, `_OSRM_ENABLED`, `_OSRM_MIN_INTERVAL_SECONDS`, `_ROUTE_CACHE_DAYS` | public demo, generic UA, on, 1, 30 | Routing |
| `RICE_MARKETS_STORED_PRICE_MAX_AGE_DAYS` | 7 | How old a stored price may be to count as current |
| `RICE_MARKETS_LOAD_MATCH_RADIUS_KM`, `_LOAD_MATCH_DATE_WINDOW_DAYS`, `_LOAD_RETENTION_DAYS` | 25, 1, 30 | Load sharing |
| `RICE_MARKETS_LOAD_BUNDLED_DIRECTORIES` | on | Import the bundled lists on first use |
