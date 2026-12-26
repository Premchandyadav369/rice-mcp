# RICE Open-Core vs. Proprietary Commercial Boundary

RICE follows the **Open-Core + Protocol Distribution** architecture: open-sourcing deterministic agronomy, protocol adapters, and evaluation benchmarks for zero-friction adoption, while keeping network telemetry, capital workflows, and multi-agent market coordination proprietary in RICE Cloud (`RICE24`).

| Layer | License / Tier | Rationale & Strategic Role |
|---|---|---|
| **`rice-mcp` Server & JSON-RPC Gateway** (`src/rice_mcp/`) | **MIT Open Source** | Acts as the distribution rail across Claude Desktop, Cursor, LangChain, and research labs (`pip install rice-mcp` / `uvx rice-mcp`). |
| **`agridatakit` SDK & `plotting` Engine** (`src/agridatakit/`) | **MIT Open Source** | Standardized FAO-56, ICAR NPK, Tetens VPD, CIB&RC safety checks, and publication SVG generators (`agridatakit.plotting`). |
| **India DPI Adapters (`src/agridatakit/dpi.py`)** | **MIT Open Source** | Consent-first AgriStack UFSI / DEPA envelopes, GRVM parcel hashes, and ONDC:AGR10 Beckn v1.2 commerce schemas. |
| **`AgriBench` Safety & Science Suite** (`src/agribench/`) | **MIT Open Source** | Defines safety baselines for rural AI (preventing banned pesticide advice and broken NPK math). |
| **Regional Anti-Glut Game Theory Engine** (`RICE24`) | **Proprietary SaaS** | Aggregates live cluster sowing intentions across blocks to compute congestion-adjusted Nash equilibria—cannot work if public telemetry is spoofable. |
| **Community Development Trust & e-NWR Escrow** (`RICE24`) | **Proprietary Capital Rail** | 7-year zero-alienation pooled-block revenue accounting, 70% LTV warehouse receipt underwriting, and split-UPI settlement. |
| **10 km Solar Micro-Cold & PM-KUSUM Dispatch** (`RICE24`) | **Proprietary Ops** | Real-time thermal storage scheduling, solar net-metering export, and FPO transport pooling telemetry. |
| **Ground-Truth Yield & Spoilage Telemetry** (`RICE24`) | **Proprietary Data Moat** | Verified post-harvest shrinkage curves and mandi settlement outcomes collected across partner clusters. |

## Contributor & Enterprise Guidance

- **Academic / NGO / Developer Integrations**: Integrate `rice-mcp` or `agridatakit` under MIT terms, inspect `DATA_SOURCES_AND_LICENSING.md` for upstream dataset licenses (e.g., Open-Meteo non-commercial caveats), and submit verified state crop sheets against `benchmarks/crop_sheet_schema.json`.
- **Managed FPO / Agribusiness Deployments**: Connect `RICE_MCP_URL` to self-hosted `rice-web` or consume hosted governance, anti-glut advisory, and e-NWR fintech workflows via `https://rice-24.vercel.app`.
