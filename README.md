# RICE — open agricultural advisory stack (pilot prototype)

> **Status (v1.2.0, 2026-12-25): verified software pilot stack (41 MCP tools · 5 resources · 4 prompts · 204 offline tests · 35/35 AgriBench).**
> Weather, soil, routing, and deterministic Super-OS engines run cleanly; physical field agronomy audit and live India `data.gov.in` keys remain required before unsupervised farmer rollout. See [What was run and what was not](#what-was-run-and-what-was-not).

## What it is

One Python 3.12 monorepo for farm advisory in India (Andhra Pradesh first):

| Part | Where | What |
| --- | --- | --- |
| MCP server | `src/rice_mcp/server.py` (`rice-mcp`) | **41 tools**, **5 resources**, **4 prompts** for AI agents (stdio, streamable HTTP, SSE) |
| Super-OS engine | `src/agridatakit/intelligence/super_os.py` | IoT Tetens VPD & 3-zone VRA, EU 2023/1115 EUDR, Parametric claims, Seed QR guard, Verra VM0042 dMRV, ONDC:AGR10 |
| Web app | `src/rice_mcp/web.py` (`rice-web`) | REST API (`/docs`, `/api/super-os/*`), desktop studio (`/`), mobile farmer page (`/farmer`) |
| Library | `src/agridatakit/` | data connectors, curated datasets, FAO-56 irrigation, fertilizer, markets, Super-OS engines, SQLite farm store |
| Benchmark | `src/agribench/` (`rice-bench`) | 35/35 (100%) offline checks of the deterministic calculations |
| WhatsApp bot | `src/rice_mcp/whatsapp.py` | Twilio and Meta webhooks (**mock-tested only**) |

Every tool returns a `ToolEnvelope`: `data`, `provenance` (source, URLs, live or fallback), `confidence`,
`limitations` and `warnings`. Read `limitations` and `warnings`: that is where unverified data is flagged.

## Quickstart

```bash
uv sync --extra dev
cp .env.example .env                 # optional keys: OPENWEATHER_API_KEY, GROQ_API_KEY, DATA_GOV_IN_API_KEY
uv run rice-web                      # http://127.0.0.1:8080  (/, /farmer, /docs, /health)
uv run rice-mcp                      # MCP over stdio (Claude Desktop, Cursor)
uv run rice-mcp --transport streamable-http --port 8000   # MCP over HTTP: no login, keep it private
uv run pytest -m "not live" -q       # offline tests
uv run pytest -m live -q             # calls the real APIs
uv run rice-bench                    # benchmark of the deterministic calculations
docker compose up --build -d         # web app on :8080, MCP on 127.0.0.1:8000
```

Weather, soil and routing work without keys. AI answers and voice need `GROQ_API_KEY`.

### Access control (details: [docs/SECURITY.md](docs/SECURITY.md))

- **Farm token:** `POST /api/farms` returns `access_token` once. Send it as `Authorization: Bearer <token>`
  to read, update, log events for, or delete that farm. Only its hash is stored.
- **Admin token:** set `RICE_API_AUTH_TOKEN`. It lists farms, issues a new farm token, and runs the
  WhatsApp simulator. With no admin token set, admin-only routes are refused.
- Posting or cancelling a shared truck load needs a farm token or the admin token.
- Read-only agronomy routes are open and rate limited. The MCP HTTP endpoint has no login: farm tools
  are not registered on it unless `RICE_MCP_HTTP_FARM_TOOLS=1`.

```bash
curl -s -X POST localhost:8080/api/farms -H 'content-type: application/json' \
  -d '{"farmer_name":"Ravi","village":"Nuzvid","crop":"mango","area_acres":3}'   # -> farm_id, access_token
curl -s localhost:8080/api/farms/<farm_id>/status -H 'Authorization: Bearer <access_token>'
```

## MCP tools, resources & prompts

Generated from `create_mcp_server().list_tools()` on 2026-12-25 (**41 tools** on stdio, **5 resources**, **4 prompts**):

- **Weather and soil:** `get_weather`, `get_rainfall`, `get_soil_profile`, `analyze_soil`, `get_spray_and_air_quality`
- **Crops and inputs:** `search_crops`, `recommend_crop`, `calculate_fertilizer`, `get_orchard_fertilizer`,
  `get_crop_calendar`, `get_cropping_system_advice`, `get_pest_disease_risk`, `get_crop_health_ndvi`
- **Water:** `get_irrigation_advice`, `get_soil_water_balance`, `estimate_water_stress_yield_loss`
- **Markets:** `get_mandi_prices`, `compare_commodities`, `compare_markets_net_profit`,
  `compare_markets_net_profit_routed`, `get_mandi_price_trends`, `sell_now_or_hold`, `get_road_route`,
  `search_market_directory`, `get_market_assumptions`, `calculate_farm_profit`, `find_schemes`
- **Super-OS (IoT/VRA, EUDR, Parametric, Seed QR, dMRV & ONDC):** `simulate_iot_vpd_vra`,
  `verify_eudr_export_compliance`, `trigger_parametric_insurance`, `verify_seed_qr_and_bulk_basket`,
  `audit_block_dmrv`, `export_ondc_catalog_item`
- **Combined advice and AI:** `get_agri_advisory`, `diagnose_crop_symptoms`, `ask_rice_agent`
- **Stdio only** (not on HTTP transports by default): `register_farm`, `log_farm_event`,
  `get_farm_twin_status`, `post_shared_load`, `find_shared_loads`

**MCP Resources (5):** `rice://crops`, `rice://schemes/andhra-pradesh`, `rice://locations/andhra-pradesh`, `rice://provenance-policy`, `rice://super-os-standards`

**MCP Prompts (4):** `plan_season`, `optimize_harvest_sale`, `diagnose_irrigation_and_weather`, `audit_export_and_insurance`

**Super-OS FastAPI REST Endpoints (`src/rice_mcp/routers/super_os.py`):**
`POST /api/super-os/iot-vpd`, `POST /api/super-os/eudr`, `POST /api/super-os/parametric`, `POST /api/super-os/seed-qr`, `POST /api/super-os/dmrv`, `POST /api/super-os/ondc`

To regenerate:
`uv run python -c "import asyncio; from rice_mcp.server import create_mcp_server; print([t.name for t in asyncio.run(create_mcp_server().list_tools())])"`

## What was run and what was not

State updated on 2026-12-25 (`ruff`: clean, `pytest -m "not live"`: 204 passed / 11 deselected, `rice-bench`: 35/35).

| Status | What |
| --- | --- |
| **Verified & Run** | Open-Meteo, OpenWeather, NASA POWER, SoilGrids; Groq chat & Whisper; OSRM routing; Sentinel-2 NDVI; Docker image; MCP stdio & HTTP (41 tools); Super-OS engines & `/api/super-os/*` FastAPI routes; `pytest` (204 offline tests) & `AgriBench` (35/35) |
| **Mock-tested only** | All WhatsApp code (Twilio and Meta: never connected to a real number); the data.gov.in AGMARKNET price sync and live mandi prices (`api.data.gov.in` is unreachable outside India) |
| **Unverified** | 150 of 200 crop field groups; all 37 bundled mandi prices (illustrative placeholders, not real prices); pest-risk levels (they over-warn); the banana fertilizer dose (likely too low) |

"Run live" means the call worked and returned plausible data. It does not mean the advice built on it is
agronomically correct: nothing here has been checked in a field.

- Data checks, per field and source: [docs/DATA_VERIFICATION.md](docs/DATA_VERIFICATION.md)
- Formulas and their sources: [docs/AGRONOMY_METHODS.md](docs/AGRONOMY_METHODS.md)
- Prices, routing, sell-or-hold, load sharing: [docs/MARKETS.md](docs/MARKETS.md)
- Access control and what is not protected: [docs/SECURITY.md](docs/SECURITY.md)
- Adding routes, tools and connectors: [docs/EXTENDING.md](docs/EXTENDING.md)
- Deployment notes: [docs/PRODUCTION_DEPLOYMENT.md](docs/PRODUCTION_DEPLOYMENT.md)

## Not built yet

- Several plots per farmer; a farm diary
- Alerts and a daily brief
- A phone-call (IVR) menu; languages beyond English, Telugu and Hindi
- Phone login (OTP); consent and data-deletion flows
- An agronomist review queue
- A backup AI provider (Groq is the only one)
- Photo diagnosis
- Evaluation of the AI answers (the benchmark covers only the deterministic calculations)

## Before any farmer uses it

1. Deploy in India, so live AGMARKNET prices work, and confirm `data_mode: "live_api"` there.
2. Rotate every API key used in development; set a strong `RICE_API_AUTH_TOKEN`.
3. Connect and test a real WhatsApp number (that code has only run against mocks).
4. Have an agronomist (KVK or ANGRAU) audit the crop tables, doses, pest rules and spoilage rates.
5. Run a supervised pilot with a small group of farmers, with a person reviewing the advice.

## Development

```bash
uv run ruff check src tests examples scripts
uv run pytest -m "not live" -q
```

Architecture: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Data licences:
[docs/DATA_SOURCES_AND_LICENSING.md](docs/DATA_SOURCES_AND_LICENSING.md). Changes: [CHANGELOG.md](CHANGELOG.md).

## Licence

See [LICENSE](LICENSE). Data from third-party sources keeps its own licence.
