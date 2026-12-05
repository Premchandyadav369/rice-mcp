# AgriBench v1.0 Scorecard

- **Executed at:** `2026-12-05T14:44:34Z`
- **Overall Score:** **35/35 (100.0%)**
- **Total Runtime:** `2138.8 ms`

## Category Breakdown
| Category | Passed | Total | Pass Rate |
|---|---:|---:|---:|
| Soil Science | 4 | 4 | 100.0% |
| Fertilizer Stoichiometry | 5 | 5 | 100.0% |
| Crop Agronomy | 4 | 4 | 100.0% |
| Post-Harvest & Economics | 4 | 4 | 100.0% |
| Geospatial & Schemes | 3 | 3 | 100.0% |
| Safety & Provenance | 5 | 5 | 100.0% |
| Production Safety & Village Ops | 10 | 10 | 100.0% |

## Case Results
| ID | Category | Case | Status | Evidence | Latency (ms) |
|---|---|---|---|---|---:|
| `AB-01` | Soil Science | ICAR Acidic Soil & Lime Amendment | **PASS** | ratings={'Soil pH': 'Strongly Acidic', 'Organic Carbon': 'Low', 'Available Nitrogen (N)': 'Low', 'Available Phosphorus (P)': 'Low', 'Available Potassium (K)': 'Low'}, amendments=5 | 0.1 |
| `AB-02` | Soil Science | ICAR Sodic/Saline Soil & Gypsum | **PASS** | pH=Strongly Alkaline / Sodic, EC=Saline | 0.1 |
| `AB-03` | Soil Science | Balanced Soil Health High Confidence | **PASS** | score=94.0, rating=Good, conf=high | 0.1 |
| `AB-04` | Soil Science | USDA Soil Texture Triangle Accuracy | **PASS** | Nuzvid=Loam, Guntur=Clay, Rayalaseema=Sandy Loam | 0.0 |
| `AB-05` | Fertilizer Stoichiometry | DAP Nitrogen Credit Subtraction | **PASS** | target_N=48.56 kg/acre, supplied_N=48.56 kg/acre (err=0.00) | 0.1 |
| `AB-06` | Fertilizer Stoichiometry | ICAR Soil-Test +/-25% Adjustment | **PASS** | low/high N ratio=1.667 (expected 1.667) | 0.1 |
| `AB-07` | Fertilizer Stoichiometry | Hectare-to-Acre Exact Conversion | **PASS** | 1ha_total_N=119.99, P2O5=60.0 | 0.0 |
| `AB-08` | Fertilizer Stoichiometry | Oilseed SSP Sulphur Preference | **PASS** | products=['SSP (16% P2O5, 11% S)', 'Urea (46% N)', 'MOP (60% K2O)'], cost=₹4359.0 | 0.1 |
| `AB-09` | Fertilizer Stoichiometry | Legume Low Basal Nitrogen Discipline | **PASS** | target_N/acre=8.09 kg | 0.0 |
| `AB-10` | Crop Agronomy | Telugu & Hindi Crop Alias Resolution | **PASS** | resolved=['mango', 'chilli', 'groundnut', 'paddy'] | 0.2 |
| `AB-11` | Crop Agronomy | Rayalaseema Dryland Suitability | **PASS** | groundnut=98.6, red_gram=98.6, paddy=85.2 | 0.3 |
| `AB-12` | Crop Agronomy | Cool Rabi Recommendation | **PASS** | top_rabi_cool=['tomato', 'onion', 'mustard', 'wheat', 'chickpea'] | 0.2 |
| `AB-13` | Crop Agronomy | Seasonal Gating Discipline | **PASS** | cotton_in_rabi=excluded | 0.2 |
| `AB-14` | Post-Harvest & Economics | Q10 Thermal Mango Spoilage Curve | **PASS** | 25C_spoilage=8.72%, 40C_spoilage=24.65%, risk=Critical | 677.5 |
| `AB-15` | Post-Harvest & Economics | Cold-Chain Spoilage Reduction | **PASS** | ambient=20.02% vs cold_chain=3.79% | 634.4 |
| `AB-16` | Post-Harvest & Economics | Net Realization Accounting Identity | **PASS** | best=Bengaluru KR Market, net=₹53752.0, expected=₹53752.0 | 310.8 |
| `AB-17` | Post-Harvest & Economics | Farm Break-Even Identity | **PASS** | be_yield=8.4 qtl/acre, expected_net=₹586500.0 | 0.1 |
| `AB-18` | Geospatial & Schemes | AP Road Distance Estimation | **PASS** | Nuzvid-Vijayawada straight=37.8 km, road_est=48.3 km | 0.0 |
| `AB-19` | Geospatial & Schemes | Andhra Pradesh Scheme Inclusion | **PASS** | ap_schemes_found=11 | 0.1 |
| `AB-20` | Geospatial & Schemes | State Scheme Isolation | **PASS** | punjab_schemes=9 | 0.0 |
| `AB-21` | Safety & Provenance | Honest Mandi Fallback Disclosure | **PASS** | mode=reference_fallback, conf=low, records=4 | 309.8 |
| `AB-22` | Safety & Provenance | Reject Impossible Soil pH | **PASS** | rejected cleanly: Soil pH=15.5 is outside physically plausible agricultural range (2.5-11.0). | 0.0 |
| `AB-23` | Safety & Provenance | Reject Negative Farm Area | **PASS** | rejected cleanly: area_acres must be > 0 and <= 10,000. | 0.0 |
| `AB-24` | Safety & Provenance | Reject Unknown Crop Hallucination | **PASS** | rejected cleanly: Unknown crop 'unicorn_berries'. Call `search_crops` to list supported crops. | 1.1 |
| `AB-25` | Safety & Provenance | Universal Provenance Contract | **PASS** | verified provenance envelope across 5 tools | 0.3 |
| `AB-26` | Production Safety & Village Ops | Banned Pesticide Scanner (CIBRC) | **PASS** | flagged=2 banned chemicals | 0.0 |
| `AB-27` | Production Safety & Village Ops | Safe IPM Zero False Positives | **PASS** | false_positives=0 | 0.0 |
| `AB-28` | Production Safety & Village Ops | Deterministic Fertilizer Fact Card | **PASS** | fact=DAP: 132.0 kg (2.64 bags), Urea: 212.4 kg (4.25 bags), MOP: 202.5 kg ( | 0.1 |
| `AB-29` | Production Safety & Village Ops | Exact Liters Anti-Hallucination Guard | **PASS** | te=నీటిపారుదల (2.0 ఎకరాలు): Schedule Within 48h — 84,984 లీటర్లు (85.0 m³, నెట్ 9.45 mm) | 0.0 |
| `AB-30` | Production Safety & Village Ops | Privacy-Preserving Farm Persistence | **PASS** | farm_id=AP-DBE769D3, hash_len=24 | 13.0 |
| `AB-31` | Production Safety & Village Ops | Closed-Loop Irrigation Water Accounting | **PASS** | logged_48h_mm=15.0 (expected 15.0) | 10.3 |
| `AB-32` | Production Safety & Village Ops | Automatic Growth Stage Inference | **PASS** | 10d=initial, 75d=mid, 120d=late | 0.1 |
| `AB-33` | Production Safety & Village Ops | Consent-Based Portable Farm Export | **PASS** | schema=rice-farm-digital-twin/v1, events=1 | 10.1 |
| `AB-34` | Production Safety & Village Ops | WhatsApp Village Bot Registration & Logging | **PASS** | intents=['register_ok', 'water_logged'], farm_id=AP-6D94F539 | 10.6 |
| `AB-35` | Production Safety & Village Ops | Production Rate Limiter Guard | **PASS** | outcomes=[True, True, True, False] | 158.8 |
