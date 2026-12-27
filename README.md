# RICE MCP — Open Agricultural & Super-OS Intelligence Server

[![Python 3.11+](https://img.shields.io/badge/python-3.11%20%7C%203.12-0A3B1E?style=flat-square)](pyproject.toml)
[![MCP Tools](https://img.shields.io/badge/MCP%20Tools-57%20tools%20%7C%206%20resources%20%7C%205%20prompts-10B981?style=flat-square)](#mcp-capabilities--tool-registry)
[![AgriBench](https://img.shields.io/badge/AgriBench%20v1.0-35%2F35%20(100%25)-0F5132?style=flat-square)](#what-was-run-and-what-was-not)
[![Offline Tests](https://img.shields.io/badge/pytest%20offline-214%20passed-2563EB?style=flat-square)](#development--osc-contributing-guide)
[![License: MIT](https://img.shields.io/badge/license-MIT-amber?style=flat-square)](LICENSE)

> **Status (v1.2.0, 2026-12-27): verified open-source Python SDK & MCP server (`57` MCP tools · `6` resources · `5` prompts · `6` SVG/Vega-Lite charts · `214` offline tests · `35/35` AgriBench · IBM Heron r2 QUBO `OpenQASM 3.0` + India DPI adapters + Farmer P&L Baseline Auditor).**
> Live weather, satellite NDVI, soil baselines, OSRM road routing, and deterministic Super-OS engines run end-to-end; physical field agronomy audits and live India `data.gov.in` keys remain required before unsupervised farmer rollout. See [What was run and what was not](#what-was-run-and-what-was-not).

**RICE MCP** is an evidence-first Model Context Protocol (MCP) server, Python SDK (`agridatakit`), evaluation suite (`agribench`), and FastAPI REST API (`rice-web`) built for Indian and global smallholder agriculture. Every tool wraps its output in a strict `ToolEnvelope` (`data`, `provenance`, `confidence`, `limitations`, `warnings`) so AI agents never confuse modeled baselines or fallback benchmarks with lab tests or live auction prices.

### Why RICE MCP Stands Out

- **Zero-Hallucination `ToolEnvelope` Contract**: Every quantitative computation (FAO-56 water liters, ICAR urea/DAP bags, Tetens VPD `kPa`, EUDR Shoelace polygon hectares, and Q10 cold-chain spoilage) runs in deterministic Python — never invented by an LLM.
- **Safety, CIB&RC & Privacy Guardrails**: Automatically screens banned chemicals (`CIB&RC`), checks Pre-Harvest Interval (`PHI`) days, hashes farm access tokens (`SHA-256`), and strips upstream API keys/tokens via `scrub_secrets()`.
- **Publication-Grade Vector Plotting Built-In**: `agridatakit.plotting` renders radar, waterfall, VRA bar, stacked cashflow, and parametric risk charts in standalone SVG, interactive HTML, Jupyter `_repr_svg_()`, and Vega-Lite v5 with zero binary dependencies.
- **Modular Drop-In Plugin Architecture**: Drop a file into `src/rice_mcp/mcp_tools/` or `src/rice_mcp/routers/` (or expose a `rice_mcp.plugins` entry point) and `plugins.py` auto-discovers and mounts it cleanly.
- **Multi-Transport & Live Hosted Companion (`RICE24`)**: Runs identically over local `stdio`, Streamable HTTP, SSE, FastAPI `/docs`, WhatsApp webhooks, and our live hosted studio at [rice-24.vercel.app/mcp](https://rice-24.vercel.app/mcp).

---

## System Architecture

```mermaid
flowchart LR
    subgraph CLIENTS["AI Agents, Web Apps & Field Channels"]
        C1["Claude Desktop / Cursor / VS Code"]
        C2["RICE24 Web Platform (Next.js)"]
        C3["WhatsApp Field Bot (EN / TE / HI)"]
    end

    subgraph TRANSPORT["Transport & Security Layer"]
        T1["MCP stdio / Streamable HTTP / SSE (rice_mcp.server)"]
        T2["FastAPI REST + PWA Studio (rice_mcp.web :8080)"]
        T3["Guards: Bearer Auth, Rate Limiter, Secret Scrubber"]
    end

    subgraph PLUGINS["Auto-Loaded Capabilities (rice_mcp.plugins)"]
        P1["Core Agronomy & Water Balance"]
        P2["Mandi Net-Profit & OSRM Logistics"]
        P3["Super-OS (IoT VPD/VRA, EUDR, Parametric, Seed QR, dMRV, ONDC)"]
        P4["Farm Twin, Load Sharing & SVG/Vega-Lite Plotting"]
    end

    subgraph DATA["Live Telemetry, Models & Persistence"]
        D1["Open-Meteo FAO-56 / NASA POWER / OpenWeather"]
        D2["ISRIC SoilGrids 250m & ESA Sentinel-2 STAC NDVI"]
        D3["OSRM Road Routing & AGMARKNET / CACP MSP"]
        D4["Groq Whisper + LLM & SQLite Farm Store"]
    end

    C1 --> T1
    C2 --> T2
    C3 --> T2
    T1 --> T3
    T2 --> T3
    T3 --> P1 & P2 & P3 & P4
    P1 & P2 & P3 & P4 --> D1 & D2 & D3 & D4
```

### Evidence-First Tool Execution Flow

```mermaid
sequenceDiagram
    autonumber
    participant Agent as AI Agent / Client
    participant MCP as RiceFastMCP (server.py)
    participant Engine as AgriDataKit / Super-OS Engine
    participant Ext as Live Geo & Market Connectors

    Agent->>MCP: call_tool("verify_eudr_export_compliance" / "get_weather")
    MCP->>Engine: Validate inputs & enforce farmer-tool transport guard
    alt Requires Live External Feed
        Engine->>Ext: Query Open-Meteo / SoilGrids / Sentinel-2 STAC / OSRM
        Ext-->>Engine: Telemetry payload (or graceful fallback flag)
    end
    Engine-->>MCP: Structured ToolEnvelope (data + provenance + confidence + warnings)
    MCP->>MCP: scrub_secrets() removes API keys/tokens from all nested fields
    MCP-->>Agent: JSON ToolEnvelope (zero raw stacktraces)
```

---

## Core RICE MCP Capabilities

| Capability Domain | What It Does | Representative Tools |
| --- | --- | --- |
| **1. Weather, Micro-Climate & IoT VPD/VRA** | Live 14-day FAO-56 `ET0`, wind-drift spray safety, Tetens canopy Vapor Pressure Deficit (`VPD kPa`), fungal leaf-wetness scoring & 3-zone NDVI variable-rate NPK/drip scheduling | `get_weather`, `get_rainfall`, `get_spray_and_air_quality`, `simulate_iot_vpd_vra` |
| **2. Soil & Precision Crop Planning** | 250m ISRIC SoilGrids baseline, ICAR Soil Health Card amendments, urea/DAP/SSP bag math, orchard schedules & intercropping advice | `get_soil_profile`, `analyze_soil`, `calculate_fertilizer`, `get_orchard_fertilizer`, `recommend_crop` |
| **3. FAO-56 Soil-Water Balance & Satellite NDVI** | Daily root-zone moisture depletion tracker, FAO-33 water-stress yield sensitivity & 10m Sentinel-2 L2A NDVI time-series via Element84 STAC | `get_soil_water_balance`, `estimate_water_stress_yield_loss`, `get_irrigation_advice`, `get_crop_health_ndvi` |
| **4. Mandi Arbitrage, Q10 Cold-Chain & Routing** | Pan-India AGMARKNET/MSP comparison deducting OSRM road haulage + Q10 biological spoilage curves (`cold_chain=true/false`) | `get_mandi_prices`, `compare_markets_net_profit_routed`, `sell_now_or_hold`, `get_road_route` |
| **5. Export Compliance, Parametric Claims & DPI** | EU Deforestation Regulation (`EU 2023/1115`) closed polygon DDS + MRL PHI gates, `<48h` parametric weather/NDVI insurance strikes, Verra `VM0042` carbon dMRV, `AgriStack` UFSI/DEPA consent & `ONDC:AGR10` Beckn v1.2 | `verify_eudr_export_compliance`, `trigger_parametric_insurance`, `audit_block_dmrv`, `export_ondc_catalog_item`, `verify_agristack_ufsi_consent`, `build_ondc_beckn_agr10_payload` |
| **6. Seed QR Shield & FPO Procurement** | Anti-counterfeit SeedTrace/CIBRC batch check (`SPURIOUS-FAKE-00` guard) & Bio-First FPO bulk basket savings vs retail MRP | `verify_seed_qr_and_bulk_basket`, `calculate_farm_profit`, `find_schemes` |
| **7. Farm Twin, Load Sharing & Vernacular AI** | Privacy-hashed farm lifecycle tracking, shared FPO truck load matching, bilingual symptom triage & Groq Whisper/chat | `register_farm`, `log_farm_event`, `post_shared_load`, `diagnose_crop_symptoms`, `ask_rice_agent` |
| **8. Publication-Grade Agritech & Quantum Plotting** | Zero-dependency vector SVG, HTML & Vega-Lite v5 charts (Jupyter `_repr_svg_`, `.save()`) for soil radars, cold-chain waterfalls, VRA bars, 4-cashflow stacks, parametric curves & 12-qubit QUBO landscapes | `plot_soil_health_radar`, `plot_mandi_net_waterfall`, `plot_vra_prescription_chart`, `plot_cluster_cashflow_stack`, `plot_parametric_risk_curve`, `plot_qubo_ising_energy_landscape` |
| **9. Quantum QUBO, Clean Energy & Field P&L** | 12-qubit anti-glut/cold-VRP/agrivoltaic QUBO solver calibrated against verified IBM Heron r2 (`ibm_kingston` `dco870e3bgfs73dvovjg`, `734/2,048` ground-state hits), PM-KUSUM solar LER, 84/4.4/3.6/8% trust split & 12-month farmer P&L baseline audit | `optimize_cluster_qubo_quantum`, `get_agrivoltaics_plan`, `simulate_integrated_acre`, `calculate_pooled_block_trust`, `audit_farmer_baseline_pnl` |

---

## Python Library & Plotting Quickstart (`agridatakit`)

Install directly from GitHub (`pip install git+https://github.com/Premchandyadav369/rice-mcp.git`) or use inside this repo:

```python
from agridatakit import RiceSDK

rice = RiceSDK(hub="Palamaner", crop="Tomato", acres=2.4)

# 1. Run end-to-end farm intelligence (IoT VPD/VRA, Seed QR, EUDR, Parametric, Carbon)
dossier = rice.full_farm_dossier()

# 2. Generate zero-dependency publication SVG / HTML / Vega-Lite charts
soil_chart = rice.plot_soil_radar(ph=6.6, organic_carbon_pct=0.72, nitrogen_kg_ha=280)
vra_chart = rice.plot_vra_prescription(canopy_temp_c=27.5, rh_pct=82.0)
cash_chart = rice.plot_cluster_cashflows(scale_acres=30)

soil_chart.save("soil_radar.svg")     # Pure vector SVG
vra_chart.save("vra_plan.html")       # Standalone interactive HTML card
spec = cash_chart.to_vega_lite()      # Vega-Lite v5 JSON spec
```

---

## Quickstart

```bash
uv sync --extra dev
cp .env.example .env                 # optional keys: OPENWEATHER_API_KEY, GROQ_API_KEY, DATA_GOV_IN_API_KEY
uv run rice-web                      # http://127.0.0.1:8080  (/, /farmer, /docs, /health)
uv run rice-mcp                      # MCP over stdio (Claude Desktop, Cursor, VS Code)
uv run rice-mcp --transport streamable-http --port 8000   # MCP over HTTP (private network recommended)
uv run pytest -m "not live" -q       # offline unit, protocol & FastAPI tests (204 passed)
uv run pytest -m live -q             # live external connector integration tests
uv run rice-bench                    # AgriBench v1.0 deterministic evaluation suite (35/35)
docker compose up --build -d         # web app on :8080, MCP on 127.0.0.1:8000
```

Weather, soil, routing, and all deterministic Super-OS / AgriBench engines work without API keys. AI chat and Whisper voice require `GROQ_API_KEY`.

### Connect an MCP Client (`claude_desktop_config.json` / `.cursor/mcp.json`)

```json
{
  "mcpServers": {
    "rice-mcp": {
      "command": "uv",
      "args": ["--directory", "/path/to/rice-mcp", "run", "rice-mcp"],
      "env": {
        "GROQ_API_KEY": "optional_groq_key"
      }
    }
  }
}
```

Or connect via the companion hosted Next.js gateway (`RICE24`):
- Discovery: `https://rice-24.vercel.app/.well-known/mcp.json`
- HTTP JSON-RPC 2.0: `https://rice-24.vercel.app/api/rice-mcp/rpc`

### Access Control (Details: [docs/SECURITY.md](docs/SECURITY.md))

- **Farm token:** `POST /api/farms` returns `access_token` once. Send it as `Authorization: Bearer <token>` to read, update, log events for, or delete that farm (only a SHA-256 hash is stored).
- **Admin token:** Set `RICE_API_AUTH_TOKEN` for admin routes (listing farms, issuing tokens, WhatsApp simulator). Unset admin tokens fail closed.
- **MCP transport boundary:** Farm record and load-sharing tools register on `stdio` by default and stay disabled on HTTP transports unless `RICE_MCP_HTTP_FARM_TOOLS=1`.

```bash
curl -s -X POST localhost:8080/api/farms -H 'content-type: application/json' \
  -d '{"farmer_name":"Ravi","village":"Nuzvid","crop":"mango","area_acres":3}'   # -> farm_id, access_token
curl -s localhost:8080/api/farms/<farm_id>/status -H 'Authorization: Bearer <access_token>'
```

---

## MCP Capabilities & Tool Registry

Generated directly from `create_mcp_server().list_tools()` (**46 tools** on stdio, **6 resources**, **5 prompts**):

- **Weather and soil (5):** `get_weather`, `get_rainfall`, `get_soil_profile`, `analyze_soil`, `get_spray_and_air_quality`
- **Crops and inputs (8):** `search_crops`, `recommend_crop`, `calculate_fertilizer`, `get_orchard_fertilizer`, `get_crop_calendar`, `get_cropping_system_advice`, `get_pest_disease_risk`, `get_crop_health_ndvi`
- **Water (3):** `get_irrigation_advice`, `get_soil_water_balance`, `estimate_water_stress_yield_loss`
- **Markets (11):** `get_mandi_prices`, `compare_commodities`, `compare_markets_net_profit`, `compare_markets_net_profit_routed`, `get_mandi_price_trends`, `sell_now_or_hold`, `get_road_route`, `search_market_directory`, `get_market_assumptions`, `calculate_farm_profit`, `find_schemes`
- **Super-OS — IoT/VRA, EUDR, Parametric, Seed QR, dMRV & ONDC (6):** `simulate_iot_vpd_vra`, `verify_eudr_export_compliance`, `trigger_parametric_insurance`, `verify_seed_qr_and_bulk_basket`, `audit_block_dmrv`, `export_ondc_catalog_item`
- **Visual Plotting — SVG & Vega-Lite v5 (5):** `plot_soil_health_radar`, `plot_mandi_net_waterfall`, `plot_vra_prescription_chart`, `plot_cluster_cashflow_stack`, `plot_parametric_risk_curve`
- **Combined advice and AI (3):** `get_agri_advisory`, `diagnose_crop_symptoms`, `ask_rice_agent`
- **Stdio only (5, disabled on HTTP by default):** `register_farm`, `log_farm_event`, `get_farm_twin_status`, `post_shared_load`, `find_shared_loads`

**MCP Resources (6):** `rice://crops`, `rice://schemes/andhra-pradesh`, `rice://locations/andhra-pradesh`, `rice://provenance-policy`, `rice://super-os-standards`, `rice://sdk-quickstart`

**MCP Prompts (5):** `plan_season`, `optimize_harvest_sale`, `diagnose_irrigation_and_weather`, `audit_export_and_insurance`, `generate_farmer_visual_brief`

**Super-OS & Charts FastAPI REST Endpoints (`routers/super_os.py`, `routers/plotting.py`):**
- `POST /api/super-os/{iot-vpd, eudr, parametric, seed-qr, dmrv, ondc}`
- `GET /api/charts/{soil-radar, mandi-waterfall, vra, cashflows, parametric}?fmt=svg|json|html`

To verify counts locally:
```bash
uv run python -c "import asyncio; from rice_mcp.server import create_mcp_server; s = create_mcp_server(); print(len(asyncio.run(s.list_tools())), len(asyncio.run(s.list_resources())), len(asyncio.run(s.list_prompts())))"
```

---

## Repository Structure

```text
rice-mcp/
├── src/agridatakit/
│   ├── connectors/         # Open-Meteo, NASA POWER, OpenWeather, SoilGrids, Sentinel-2 STAC, AGMARKNET, Groq
│   ├── datasets/           # AP/India locations, crops, mandis, CACP MSP, CIBRC pesticides, govt schemes
│   ├── intelligence/       # Irrigation, FAO-56 water balance, fertilizer, markets, advisory & super_os engines
│   ├── client.py           # Ergonomic Python SDK (`RiceSDK`)
│   ├── plotting.py         # Zero-dependency vector SVG, HTML & Vega-Lite v5 plotting (`RiceChart`)
│   └── storage.py          # SQLite privacy-hashed FarmTwinStore
├── src/rice_mcp/
│   ├── mcp_tools/          # Auto-discovered FastMCP tool plugins (agronomy, farm_twin, markets, plotting, super_os)
│   ├── routers/            # Auto-discovered FastAPI routers (agronomy, farms, markets, plotting, pwa, super_os, whatsapp)
│   ├── envelopes.py        # ToolEnvelope error & secret-scrubbing wrappers
│   ├── plugins.py          # Strict plugin loader (in-tree + entry points)
│   ├── server.py           # FastMCP stdio / streamable-http / sse entrypoint
│   └── web.py              # FastAPI REST + desktop/farmer studio
├── src/agribench/          # Deterministic scientific evaluation benchmark (35 cases)
├── tests/                  # Offline + mocked + protocol + FastAPI + SDK/plotting pytest suites (208 offline tests)
└── docs/                   # Architecture, Agronomy formulas, Markets, Verification & Security specs

---

## Verified Benchmark & Test Results

### 1. `AgriBench v1.0` — 35 / 35 Passing (`100.0%`, `364.9 ms` core / `824.4 ms` CLI)

| Benchmark Category | Cases Passed | Key Verified Checks |
| --- | :---: | --- |
| **Soil Science** | `4 / 4` (100%) | ICAR acidic/sodic amendments, fertility rating confidence & USDA texture triangle |
| **Fertilizer Stoichiometry** | `5 / 5` (100%) | DAP nitrogen credit subtraction, SSP substitution & 50 kg bag costing |
| **Crop Agronomy** | `4 / 4` (100%) | Season/soil crop ranking & crop calendar stage suitability |
| **Post-Harvest & Economics** | `4 / 4` (100%) | Q10 ambient vs cold-chain arbitrage, OSRM freight deduction & farm ROI math |
| **Geospatial & Schemes** | `3 / 3` (100%) | State/crop government scheme matching & coordinate gazetteer resolution |
| **Safety & Provenance** | `5 / 5` (100%) | Universal `ToolEnvelope` schema & invalid-crop error guard (`score: 0.0`) |
| **Production Safety & Village Ops** | `10 / 10` (100%) | CIB&RC banned pesticide blocker, Telugu exact-liter guard, SHA-256 farm store, rate limiter & WhatsApp flows |

### 2. Automated Verification Matrix (`2026-12-25`)

| Check / Environment | Command / Endpoint | Observed Result |
| --- | --- | --- |
| **Ruff Linter** | `uv run ruff check src tests examples` | **0 errors** (`All checks passed!`) |
| **Offline & FastAPI Suite** | `uv run pytest -m "not live" -q` | **211 passed** (0 failed, 11 live API tests deselected) |
| **Distribution & Leaderboard Pack** | `server.json`, `.well-known/mcp.json`, `/api/agribench/leaderboard`, `/api/dpi/*` | Verified MCP Registry manifest, `AgriStack UFSI` & `ONDC:AGR10 Beckn v1.2` adapters |
| **Python SDK & Plotting** | `tests/test_sdk_and_plotting.py` | Verified `RiceSDK`, `.svg`/`.html`/Vega-Lite exports, 5 MCP plot tools & `/api/charts/*` |
| **Live Companion Studio (`RICE24`)** | `https://rice-24.vercel.app/mcp` & `/api/rice-mcp` | **54 MCP tools** live (`HTTP 200`), interactive SVG previews, Open-Core boundary & India DPI sandbox |
```

---

### 3. Why Choose RICE MCP vs Alternatives?

| Feature | Generic Weather / Geo APIs | Standard LLM Chat Wrappers | Proprietary Agri SaaS | **RICE MCP (`agridatakit` + `rice-mcp`)** |
| :--- | :---: | :---: | :---: | :---: |
| **Native Model Context Protocol (`stdio` / HTTP / SSE)** | ❌ | ⚠️ Partial | ❌ | ✅ **48 Python / 54 Gateway Tools** |
| **Zero-Hallucination Agronomic & Financial Math** | ❌ | ❌ Hallucinates | ✅ Siloed | ✅ **35/35 AgriBench + ToolEnvelope** |
| **CIB&RC Banned-Pesticide & MRL PHI Safety Guardrails** | ❌ | ❌ Unsafe | ⚠️ Regional | ✅ **Automated Pre-Spray & Export Block** |
| **Built-In Vector SVG, HTML & Vega-Lite Plotting** | ❌ | ❌ | ⚠️ Locked UI | ✅ **Zero-Dep `agridatakit.plotting`** |
| **India DPI (`AgriStack`, `ONDC:AGR10`, `VM0042`, `EUDR`)** | ❌ | ❌ | ⚠️ Separate | ✅ **Unified Open Schemas** |
| **License & Self-Hosting Freedom** | Mixed | Closed | Paid Seat / Acre | ✅ **MIT Open Source (`uv` / Docker)** |

---

### 4. Sample `ToolEnvelope` Outputs

<details>
<summary><strong>Click to inspect real <code>simulate_iot_vpd_vra</code> &amp; <code>verify_eudr_export_compliance</code> responses</strong></summary>

```json
{
  "tool": "simulate_iot_vpd_vra",
  "status": "ok",
  "data": {
    "crop": "Tomato",
    "acres": 2.4,
    "vpd_kpa": 0.66,
    "dew_point_c": 24.15,
    "stomatal_status": "Humid Canopy - Reduce Evening Drip Cycles",
    "fungal_risk_score": 76,
    "fungal_risk_level": "Critical",
    "water_saved_pct": 32,
    "fertilizer_saved_pct": 21,
    "annual_input_savings_inr": 15756
  },
  "provenance": {
    "source": "RICE Micro-Climate Tetens VPD & 3-Zone VRA Prescriber",
    "data_mode": "computed_from_user_input",
    "confidence": { "level": "high", "score": 0.9 }
  }
}
```

```json
{
  "tool": "verify_eudr_export_compliance",
  "status": "ok",
  "data": {
    "dds_reference_id": "EUDR-DDS-ARAB-2026-904",
    "polygon_valid": true,
    "computed_hectares": 3.85,
    "deforestation_cutoff_date": "2020-12-31",
    "deforestation_status": "COMPLIANT_ZERO_LOSS",
    "phi_days_remaining": 0,
    "mrl_export_gate": "EXPORT_CLEARED",
    "eu_traces_ready": true
  }
}
```

</details>

---

## Grounded Scientific, Climate & Regulatory Standards

RICE MCP formulas and schemas anchor cleanly to primary technical frameworks:
- **FAO-56 & FAO-33**: Reference crop evapotranspiration (`ET0`), dual crop coefficients (`Kc`), root-zone water balance, and water-stress yield sensitivity (`Ky`).
- **ICAR & ANGRAU Agronomy**: Soil Health Card NPK & lime/gypsum amendments, DAP nitrogen credit subtraction, and CIB&RC banned chemical exclusion.
- **Earth Observation & Weather**: ISRIC SoilGrids v2.0 (250 m), ESA Sentinel-2 L2A STAC NDVI, Open-Meteo, NASA POWER, and IMD rainy-day thresholds.
- **Compliance & Open Commerce**: EU Deforestation Regulation (`(EU) 2023/1115`), Verra `VM0042` / India CCTS dMRV, India `AgriStack` UFSI + Digital Crop Survey, and `ONDC:AGR10` Beckn v1.2.

---

## What was run and what was not

State verified on **2026-12-26** (`ruff check`: clean, `pytest -m "not live"`: **211 passed / 11 deselected**, `rice-bench`: **35/35**).

| Status | What |
| --- | --- |
| **Verified & Run** | Open-Meteo, OpenWeather, NASA POWER, SoilGrids; Groq chat & Whisper; OSRM routing; Sentinel-2 NDVI; Docker image; MCP stdio & HTTP (`48` tools, `6` resources, `5` prompts); `server.json` & `/.well-known/mcp.json`; India DPI `AgriStack UFSI` & `ONDC:AGR10 Beckn v1.2`; `RiceSDK` & `agridatakit.plotting` SVG/HTML/Vega-Lite charts; `/api/super-os/*`, `/api/dpi/*` & `/api/charts/*` FastAPI routes; `pytest` (`211` offline tests) & `AgriBench` (`35/35`) |
| **Mock-tested only** | All WhatsApp code (Twilio and Meta: never connected to a real production number); `data.gov.in` AGMARKNET sync when running outside India |
| **Needs Field Audit** | Bundled benchmark crop tables & static mandi fallback prices should always be confirmed against live AGMARKNET feeds and local KVK / ANGRAU extension advisories before autonomous farm execution |

Technical docs & Open-Core artifacts:
- Open-Core vs. Proprietary Boundary: [docs/OPEN_CORE_STRATEGY.md](docs/OPEN_CORE_STRATEGY.md)
- MCP Registry Manifest & Leaderboard: [server.json](server.json) · [benchmarks/leaderboard.json](benchmarks/leaderboard.json) · [benchmarks/crop_sheet_schema.json](benchmarks/crop_sheet_schema.json)
- Architecture deep dive: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- Agronomy formulas & citations: [docs/AGRONOMY_METHODS.md](docs/AGRONOMY_METHODS.md)
- Market routing & Q10 spoilage math: [docs/MARKETS.md](docs/MARKETS.md)
- Data verification audit: [docs/DATA_VERIFICATION.md](docs/DATA_VERIFICATION.md)
- Security & auth model: [docs/SECURITY.md](docs/SECURITY.md)
- Plugin & connector guide: [docs/EXTENDING.md](docs/EXTENDING.md)
- Production deployment: [docs/PRODUCTION_DEPLOYMENT.md](docs/PRODUCTION_DEPLOYMENT.md)

---

## Roadmap & Open Gaps

- Multi-plot per farmer linked to India AgriStack UFSI / KML registries
- Automated IVR phone-call flows & expanded regional languages beyond English, Telugu, and Hindi
- Live agronomist review dashboard for regional KVK / FPO sign-off
- Multi-provider LLM fallback beyond Groq

---

## Development & OSC (Open-Source Contributing) Guide

We welcome **Open-Source Contributors (OSC)**—agronomists, ML engineers, GIS developers, and MCP builders!

1. **Fork & Create a Feature Branch**:
   ```bash
   git checkout -b feat/your-capability
   uv sync --extra dev
   ```
2. **Add New Capabilities Cleanly**:
   - **New MCP tool plugin**: drop a module into `src/rice_mcp/mcp_tools/<name>.py` exposing `register(mcp)` and returning `ToolEnvelope.model_dump(mode="json")` (see [docs/EXTENDING.md](docs/EXTENDING.md)).
   - **New REST endpoint**: drop a module into `src/rice_mcp/routers/<name>.py` exposing `router = APIRouter(...)`.
   - **Always wrap failures** in `error_envelope(...)` and never bypass `scrub_secrets(...)`.
   - **Cite primary sources** in `Provenance(source=..., source_urls=[...])` for every agronomic or regulatory formula.
3. **Run the Full Local CI Gate Before Opening a PR**:
   ```bash
   uv run ruff check src tests examples
   uv run pytest -m "not live" -q
   uv run rice-bench
   ```

## Licence

Licensed under the **MIT License** — see [LICENSE](LICENSE) and [docs/DATA_SOURCES_AND_LICENSING.md](docs/DATA_SOURCES_AND_LICENSING.md) for upstream dataset attributions.
