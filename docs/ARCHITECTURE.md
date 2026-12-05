# RICE Open Agriculture Stack — Architecture

```
                       +-------------------------------------------+
                       |    AI Agents (Claude / Cursor / Gemini)   |
                       |      Web Users (Browser)  |  CLI Users    |
                       +-------------+-------------+---------------+
                                     |             |
                      MCP (stdio /   |             |  HTTP REST / HTML
                      streamable-http)             |  or Rich Terminal
                                     v             v
                    +------------------+   +---------------------+
                    |  rice_mcp.server |   |  rice_mcp.web / cli |
                    |  14 Tools        |   |  Studio + OpenAPI   |
                    |  4 Resources     |   |  Terminal Commands  |
                    |  3 Prompts       |   +----------+----------+
                    +--------+---------+              |
                             |                        |
                             +-----------+------------+
                                         v
             +-------------------------------------------------------+
             |              agridatakit (Reusable Core SDK)          |
             |                                                       |
             |  Intelligence Engines          Live Connectors        |
             |  - ICAR Soil Health Card       - Open-Meteo Forecast  |
             |  - Multi-Factor Crop Scorer    - Open-Meteo Archive   |
             |  - Stoichiometric NPK Bags     - NASA POWER AG        |
             |  - FAO-56 ETc Irrigation       - ISRIC SoilGrids v2.0 |
             |  - Q10 Post-Harvest Spoilage   - data.gov.in AGMARKNET|
             |  - Farm Profit & Break-Even    - Optional IMD         |
             |  - Integrated Farm Advisory                           |
             |                                                       |
             |  Shared: ToolEnvelope[T] Provenance · TTL Cache · Geo |
             +---------------------------+---------------------------+
                                         ^
                                         | Evaluates (25 Scientific Cases)
                             +-----------+-----------+
                             |       agribench       |
                             |  Reproducible Runner  |
                             |  JSON + MD Scorecards |
                             +-----------------------+
```

## Key Engineering Decisions

1. **Single Modular Monorepo (`agridatakit` + `rice_mcp` + `agribench`):** Avoids premature microservice fragmentation while keeping clean package boundaries so `agridatakit` can be imported directly in Python notebooks or extracted later without changing callers.
2. **Zero-Key Live Out-of-the-Box Operation:** Open-Meteo (forecast, FAO-56 `ET0`, soil moisture, historical archive, geocoding), NASA POWER AG, and ISRIC SoilGrids v2.0 work worldwide without API keys.
3. **Graceful Urban-Mask Recovery for SoilGrids:** Town-center coordinates (e.g., Vijayawada) are masked `null` in ISRIC SoilGrids v2.0. The connector automatically samples the nearest ~5 km rural agricultural pixel and flags `used_rural_offset=true` in provenance and limitations.
4. **Honest Fallback Disclosure:** AGMARKNET via `data.gov.in` requires an API key and may be unreachable from non-Indian cloud egress. When unavailable, RICE falls back to a clearly marked `reference_fallback` dataset with `confidence.level = "low"` and explicit warnings so agents never fabricate live market claims.
5. **Exact Agronomic Accounting:** Fertilizer stoichiometry explicitly credits Nitrogen supplied by DAP (18% N) before computing Urea (46% N) bags, and automatically prefers SSP (16% P2O5 + 11% S) for sulphur-demanding oilseeds (groundnut, mustard, soybean).
