# Data Sources, Verification & Licensing

| Source | Domain | Access | License / Terms | Notes |
|---|---|---|---|---|
| **Open-Meteo** (`api.open-meteo.com`, `archive-api.open-meteo.com`, `geocoding-api.open-meteo.com`) | Live forecast, FAO-56 `ET0`, soil moisture, ERA5 rainfall history, global geocoding | Open, no key | CC BY 4.0 (free non-commercial; paid commercial plan available) | Primary live weather engine |
| **NASA POWER Agroclimatology** (`power.larc.nasa.gov`) | Historical daily rainfall, solar radiation, temp, RH (`community=AG`) | Open, no key | Public Domain (NASA) | Automatic fallback for rainfall history |
| **ISRIC SoilGrids v2.0** (`rest.isric.org`) | 250m soil pH, organic carbon, total N, clay/sand/silt | Open, no key | CC BY 4.0 | Modeled baseline only; not a lab Soil Health Card |
| **data.gov.in AGMARKNET** (`api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070`) | Daily Indian mandi min/modal/max prices | Free `DATA_GOV_IN_API_KEY` | Government Open Data License — India | Never reached from the development machine (connection refused outside India); mock-tested only. Without it the tools show **illustrative placeholder prices that are invented, not real** (see below) |
| **India Meteorological Department (IMD)** (`api.imd.gov.in` / `city.imd.gov.in`) | Indian weather stations & advisories | IP whitelist / registration | Free for **non-commercial use only** on several endpoints | Implemented as optional connector with honest 401/403 handling |

## Curated datasets (`src/agridatakit/datasets/`)

The curated values were first written from model memory. They were checked on 2026-12-05; the result, row by row,
is in [`DATA_VERIFICATION.md`](DATA_VERIFICATION.md) and in code (`agridatakit.datasets.verification`). In short:
MSPs, fertilizer prices, the pesticide list, most fertilizer doses and the FAO-56 crop coefficients are sourced;
**costs, most yields, shelf life, spoilage rates and all mandi prices are not.**

| Dataset | Source used for the check | Licence / terms | Status |
|---|---|---|---|
| Banned and restricted pesticides (`pesticides.py`) | CIB&RC / Directorate of Plant Protection, Quarantine & Storage: "List of pesticides which are banned, refused registration and restricted in use" (updated 31.07.2026; full text as on 01.03.2021) | Government of India publication; licence terms not checked. Only facts (names, notification numbers) are reproduced | 47 rules verified, 14 partly |
| Minimum support prices (`msp.py`) | Press Information Bureau releases of 13.05.2026 (kharif 2026-27) and 30.09.2026 (rabi 2027-28) | Government of India press releases; licence terms not checked | 23 of 23 verified |
| Fertilizer prices (`msp.py`) | Department of Fertilizers replies in the Lok Sabha (28.03.2025, 13.02.2026) | Parliamentary papers; licence terms not checked | 3 verified, 1 partly |
| Crop fertilizer doses, some durations and pH (`crops.py`) | ANGRAU, RARS Tirupati: Southern Zone production recommendations 2016-17; CESS Hyderabad report for the AP Department of Agriculture (March 2026); ICAR-IISS district fertilizer recommendations (June 2026); TNAU Agritech portal | University and government publications; licence terms not checked. Only individual recommended values are cited | See `DATA_VERIFICATION.md`; the ANGRAU document is from 2016-17 and covers the Southern zone |
| Crop coefficients Kc (`crops.py`) | FAO Irrigation and Drainage Paper 56, Table 12 | (c) FAO; terms of use not checked. Individual coefficients are cited with attribution | 13 crops verified, 4 partly, 3 not in the table |
| Schemes (`schemes.py`) | PIB releases, scheme portals and guidelines, AP Government Order and district pages | Government publications; licence terms not checked | 5 verified, 6 partly |
| Mandi prices (`mandis.py`) | **None. Invented illustrative placeholders.** | - | 37 of 37 unverified; labelled as placeholders in every tool output |
| Market coordinates (`mandis.py`) and gazetteer (`ap_locations.py`) | Written from model memory; 33 of 37 market points compared with the Open-Meteo geocoding API, which serves GeoNames data | GeoNames is published under CC BY 4.0 (as stated by GeoNames; not re-checked in this pass) | Market points agree within 4 km; the gazetteer was not checked |
| Costs of cultivation, yields, shelf life, spoilage rates (`crops.py`) | **None found** (cacp.da.gov.in is not reachable from the development machine) | - | Unverified |

