# RICE Open Agriculture Stack (`rice-mcp`)

**Agricultural Intelligence Infrastructure for AI Agents, Researchers, and Farmers**  
*India-first (Andhra Pradesh flagship deployment) · Globally extensible via WGS84 coordinates · Evidence-first provenance on every call · MIT Licensed*

---

## What's Inside This All-in-One Platform

| Pillar | Package / Command | What It Delivers |
|---|---|---|
| **1. RICE MCP Server** | `rice-mcp` (`src/rice_mcp/server.py`) | Official Python MCP SDK server (`stdio` + `streamable-http` + `sse`) exposing **17 tools**, **4 resources**, and **3 workflow prompts** for Claude Desktop, Cursor, ChatGPT/MCP clients, and autonomous agents. |
| **2. AgriDataKit SDK** | `import agridatakit` (`src/agridatakit/`) | Reusable Python library with live connectors (**Open-Meteo**, **OpenWeatherMap**, **NASA POWER AG**, **ISRIC SoilGrids v2.0**, **AGMARKNET/data.gov.in**, **Groq AI + Whisper**, optional **IMD**), 20 ICAR/ANGRAU crop profiles, FAO-56 irrigation, soil-test NPK stoichiometry, and Q10 post-harvest spoilage economics. |
| **3. AgriBench Suite** | `rice-bench` (`src/agribench/`) | 25 reproducible scientific & edge-case benchmark tasks measuring soil science, fertilizer mass balance (including DAP N-credit subtraction), crop suitability, Q10 spoilage math, and refusal/provenance discipline. |
| **4. Farm Intelligence Studio + CLI** | `rice-web` & `rice-cli` | Ready-to-use interactive Web Dashboard + FastAPI OpenAPI REST server (`/docs`) + Rich terminal CLI so farmers, agronomists, and developers can use everything immediately. |

---

## The Evidence-First Provenance Contract

An agricultural AI must never confidently advise a farmer using stale prices or modeled satellite data disguised as a lab test. **Every tool response returns a standardized `ToolEnvelope`:**

```json
{
  "tool": "compare_markets_net_profit",
  "status": "ok",
  "data": { "...": "..." },
  "provenance": {
    "source": "RICE Post-Harvest Q10 Spoilage & Transport Economics + ...",
    "source_urls": ["https://data.gov.in/", "https://api.open-meteo.com/v1/forecast"],
    "data_mode": "hybrid",
    "retrieved_at": "2026-04-10T06:00:00Z",
    "geographic_coverage": "Origin Nuzvid (Andhra Pradesh) -> 7 regional mandis",
    "freshness": "..."
  },
  "confidence": {
    "level": "medium",
    "score": 0.58,
    "rationale": "..."
  },
  "limitations": ["..."],
  "warnings": ["..."]
}
```

---

## Quickstart (Zero API Keys Required to Start)

```bash
cd rice-mcp
uv sync --extra dev
```

### 1. Run the Interactive Farm Intelligence Studio (Web UI + REST API)
```bash
uv run rice-web --port 8080
# Open http://localhost:8080 (Studio UI) or http://localhost:8080/docs (OpenAPI)
```

### 2. Run the MCP Server (Claude Desktop / Cursor / Remote HTTP)
```bash
# Local stdio (Claude Desktop / Cursor / MCP Inspector)
uv run rice-mcp --transport stdio

# Remote Streamable HTTP (port 8000)
uv run rice-mcp --transport streamable-http --port 8000
```

See `examples/claude_desktop_config.json` and `examples/cursor_mcp_config.json` for copy-paste MCP client configs.

### 3. Run the Terminal CLI (Including the Andhra Pradesh Mango Pilot)
```bash
# Nuzvid Banganapalli Mango ambient vs cold-chain mandi net-realization ranking
uv run rice-cli mango-pilot --origin Nuzvid --quantity-qtl 30

# Full live Farm Digital Twin Advisory (English + Telugu + Hindi)
uv run rice-cli advisory --location Nuzvid --crop mango --acres 2 --method drip

# Soil Health Card + ICAR NPK fertilizer bag plan
uv run rice-cli fertilizer --crop paddy --acres 2 --n 240 --p 14 --k 190
```

### 4. Run AgriBench Scientific Evaluation
```bash
uv run rice-bench --md-out benchmarks/AGRIBENCH_SCORECARD.md
```

### 5. Run via Docker Compose (MCP Server + Web Studio)
```bash
docker compose up --build
# MCP Streamable HTTP: http://localhost:8000
# Web Studio & API:    http://localhost:8080
```

---

## All 14 MCP Tools

| Tool | Function | Live / Core Engine |
|---|---|---|
| `get_weather` | Local weather, 1–14d forecast, FAO-56 `ET0`, soil moisture & agro alerts | Live Open-Meteo |
| `get_rainfall` | Historical daily rainfall, IMD rainy days (`>=2.5 mm`) & forecast | Live Open-Meteo Archive + NASA POWER fallback |
| `get_soil_profile` | 250m baseline pH, OC, total N, clay/sand/silt & USDA texture (with urban-mask rural offset) | Live ISRIC SoilGrids v2.0 |
| `analyze_soil` | ICAR Soil Health Card ratings (pH, EC, OC, N, P, K) + lime/gypsum/FYM amendments | ICAR Standards + optional SoilGrids |
| `search_crops` | Search 20 curated India/AP crop profiles (supports Telugu/Hindi aliases) | Curated ICAR / ANGRAU |
| `recommend_crop` | Transparent weighted scoring across season, pH, texture, water & climate | Multi-factor Engine + Live enrichment |
| `calculate_fertilizer` | ICAR +/-25% soil-test NPK adjustment + Urea/DAP(or SSP)/MOP 50kg bag stoichiometry | Exact Mass Balance (DAP N-credit subtracted) |
| `get_irrigation_advice` | Live FAO-56 (`ETc = Kc × ET0`) - effective rain -> net/gross mm & liters/acre | Live Open-Meteo + FAO-56 |
| `get_mandi_prices` | Commodity market prices across Indian mandis | Live `data.gov.in` AGMARKNET (w/ tagged fallback) |
| `compare_commodities` | Price spread, shelf life & top market comparison across commodities | AGMARKNET / Reference |
| `compare_markets_net_profit` | **Post-Harvest Anti-Waste Engine:** ranks mandis by true net INR after road freight, commission & Q10 thermal spoilage | Q10 Respiration + Haversine × 1.28 + Live Temp |
| `calculate_farm_profit` | Cultivation cost breakdown, low/expected/high scenarios, ROI & break-even | CACP / ANGRAU Cost Model |
| `find_schemes` | Central + Andhra Pradesh schemes (PM-KISAN, PMFBY, KCC, APMIP, Annadata Sukhibhava, MIDH, AIF, e-NAM) | Verified Official Portal Registry |
| `get_agri_advisory` | Integrated Farm Digital Twin brief combining all engines + EN/TE/HI summaries | Hybrid Live + Agronomy Synthesis |

**MCP Resources:** `rice://crops`, `rice://schemes/andhra-pradesh`, `rice://locations/andhra-pradesh`, `rice://provenance-policy`  
**MCP Prompts:** `plan_season`, `optimize_harvest_sale`, `diagnose_irrigation_and_weather`

---

## Optional Live Indian Government API Keys

Copy `.env.example` to `.env`:
- `DATA_GOV_IN_API_KEY`: Free key from [data.gov.in](https://data.gov.in/) to stream live daily AGMARKNET auction arrivals. When unset or unreachable, RICE transparently returns curated reference benchmarks labeled `data_mode: "reference_fallback"` with `confidence: "low"` and explicit warnings.
- `IMD_API_KEY`: Optional authorized IMD endpoint credential. See `docs/DATA_SOURCES_AND_LICENSING.md` for non-commercial licensing notes.

---

## Testing

```bash
# Full offline unit, mocked connector, MCP protocol, Web API & AgriBench suite
uv run pytest -m "not live"

# Live network integration tests (Open-Meteo, NASA POWER, ISRIC SoilGrids)
uv run pytest -m live

# Lint check
uv run ruff check src tests examples
```

---

## License

MIT License — see `LICENSE`. Check `docs/DATA_SOURCES_AND_LICENSING.md` for upstream dataset attribution terms.
