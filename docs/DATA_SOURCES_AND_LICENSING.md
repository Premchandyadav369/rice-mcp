# Data Sources, Verification & Licensing

| Source | Domain | Access | License / Terms | Notes |
|---|---|---|---|---|
| **Open-Meteo** (`api.open-meteo.com`, `archive-api.open-meteo.com`, `geocoding-api.open-meteo.com`) | Live forecast, FAO-56 `ET0`, soil moisture, ERA5 rainfall history, global geocoding | Open, no key | CC BY 4.0 (free non-commercial; paid commercial plan available) | Primary live weather engine |
| **NASA POWER Agroclimatology** (`power.larc.nasa.gov`) | Historical daily rainfall, solar radiation, temp, RH (`community=AG`) | Open, no key | Public Domain (NASA) | Automatic fallback for rainfall history |
| **ISRIC SoilGrids v2.0** (`rest.isric.org`) | 250m soil pH, organic carbon, total N, clay/sand/silt | Open, no key | CC BY 4.0 | Modeled baseline only; not a lab Soil Health Card |
| **data.gov.in AGMARKNET** (`api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070`) | Daily Indian mandi min/modal/max prices | Free `DATA_GOV_IN_API_KEY` | Government Open Data License — India | Falls back transparently to RICE curated reference dataset when key unset or unreachable |
| **India Meteorological Department (IMD)** (`api.imd.gov.in` / `city.imd.gov.in`) | Indian weather stations & advisories | IP whitelist / registration | Free for **non-commercial use only** on several endpoints | Implemented as optional connector with honest 401/403 handling |
| **ICAR / ANGRAU / FAO-56 / CACP** | Crop profiles, Soil Health Card ratings, NPK RDF, crop `Kc`, scheme links | Public agricultural science standards | Public scientific literature / Government portals | Verified dates recorded in every dataset module |
