# Agronomy methods

How each agronomy tool works: the method, the equations, the parameter tables with their source
URLs, and the known limits. Every source below was fetched on **2026-12-05** and the values in
the code were compared with it on that day. Nothing here was written from memory. Where a value
is a RICE choice and not from a source, it is labelled **heuristic**.

All tools return a `ToolEnvelope` (`data`, `provenance`, `confidence`, `limitations`, `warnings`)
and are exposed twice: as a REST route (`src/rice_mcp/routers/agronomy.py`) and as an MCP tool
(`src/rice_mcp/mcp_tools/agronomy.py`).

| Tool (MCP name) | REST route | Code |
| --- | --- | --- |
| `get_soil_water_balance` | `POST /api/agronomy/water-balance` | `agridatakit/intelligence/water_balance.py` |
| `estimate_water_stress_yield_loss` | `POST /api/agronomy/yield-loss` | `agridatakit/intelligence/yield_estimate.py` |
| `get_crop_calendar` | `GET /api/agronomy/crop-calendar` | `agridatakit/intelligence/crop_calendar.py` |
| `get_pest_disease_risk` | `GET /api/agronomy/pest-risk` | `agridatakit/intelligence/pest_risk.py` |
| `get_orchard_fertilizer` | `GET /api/agronomy/orchard-fertilizer` | `agridatakit/intelligence/orchard.py` |
| `get_crop_health_ndvi` | `GET` or `POST /api/agronomy/ndvi` | `agridatakit/connectors/satellite.py` |
| `get_cropping_system_advice` | `GET /api/agronomy/cropping-advice` | `agridatakit/intelligence/rotation.py` |

Tests: `tests/test_agronomy_ws_*.py` (offline; the three `live` tests run against Nuzvid).

---

## 1. Daily soil-water balance (`get_soil_water_balance`)

**Source:** FAO Irrigation and Drainage Paper 56 (Allen et al., 1998), chapter 8,
<https://www.fao.org/3/x0490e/x0490e0e.htm>; Table 19 in chapter 7,
<https://www.fao.org/3/x0490e/x0490e0c.htm>; Annex 8, <https://www.fao.org/3/x0490e/x0490e0p.htm>.

### Equations

| | Equation | FAO-56 |
| --- | --- | --- |
| Total available water | `TAW = 1000 (θFC − θWP) Zr` (mm) | Eq. 82 |
| Readily available water | `RAW = p · TAW` | Eq. 83 |
| Stress coefficient | `Ks = (TAW − Dr) / ((1 − p) TAW)` for `Dr > RAW`, else 1 | Eq. 84 |
| Daily balance | `Dr,i = Dr,i−1 − (P − RO)i − Ii − CRi + ETc,i + DPi` | Eq. 85 |
| Limits | `0 ≤ Dr ≤ TAW` | Eq. 86 |
| Deep percolation | water above field capacity drains the same day | Eq. 88 |
| Crop ET | `ETc = Kc · ET0`, under stress `ETc,adj = Ks · Kc · ET0` | Eq. 58, 81 |
| p for the day's ETc | `p = p(Table 22) + 0.04 (5 − ETc)`, limited to 0.1–0.8 | Table 22, note 2 |

Day order follows FAO-56 Example 38: rain and irrigation arrive early in the day
(`Dr,start = max(Dr,i−1 − P − I, 0)`), Ks is taken from `Dr,start`, then the day's ET is added.
Daily rain below `0.2 · ET0` is ignored (chapter 8: it "is normally entirely evaporated").
Runoff (RO) and capillary rise (CR) are taken as zero.

### Inputs

- **ET0 and rain:** Open-Meteo forecast API with `past_days` (default 60, max 92) and a 7-day
  forecast, daily `et0_fao_evapotranspiration` and `precipitation_sum`. Past days are model
  analyses for a ~9–11 km grid cell, not a rain gauge.
- **Irrigations:** given by the caller as `[{"date": "YYYY-MM-DD", "mm": 30}]`. `mm` is the depth
  applied; it is multiplied by the field application efficiency unless
  `irrigation_events_are_net` is true.
- **Kc:** from the RICE crop profile (`kc_stages`), or the caller's `kc`. On 2026-12-05 the
  profile's mid- and end-season Kc for rice, maize, groundnut, cotton, tomato, chickpea, soybean,
  onion and potato were compared with FAO-56 Table 12
  (<https://www.fao.org/3/x0490e/x0490e0b.htm>) and agree. All other crops, and the initial and
  development stage of every crop, were **not** checked; the tool warns when it uses them.
- **Soil:** `theta_fc` + `theta_wp` from a soil test, or `soil_texture`, or (if neither) the
  SoilGrids topsoil texture, with a warning. If SoilGrids fails, loam is **assumed**, the status
  becomes `partial` and the confidence `low`.

### Table 19: soil water characteristics (FAO-56)

The tool uses the midpoint of the `θFC − θWP` column and reports the TAW range for both ends.

| Texture | θFC (m³/m³) | θWP (m³/m³) | θFC − θWP | Used (mm/m) |
| --- | --- | --- | --- | --- |
| Sand | 0.07–0.17 | 0.02–0.07 | 0.05–0.11 | 80 |
| Loamy sand | 0.11–0.19 | 0.03–0.10 | 0.06–0.12 | 90 |
| Sandy loam | 0.18–0.28 | 0.06–0.16 | 0.11–0.15 | 130 |
| Loam | 0.20–0.30 | 0.07–0.17 | 0.13–0.18 | 155 |
| Silt loam | 0.22–0.36 | 0.09–0.21 | 0.13–0.19 | 160 |
| Silt | 0.28–0.36 | 0.12–0.22 | 0.16–0.20 | 180 |
| Silt clay loam | 0.30–0.37 | 0.17–0.24 | 0.13–0.18 | 155 |
| Silty clay | 0.30–0.42 | 0.17–0.29 | 0.13–0.19 | 160 |
| Clay | 0.32–0.40 | 0.20–0.24 | 0.12–0.20 | 160 |

Table 19 has no row for clay loam, sandy clay loam or sandy clay, and none for local names.
**Heuristic** mapping, always reported as a warning: clay loam → silt clay loam; sandy clay loam
→ sandy loam; sandy clay → clay; red loam / alluvial loam → loam; black cotton (clay) → clay.

### Table 22: rooting depth Zr and depletion fraction p (FAO-56)

| RICE crop | Table 22 row | Zr (m) | p | Note |
| --- | --- | --- | --- | --- |
| paddy | Rice | 0.5–1.0 | 0.20 | p is "0.20 of saturation"; ponded paddy is not modelled, the tool warns |
| groundnut | Groundnut (Peanut) | 0.5–1.0 | 0.50 | |
| chilli | Sweet Peppers (bell) | 0.5–1.0 | 0.30 | stand-in row (same species), warned |
| cotton | Cotton | 1.0–1.7 | 0.65 | |
| tomato | Tomato | 0.7–1.5 | 0.40 | |
| maize | Maize, Field (grain) | 1.0–1.7 | 0.55 | |
| banana | Banana | 0.5–0.9 | 0.35 | |
| red gram, black gram | Beans, dry and Pulses | 0.6–0.9 | 0.45 | group row, warned |
| green gram | Green Gram and Cowpeas | 0.6–1.0 | 0.45 | |
| onion | Onions – dry | 0.3–0.6 | 0.30 | |
| sugarcane | Sugar Cane | 1.2–2.0 | 0.65 | |
| coconut | Palm Trees | 0.7–1.1 | 0.65 | stand-in row, warned |
| chickpea | Chick pea | 0.6–1.0 | 0.50 | |
| wheat | Spring Wheat | 1.0–1.5 | 0.55 | |
| soybean | Soybeans | 0.6–1.3 | 0.50 | |
| potato | Potato | 0.4–0.6 | 0.35 | |
| mustard | Rapeseed, Canola | 1.0–1.5 | 0.60 | |
| **mango, turmeric** | not in Table 22 | – | – | the caller must pass `root_depth_m` and `depletion_fraction_p`; RICE does not guess |

Rooting depth used: the lower Table 22 value at mid and late season and for perennials (Table 22
note 1: "the smaller values for Zr may be used for irrigation scheduling"); 0.20 m at the initial
stage (Annex 8: "for many annual crops, Zr min can be estimated as 0.15 to 0.20 m"); halfway
between the two in the development stage (**heuristic** simplification of Annex 8 Eq. 8-1).

### Field application efficiency

FAO Irrigation Water Management Training Manual 4, Annex I, Table 8,
<https://www.fao.org/3/t7202e/t7202e08.htm>: surface (border, furrow, basin) 60 %, sprinkler
75 %, drip 90 %. (The older `get_irrigation_advice` uses 55 % for "flood"; this tool uses 60 %.)

### Output

`depletion_today_mm`, `raw_today_mm`, `taw_mm`, `ks_today`, `days_until_raw_exhausted` (0 = today,
null = not within 7 days), `irrigation_to_refill_today` (net mm, gross mm, litres for the area),
`schedule_7_days` (irrigate when `Dr ≥ RAW`, refill to field capacity, as in FAO-56 "Forecasting
or allocating irrigations"), `history_summary`, `initial_state_sensitivity`, `daily_history`.

### Known limits

- **Starting soil moisture is unknown.** Unless the caller gives `initial_depletion_mm`, the run
  starts at `Dr = RAW` (the assumption FAO-56 Example 38 makes). The tool also runs "soil was
  full" and "soil was dry" and reports the spread; if it is over 5 mm it warns. A history that
  includes one soaking rain or a logged full irrigation removes the problem.
- **Unlogged irrigation** makes the soil look drier than it is. The tool warns when it shows
  stress on half or more of the past days.
- No runoff, no capillary rise, one Kc for the whole window, one soil layer, no salinity.
- Not valid for ponded paddy.
- Rain and ET0 are gridded model values.

### Checks

`tests/test_agronomy_ws_water_balance.py` reproduces FAO-56 **Example 36** (TAW and RAW for
onion, tomato, maize on three soils), **Example 37** (the 10-day Ks / ETc,adj / depletion table)
and **Example 38** (the 10-day irrigation scheduling table, including 17 mm deep percolation on
day 1).

---

## 2. Expected yield loss from water stress (`estimate_water_stress_yield_loss`)

**Source:** FAO Irrigation and Drainage Paper 33 (Doorenbos and Kassam, 1979) as given in FAO-56
chapter 8, Eq. 90 and Table 24, <https://www.fao.org/3/x0490e/x0490e0e.htm>.

```
1 − Ya/Ym = Ky (1 − ETa/ETc)
```

`Ya/Ym` actual over maximum yield, `ETa/ETc` actual over unstressed crop evapotranspiration, `Ky`
the seasonal yield response factor. The result is "share of attainable yield lost to water
shortage". **It is not a yield forecast** and the tool says so in `data` and `limitations`.

`ETa` and `ETc` are either given by the caller or summed from the soil-water balance above over
`history_days`.

### Ky (FAO-56 Table 24, "Seasonal yield response functions from FAO I&D Paper No. 33")

| Crop | Ky | Crop | Ky |
| --- | --- | --- | --- |
| Banana | 1.2–1.35 | Potato | 1.1 |
| Cotton | 0.85 | Soybean | 0.85 |
| Groundnut | 0.70 | Sugarcane | 1.2 |
| Maize | 1.25 | Tomato | 1.05 |
| Onion | 1.1 | Wheat (winter / spring) | 1.05 / 1.15 |
| Pepper (used for chilli) | 1.1 | | |

Also in Table 24, without a RICE crop profile: alfalfa 1.1, beans 1.15, cabbage 0.95, citrus
1.1–1.3, grape 0.85, peas 1.15, safflower 0.8, sorghum 0.9, sugarbeet 1.0, sunflower 0.95,
watermelon 1.1.

Crops not in Table 24 (paddy, mango, chickpea, pulses, turmeric, coconut, mustard) return
`available: false` with "Yield response factor (Ky) not available"; no number is given.

### Known limits

- Seasonal Ky applied to part of a season is approximate; stress at flowering costs more than the
  same stress early or late (FAO-33 has per-stage Ky; not included).
- With a modelled ETa, every limit of the water balance carries over, above all unlogged
  irrigation.
- No other yield forecast is offered anywhere in this module: no sourced method was available.

---

## 3. Crop calendar (`get_crop_calendar`)

### Sowing windows

**Source A — district level:** ICAR-CRIDA District Agriculture Contingency Plans, section 1.12
"Sowing window for 5 major field crops (start and end of normal sowing period)":

- <https://www.icar-crida.res.in/CP/AndhraPradesh/Krishna.pdf>
- <https://www.icar-crida.res.in/CP/AndhraPradesh/Guntur.pdf>
- <https://www.icar-crida.res.in/CP/AndhraPradesh/Prakasam.pdf>
- <https://www.icar-crida.res.in/CP/AndhraPradesh/Chittoor.pdf>

The tables were read from the rendered PDF pages, not only from extracted text. Example, Krishna:

| Krishna | Paddy | Maize | Pulses | Groundnut | Cotton |
| --- | --- | --- | --- | --- | --- |
| Kharif rainfed | – | Jul 1st FN – Jul 2nd FN | Jun 1st FN – Jul 2nd FN | – | Jun 1st FN – Jul 2nd FN |
| Kharif irrigated | Jun 1st FN – Jul 2nd FN | Jul 1st FN – Jul 2nd FN | – | – | – |
| Rabi rainfed | – | – | Sep 1st FN – Oct 1st FN | Oct 2nd FN – Nov 1st FN | – |
| Rabi irrigated | Dec 2nd FN – Jan 1st FN | – | Oct 2nd FN | Nov 2nd FN – Dec 1st FN | – |

The other three districts are in `CRIDA_SOWING_WINDOWS` with the source wording kept in
`window_text`. Dates: 1st fortnight = 1–15, 2nd = 16–month end; week 1 = 1–7, 2 = 8–14,
3 = 15–21, "last" = 22–month end.

**Source B — state level, used only when the district table has no row for the crop:** ICAR
Kharif Agro-Advisories for Farmers 2025, Andhra Pradesh chapter (printed pages 8–11),
<https://www.icar.org.in/sites/default/files/Circulars/ICAR-En-Kharif-Agro-Advisories-for-Farmers-2025.pdf>:
rainfed maize June 15 – July 15; rainfed groundnut July – first week of August; pigeonpea first
fortnight of June (early varieties), second fortnight (medium and late); bengal gram October 15 –
November 15; blackgram and greengram second fortnight of June – second fortnight of July; cotton
June – mid-July (red soils), July – mid-August (black soils).

**No window** (the tool says "Sowing window not available for this crop"): everything else,
including mango, banana, coconut, chilli, tomato, turmeric, onion, and every district without a
loaded table (Kurnool, Anantapur, the Godavari districts, …).

**Heuristic:** districts created in 2022 are matched to the old district whose plan covers them
(NTR, Eluru → Krishna; Palnadu, Bapatla → Guntur; Tirupati → Chittoor). The tool warns each time.
Nuzvid is listed under Eluru in the RICE gazetteer and therefore uses the Krishna plan.

### Harvest date

`sowing date + duration_days_min … duration_days_max` from the RICE crop profile. That duration
is a curated value this workstream did **not** verify, and it is one range per crop, not per
variety. Not computed for mango and coconut.

### Onset-of-rains check

**Source:** ICAR Kharif Agro-Advisories 2025 (same URL):

- Andhra Pradesh chapter: "under rainfed conditions, maize should be sown only after a
  substantial rainfall (more than 50 mm)".
- Telangana chapter: "take-up sowing of rainfed crops … only after receipt of cumulative rainfall
  of 50-60 mm in light soils and 60-75 mm in heavy soils or the soil should be wet up to top
  15-20 cm depth".

Rule in the tool: rain in the last 7 days ≥ 50 mm (light soils) or ≥ 60 mm (heavy soils) →
"received"; reached only with the next 5 forecast days → "expected soon, wait until it has
fallen"; otherwise "not received". The 7-day window is a **heuristic**: the source gives the
amount, not the number of days. The Telangana wording is applied to Andhra Pradesh.

### Known limits

The CRIDA plans are undated and several years old (their crop statistics end between 2008 and
2018). Windows shift with variety, canal release and the season. Rain is gridded model rain.

---

## 4. Weather-driven pest and disease risk (`get_pest_disease_risk`)

Output per disease: `weather_favourable` low / medium / high for the last 7 days and for the
7-day forecast, the rule, the quoted source thresholds, the RICE cut-offs, the source URLs, and
"confirm in field". **No pesticide product or dose is ever returned** (a test enforces it).

Hourly temperature, relative humidity and rain come from Open-Meteo. Leaf wetness is not
measured; hours with RH ≥ 90 % stand in for it.

Each rule has two layers. The thresholds are quoted from the source. The step from thresholds to
low / medium / high (hours per day, days per week) is a **RICE heuristic** and has **not been
validated** against disease records for Andhra Pradesh.

| Disease (crops) | Thresholds from the source | Source | RICE cut-offs (heuristic) |
| --- | --- | --- | --- |
| Rice blast (paddy) | "favored by long periods of free moisture, high humidity (greater than 90%), little or no wind at night, and night temperatures above 68°F [20 °C]… optimum 77° to 82°F [25–28 °C]… Sporulation is greatest when relative humidity is above 93%." | UC IPM, Rice Blast: <https://ipm.ucanr.edu/agriculture/rice/rice-blast>. Qualitative conditions also in IRRI Rice Knowledge Bank: <http://www.knowledgebank.irri.org/training/fact-sheets/pest-management/diseases/item/blast-leaf-collar> | favourable night = night minimum ≥ 20 °C and ≥ 8 h of RH ≥ 90 % between 18:00 and 06:00; 0 nights in 7 = low, 1–2 = medium, ≥ 3 = high |
| Mango anthracnose (mango) | "C. gloeosporioides requires free water or relative humidity above 95% for conidial germination and appressorium formation"; "maximum conidial germination and sporulation was observed at 28 °C"; field data (Lucknow): minimum temperature 27 °C + morning RH ≥ 90 % + rain | Australasian Plant Pathology 49:285–294 (2020), open access: <https://link.springer.com/article/10.1007/s13313-020-00704-w> | wet day = rain ≥ 1 mm or ≥ 6 h of RH ≥ 95 %; 0 wet days in 7 = low, 1–2 = medium, ≥ 3 = high |
| Mango powdery mildew (mango) | "spread … across a broad daily range of temperature (50–88°F, 10–31°C) and relative humidity (60–90%)… For infection … the optimum condition is approximately 73.4°F (23°C) plus high relative humidity followed by an abrupt reduction of relative humidity" | Nelson (2008), Univ. of Hawaii CTAHR PD-46: <https://www.ctahr.hawaii.edu/oc/freepubs/pdf/pd-46.pdf> | day within range = 10–31 °C all day and mean RH 60–90 %; near optimum = also daily mean 20–26 °C, max RH ≥ 85 % and a fall of ≥ 30 points; ≥ 3 near-optimum days = high; 1–2, or ≥ 3 days within range = medium |
| Late blight (potato, tomato) | Hutton Criteria: "two consecutive days with a minimum temperature of 10°C and at least 6 hours each day with a relative humidity ≥90%". JHULSACAST (West Bengal): "7-day moving relative humidity (≥90%) period for ≥105 hours coupled with 7-day moving congenial temperature (7.2 to 26.6°C) for ≥150 hours" | AHDB: <https://horticulture.ahdb.org.uk/development-and-implementation-of-a-new-national-warning-system-for-potato-late-blight-in-great-britain-hutton-criteria>; Potato Journal abstract: <https://epubs.icar.org.in/index.php/PotatoJ/article/view/50164> | medium = a Hutton period whose humid hours are also at 7.2–26.6 °C (so hot humid weather is not flagged); high = the JHULSACAST numbers met in one 7-day block |

**Not covered, on purpose:** chilli thrips. The studies found (for example
<https://horizonepublishing.com/journals/index.php/PST/article/view/7322>) report correlations of
thrips counts with weather, not thresholds, so there is nothing to cite for a rule.

### Known limits

- Weather favourability is not disease presence: inoculum, variety and crop stage are unknown.
- The rice blast and powdery mildew thresholds come from California and Hawaii; the late blight
  rules from Great Britain and north India. None is calibrated for Andhra Pradesh.
- On 2026-12-05 for Nuzvid all three humid-weather rules gave "high" for the forecast week while
  the past week gave low to medium: the forecast had 8–11 hours of RH ≥ 90 % every night, the
  analysed past week 0–7. Forecast humidity may be biased high, so the forecast level is weaker
  evidence, and the rules as they stand probably over-warn in the humid season. They need
  checking against field scouting before a pilot relies on them.

---

## 5. Orchard fertilizer by tree age (`get_orchard_fertilizer`)

The per-hectare N-P-K in the RICE crop profile does not fit an orchard; these tables are per tree.

### Mango — National Horticulture Board, "Mango – Fertilizer Requirements"

<https://nhb.gov.in/bulletin_files/fruits/mango/man007.pdf> (table read from the rendered page)

| Age (years) | FYM (kg) | N (g) | P (g) | K (g) |
| --- | --- | --- | --- | --- |
| 1 | 5 | 100 | 50 | 100 |
| 2 | 10 | 200 | 100 | 200 |
| 3 | 15 | 300 | 200 | 300 |
| 4 | 20 | 400 | 300 | 400 |
| 5 | 25 | 500 | 400 | 500 |
| 6 | 30 | 600 | 500 | 600 |
| 7 | 35 | 700 | 500 | 700 |
| 10th onwards | 50 | 1000 | 500 | 1000 |

- The bulletin prints **no row for years 8 and 9**. The tool returns the year-7 row as the lower
  bound and the year-10 row as the upper bound and does not interpolate.
- The bulletin heads the columns "N (g)", "P (g)", "K (g)" and does not say whether P and K are
  oxides. The tool repeats the labels as printed and says so.
- Cross-reference shown with the result: the ICAR Kharif Agro-Advisory 2025, Andhra Pradesh
  chapter (pp. 13–14) gives, for trees over 10 years in full bearing, "N P and K @1 kg each
  (2.2 kg Urea, 1.6 kg MOP and 6 kg SSP)", i.e. 1 kg P where NHB gives 500 g.
- Timing (NHB): all FYM and half the N, P, K during the monsoon, the rest at its end.

### Coconut — ICAR-CPCRI Technical Bulletin No. 133 "Coconut", Table 4 (g/palm)

<https://cpcri.gov.in/filemgr/webfs/publication/Coconut_English_No133.pdf>

| Age | May–June N / P2O5 / K2O | Sept–Oct N / P2O5 / K2O |
| --- | --- | --- |
| First year | planting | 50 / 40 / 135 |
| Second year | 50 / 40 / 135 | 110 / 80 / 270 |
| Third year | 110 / 80 / 270 | 220 / 160 / 540 |
| Fourth year onwards | 170 / 120 / 400 | 330 / 200 / 800 |

Adult total: 500 g N, 320 g P2O5, 1200 g K2O per palm per year.

### Banana — NHB, "Banana – Manuring & Fertilization" (source: NRC Banana)

<https://nhb.gov.in/bulletin_files/fruits/banana/ban007.pdf>. Banana is dosed per plant by month
after planting, in grams of fertilizer product (urea / SSP / MOP):

| Variety group | 3rd month | 5th month | 7th month |
| --- | --- | --- | --- |
| Poovan, Rasthali, Karpuravalli | 140 / 155 / 130 | 230 / 155 / 320 | 90 / – / 175 |
| Dwarf Cavendish, Robusta, Nendran | 15 / 155 / 130 | 250 / 105 / 320 | 150 / – / 225 |
| Other varieties | 110 / 110 / 130 | 155 / 110 / 300 | 90 / – / 160 |

The "15 g urea" cell is reproduced as printed; it may be a misprint in the bulletin and the tool
warns about it. The tissue-culture schedule from the same page is also returned.

### Known limits

General national recommendations, undated bulletins, not soil-test based and not specific to
Andhra Pradesh varieties (except the ICAR cross-reference). Other crops: "not available".

---

## 6. Satellite crop health (`get_crop_health_ndvi`)

**Data:** Copernicus Sentinel-2 Level-2A surface reflectance, bands B04 (red) and B08 (near
infrared), **10 m pixels**, about one pass every 5 days. Found through the Element 84 Earth
Search STAC API (<https://earth-search.aws.element84.com/v1>, collection `sentinel-2-l2a`); pixels
read from the public cloud-optimised GeoTIFFs in the AWS open-data bucket
(<https://registry.opendata.aws/sentinel-2-l2a-cogs/>). **No API key.** Probed from this sandbox
on 2026-12-05: both answer; a Nuzvid request for 8 passes took 2.4 s and downloaded 17 MB.
MODIS (250 m) was not needed and is not used.

**Method**

1. STAC search for scenes over the plot in the last `days` (default 60), one scene per date.
2. Plot pixels: a `buffer_m` square around the point (default 10 m → 3 × 3 pixels, about
   0.2 acre) or the pixels whose centre lies inside the `polygon` (up to 2,500 pixels = 25 ha).
   WGS84 → UTM is computed in the module (checked against pyproj: difference under 1 mm).
3. Read the scene classification layer (SCL, 20 m) for the plot. Only classes 4 vegetation,
   5 not vegetated, 6 water and 7 unclassified count as clear; cloud shadow (3), cloud (8, 9),
   thin cirrus (10), snow (11), dark (2), defective (1) and no data (0) are dropped. If less than
   half of the plot is clear, the pass is listed as `cloudy` with **no NDVI**.
4. Otherwise read B04 and B08 for the plot and compute, per clear pixel,
   `NDVI = (NIR − Red) / (NIR + Red)`, then mean, median, minimum and maximum.
5. Change: latest clear NDVI against the previous clear pass and against the mean of all earlier
   clear passes. A change under 0.05 is called "steady" (**heuristic**).

**COG reader.** The project has no raster library, so `satellite.py` contains a small reader for
tiled, deflate-compressed, horizontally-predicted classic TIFFs using HTTP range requests
(`httpx` + `zlib`). On 2026-12-05 its output was compared with rasterio on a real scene (red, NIR
and SCL windows, one crossing a tile boundary): identical values. rasterio is not a dependency.

**Reflectance offset.** ESA products since processing baseline 04.00 carry a −1000 DN offset.
Earth Search stores COGs with the offset already applied and flags that with
`earthsearch:boa_offset_applied: true`; then reflectance = DN × 0.0001. The flag is known to be
wrong for some scenes (<https://github.com/Element84/earth-search/issues/71>). When the flag is
not true the tool applies the declared offset, marks the observation
`reflectance_offset_uncertain`, and falls back to no offset if that gives non-positive
reflectance.

### Known limits

- NDVI measures green cover, not its cause. A fall can be harvest, ripening, leaf fall, drought,
  waterlogging, pest or disease.
- Edge pixels mix in bunds, roads and neighbours; in orchards the inter-row is in the signal.
- Clouds: in the monsoon there may be no clear pass for weeks. The SCL mask misses some thin
  cloud, haze and shadow edges.
- The "steady / rising / falling" threshold is not calibrated per crop.
- Each clear pass costs 1–2 MB of download; results are cached per scene and plot for 30 days.
- The gazetteer point for a town is the town, not a field: give the plot's own coordinates.

---

## 7. Intercropping, rotation and micronutrients (`get_cropping_system_advice`)

A lookup table (`ADVICE` in `rotation.py`). Nothing is computed. Each entry is a sentence copied
from a source, returned with the source and page. Crops or topics without an entry return "no
sourced advice loaded".

Sources:

- ICAR Kharif Agro-Advisories for Farmers 2025, Andhra Pradesh chapter, printed pages 7–14
  (URL in section 3). Pages 7–10 and 13 were read from the rendered PDF; pages 11, 12 and 14
  from extracted text.
- NHB banana bulletin, "Nutritional Deficiency" (URL in section 5).
- NHB mango bulletin and ICAR-CPCRI coconut bulletin (URLs in section 5).

| Topic | Entries |
| --- | --- |
| Intercropping / border crops | groundnut + redgram 7:1 / 11:1 / 15:1; bajra / jowar border rows around groundnut; maize with sorghum border and cowpea intercrop; sunflower : groundnut 2:4, sunflower : redgram 2:1; non-Bt cotton / redgram refuge around Bt cotton; jowar + redgram 1:2; ragi + redgram 8:2, ragi : field bean 8:1; bajra : redgram / groundnut 2:1; coconut intercrops by garden age |
| Rotation | green manure (dhaincha, sunhemp, pillipesara, cowpea) before paddy; foxtail millet before chickpea in rainfed black soils |
| Micronutrients / secondary nutrients | cotton (Mg, Zn, B); blackgram and greengram (Fe); sugarcane (Zn, Fe); sunflower (S, B); bengal gram (S); mango (ICAR spray mix; NHB "not as a routine"); banana (Zn, Fe, B, Mn, Cu, Mg, Ca, S); coconut (Mg, B) |

### Known limits

A small table: only what these documents say. A missing entry does not mean a practice is not
recommended. The ICAR advisory is for kharif 2025. Micronutrients should follow a soil or leaf
test or clear symptoms. No rotation table by district was found in the time available.

---

## What is heuristic, in one place

| Item | Where |
| --- | --- |
| Texture classes missing from FAO-56 Table 19 mapped to a listed class | water balance |
| Root depth in the development stage; 0.20 m at the initial stage (top of the FAO range) | water balance |
| Starting depletion = RAW when the caller gives none | water balance |
| 2022 districts mapped to the older district's plan | crop calendar |
| 7-day window for the 50 / 60 mm sowing rain | crop calendar |
| Hours-per-day and days-per-week cut-offs for low / medium / high; RH ≥ 90 % as leaf wetness | pest risk |
| NDVI change of 0.05 as "noticeable"; "half the plot clear" as the cloud cut-off | satellite |

## Not built

- A yield forecast (only the water-stress loss share): no sourced method.
- Chilli thrips risk: no published threshold rule found.
- Root depth and p for mango and turmeric: not in FAO-56; the caller must supply them.
- Sowing windows for horticultural crops and for districts other than the four loaded.
