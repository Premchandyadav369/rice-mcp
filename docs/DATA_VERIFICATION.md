# Data verification record

Checked on **2026-12-05**. This file says, for every curated dataset in `src/agridatakit/datasets/`, what was
checked against a source, what was corrected, and what is still unverified.

**Read this first.** Until this check, every value in these datasets had been written from a language model's
memory and stamped "verified 2026-04-01". Nobody had checked any of it. Most of it is still unchecked:

| Dataset | Rows | Verified | Partly verified | Unverified |
|---|---:|---:|---:|---:|
| Crops (`datasets/crops.py`), rows | 20 | 0 | 18 | 2 |
| Crops, field groups (20 crops x 10 groups) | 200 | 36 | 14 | 150 |
| Schemes (`datasets/schemes.py`) | 11 | 5 | 6 | 0 |
| Banned / restricted pesticides (`datasets/pesticides.py`) | 61 | 47 | 14 | 0 |
| Minimum support prices (`datasets/msp.py`) | 23 | 23 | 0 | 0 |
| Fertilizer prices (`datasets/msp.py`) | 4 | 3 | 1 | 0 |
| Mandi prices (`datasets/mandis.py`) - illustrative placeholders | 37 | 0 | 0 | 37 |

- A crop row counts as verified only if all ten of its field groups are; none is. The second crops line is the
  more useful one: of 200 crop field groups, 150 are still unverified.
- **Costs of cultivation, shelf life, spoilage rates, water requirements, temperature ranges and soil textures
  are unverified for all 20 crops.** So are most yields, most durations and most pH ranges.
- **The mandi prices are invented.** They cannot be verified and are now labelled as illustrative placeholders.

## How to ask the code

```python
from agridatakit.datasets.verification import verification_for, trust_note, dataset_trust

verification_for("crops", "chilli", "fertilizer_dose")   # VerificationRecord(status, sources, checked_on, note)
verification_for("schemes", "apmip").status               # "partly_verified"
trust_note("crops", "banana", "fertilizer_dose")          # one line for a tool's `limitations`
dataset_trust()                                           # the table above, as a dict
```

Statuses: `verified` (a fetched official source states this value), `partly_verified` (a source supports it only in
part: a proxy row, one season or zone, a derived figure, a secondary citation), `unverified` (not checked, or the
check failed; the value is from model memory). Unknown rows and fields are reported as `unverified`.

The tools pass these on: `calculate_fertilizer`, `calculate_farm_profit`, `recommend_crop`, `find_schemes`,
`get_mandi_prices`, `compare_commodities` and `compare_markets_net_profit` now state the status in
`provenance`, lower `confidence` when the data is unverified, and add a line to `limitations`.

## How the sources were read (and the limits of that)

The check ran on a machine outside India. Many Indian government hosts refuse such connections (HTTP 403 or a
timeout): ppqs.gov.in, agmarknet.gov.in, cacp.da.gov.in, soilhealth.dac.gov.in, pmksy.gov.in, midh.gov.in,
agriinfra.dac.gov.in, agritech.tnau.ac.in, angrau.ac.in, nabard.org and the `*.ap.gov.in` scheme portals.
Each source below therefore records how it was read:

- **fetched directly**: the document itself was downloaded and read here;
- **fetch proxy**: the page was fetched by a proxy service because the host blocks direct access;
- **search-provider text extract**: the text a web-search provider holds for that official URL. This is the weakest
  form: it can be truncated and it is the provider's copy, not a fresh download. It is named wherever it was used;
- **Internet Archive copy** or **copy on a non-government host** of an official document.

A value was marked `verified` only where the text read by one of these routes states it. 27 sources:

| Key | Document | URL | How it was read |
|---|---|---|---|
| cibrc_banned_2026 | CIB&RC / DPPQS: List of pesticides which are banned, refused registration and restricted in use (updated 31.07.2026) | <https://ppqs.gov.in/sites/default/files/list_of_pesticides_which_are_banned_refused_registration_and_restricted_in_use.pdf> | text extract of this URL returned by a web-search provider (host blocks direct access); the extract omits banned-list entries 37 onward and sections B-C |
| cibrc_banned_2021 | CIB&RC / DPPQS: List of pesticides which are banned, refused registration and restricted use (as on 01.03.2021), full text | <http://web.archive.org/web/20221030230446/http://ppqs.gov.in/sites/default/files/list_of_pesticides_which_are_banned_refused_registration_and_restricted_in_use.pdf> | Internet Archive copy (host blocks direct access) |
| cibrc_herbicides_mup_2026 | CIB&RC: Major uses of pesticides - herbicides (as on 30.09.2026) | <https://ppqs.gov.in/sites/default/files/4.%20Herbicides%20MUP%20as%20on%2030.09.2026.pdf> | text extract of this URL returned by a web-search provider (host blocks direct access) |
| angrau_rars_tirupati_2016 | ANGRAU, RARS Tirupati: Southern Zone production recommendations for kharif & rabi 2016-17 | <https://rarstpt.org/wp-content/uploads/2021/07/Management-practices-for-2015-16.pdf> | fetched directly |
| cess_ap_fertiliser_2026 | CESS Hyderabad for RySS / Dept of Agriculture, Govt of AP (March 2026): Fertiliser consumption, costs and returns in AP, Tables 3.12-3.13 quoting ANGRAU Vyavasaya Panchangam doses | <https://apcnf.in/wp-content/uploads/2026/05/Fertliser-Consumption-Costs-Returns-Final-Report_30_03_2026_CESS-1.pdf> | fetched directly; secondary citation of ANGRAU |
| icar_iiss_gfr_2026 | ICAR-Indian Institute of Soil Science: District-wise general fertilizer recommendations for major crops in India (June 2026) | <https://icar-ciah.org/include/pdf/advisory/2026/jun_2026/GFR_district_wise_03062026.pdf> | fetched directly |
| tnau_mango | TNAU Agritech Portal: Horticulture - Fruits - Mango | <https://agritech.tnau.ac.in/horticulture/horti_fruits_mango.html> | fetched through a fetch proxy (host blocks direct access from outside India) |
| tnau_banana | TNAU Agritech Portal: Horticulture - Fruits - Banana | <https://agritech.tnau.ac.in/horticulture/horti_fruits_banana.html> | fetched through a fetch proxy (host blocks direct access from outside India) |
| fao56_table12 | FAO Irrigation and Drainage Paper 56, Chapter 6, Table 12: single crop coefficients Kc ini / Kc mid / Kc end | <https://www.fao.org/3/x0490e/x0490e0b.htm> | fetched directly |
| pib_msp_kharif_2026_27 | PIB 13 May 2026: Cabinet approves MSP for kharif crops for marketing season 2026-27 | <https://www.pib.gov.in/PressReleasePage.aspx?PRID=2260617> | fetched through a fetch proxy (host blocks direct access from outside India) |
| pib_msp_rabi_2027_28 | PIB 30 Sep 2026: Cabinet approves MSP for rabi crops for marketing season 2027-28 | <https://www.pib.gov.in/PressReleasePage.aspx?PRID=2316956> | fetched through a fetch proxy (host blocks direct access from outside India) |
| ls_usq_2408_fert_prices | Lok Sabha unstarred question 2408 answered 13.02.2026, Dept of Fertilizers: MRP of urea, DAP and MOP | <https://sansad.in/getFile/loksabhaquestions/annex/187/AU2408_7DUvno.pdf?source=pqals> | fetched directly |
| ls_sq_401_fert_prices | Lok Sabha starred question 401 answered 28.03.2025, Dept of Fertilizers: prices of fertilizers (annexure: average MRP per quintal) | <https://sansad.in/getFile/loksabhaquestions/annex/184/AS401_134ihG.pdf?source=pqals> | fetched directly |
| pib_pmkisan | PIB 8 Aug 2023: PM-KISAN, Rs 6000 a year in three instalments of Rs 2000 | <https://www.pib.gov.in/PressReleasePage.aspx?PRID=1946816> | text extract of this URL returned by a web-search provider (host blocks direct access) |
| ap_go_ms_33_annadata | Govt of Andhra Pradesh G.O.Ms.No.33 dated 01.08.2025: Annadatha Sukhibhava - PM Kisan scheme guidelines | <https://sz9hqtwyx4u8lkom.public.blob.vercel-storage.com/sources/state-ap-annadatha-sukhibhava-go-ms-33-2025-08-01.pdf> | copy of the official document on a non-government host |
| hindu_annadata_2026 | The Hindu, 18 June 2026: Annadatha Sukhibhava, PM-KISAN benefits to be released in A.P. on June 20 | <https://www.thehindu.com/news/national/andhra-pradesh/annadatha-sukhibhava-pm-kisan-benefits-to-be-released-in-ap-on-june-20/article71117796.ece> | fetched directly; press report, not a government source |
| pib_pmfby_2026 | PIB 10 Mar 2026: PMFBY farmer premium caps (2% kharif, 1.5% rabi, 5% commercial/horticultural) | <https://www.pib.gov.in/PressReleasePage.aspx?PRID=2237736> | text extract of this URL returned by a web-search provider (host blocks direct access) |
| pib_kcc_miss_2026 | PIB 11 Mar 2026: Kisan Credit Card and Modified Interest Subvention Scheme | <https://pib.gov.in/PressReleasePage.aspx?PRID=2238004> | fetched through a fetch proxy (host blocks direct access from outside India) |
| shc_support_page | Soil Health Card portal: support page (12 parameters) | <https://www.soilhealth.dac.gov.in/support> | text extract of this URL returned by a web-search provider (host blocks direct access) |
| pib_pdmc_2026 | PIB 29 Aug 2026: Per Drop More Crop, 55% for small and marginal farmers and 45% for others, up to 5 ha | <https://www.pib.gov.in/PressReleasePage.aspx?PRID=2304480> | fetched through a fetch proxy (host blocks direct access from outside India) |
| apmip_krishna_district | Krishna District, Govt of Andhra Pradesh: Andhra Pradesh Micro Irrigation Project (APMIP) | <https://krishna.ap.gov.in/apmip> | fetched directly |
| apmip_tirupati_district | Tirupati District, Govt of Andhra Pradesh: Andhra Pradesh Micro Irrigation Project (APMIP) | <https://tirupati.ap.gov.in/andhra-pradesh-micro-irrigation-project-apmip> | fetched directly |
| ls_usq_1554_enam_ap | Lok Sabha unstarred question 1554 answered 09.12.2025: APMCs integrated with e-NAM, Annexure I list of 33 e-NAM mandis in Andhra Pradesh (SFAC copy) | <https://sfacindia.com/UploadFile/Statistics/L.S.Q.%20Dy.%20No.%201554%20dt.%2009.12.2025.pdf> | text extract of this URL returned by a web-search provider (host blocks direct access) |
| midh_guidelines_2025 | MIDH Operational Guidelines 2025 (NCCD copy): credit-linked back-ended assistance 35% general / 50% NE, Himalayan and scheduled areas | <https://www.nccd.gov.in/uploads/MIDH_Operational_Guidelines_2025_478eb946da.pdf> | text extract of this URL returned by a web-search provider (host blocks direct access) |
| aif_main_features | Agriculture Infrastructure Fund portal: main features and FAQs | <https://agriinfra.dac.gov.in/Home/MainFeatures> | text extract of this URL returned by a web-search provider (host blocks direct access) |
| smam_guidelines_2026 | Revised SMAM Guidelines, August 2026 | <https://agrimachinery.nic.in/Files/Guidelines/SMAM_2026.pdf> | fetched directly |
| open_meteo_geocoding | Open-Meteo Geocoding API (GeoNames data, CC BY 4.0) | <https://geocoding-api.open-meteo.com/v1/search> | fetched directly |

## Values corrected (old -> new)

### Recommended fertilizer dose, N-P2O5-K2O kg/ha (`recommended_npk_kg_per_ha`)

| Crop | Old | New | Source and reason |
|---|---|---|---|
| paddy | 120-60-40 | 80-60-40 | ANGRAU RARS Tirupati: 80-60-40 in kharif, 120-60-40 in rabi. The old value was the rabi dose applied to every season. The tool still has one dose per crop, so the kharif dose is used and the rabi dose is stated in `limitations`. |
| mango | 100-50-100 | 100-100-100 | Mango is dosed per tree by age (ANGRAU: 100 g N, P2O5, K2O per tree per year of age, 1 kg each from year 10). No source supports a per-hectare figure; the new one is derived for mature trees at 100 trees/ha and is marked partly verified. |
| chilli | 150-60-80 | 300-60-120 | ANGRAU RARS Tirupati, irrigated chilli. |
| cotton | 120-60-60 | 150-60-60 | ANGRAU RARS Tirupati: hybrids 48-24-24 kg/acre, Bt hybrids 25% more N (derived). |
| tomato | 120-60-60 | 100-50-50 | ANGRAU RARS Tirupati. |
| red gram | 20-50-20 | 20-50-0 | ANGRAU RARS Tirupati; CESS 2026 quoting Vyavasaya Panchangam. No potash is recommended. |
| black gram | 20-50-20 | 20-50-0 | Same. |
| green gram | 20-40-20 | 20-50-0 | ANGRAU RARS Tirupati (one dose for black gram and green gram). |
| onion | 100-50-50 | 100-50-60 | ANGRAU RARS Tirupati. |
| chickpea | 20-50-20 | 20-50-0 | ANGRAU RARS Tirupati (20 N, 50 P2O5, 40 S). CESS quotes a different figure; not reconciled, so partly verified. |
| soybean | 25-60-40 | 30-60-40 | ANGRAU RARS Tirupati (Rhizobium-inoculated seed). |

Checked and left unchanged: groundnut 20-40-50 (matches ANGRAU), sugarcane 225-100-120 (ANGRAU: 224-100-120),
maize 150-60-50 (sources disagree; partly verified). **Banana 200-60-250 is not supported by any source and is
probably several times too low** (banana is dosed per plant); no Andhra Pradesh figure was found, so it is left
unchanged, marked unverified, and the fertilizer tool reports low confidence for it. Turmeric, coconut, wheat,
potato and mustard doses were not checked.

### Other crop fields

| Crop | Field | Old | New | Source |
|---|---|---|---|---|
| groundnut | duration (days) | 100-120 | 105-130 | ANGRAU RARS Tirupati varietal table |
| banana | duration (days) | 300-365 | 365-455 | TNAU: harvest 12-15 months after planting |
| maize | optimal pH | 5.8-7.5 | 6.5-7.5 | ANGRAU RARS Tirupati |
| groundnut | Kc initial | 0.45 | 0.40 | FAO-56 Table 12, legume group |
| maize | Kc initial | 0.35 | 0.30 | FAO-56 Table 12, cereal group |
| wheat | Kc initial | 0.35 | 0.30 | FAO-56 Table 12, spring wheat / cereal group |
| red gram | Kc mid | 1.05 | 1.15 | FAO-56 Table 12, legume group (pigeon pea is not listed) |

FAO-56 lists Kc ini, Kc mid and Kc end only. The dataset's fourth value, "development", is not a FAO value; it was
left as it was and is noted as RICE's own in-between figure. Mango, turmeric and coconut are not in Table 12.

### Reference price replaced by the notified MSP (Rs per quintal)

For the 11 crops that have an MSP, `reference_price_inr_per_qtl` (an invented "typical price") was replaced by the
latest notified MSP, and the tools now say it is an MSP and not a market price.

| Crop | Old | New (MSP) | Season |
|---|---:|---:|---|
| paddy | 2320 | 2441 (common) | KMS 2026-27 |
| maize | 2250 | 2410 | KMS 2026-27 |
| groundnut | 6400 | 7517 | KMS 2026-27 |
| cotton | 7200 | 8267 (medium staple) | 2026-27 |
| red gram | 7600 | 8450 | KMS 2026-27 |
| black gram | 7400 | 8200 | KMS 2026-27 |
| green gram | 8400 | 8780 | KMS 2026-27 |
| soybean | 4892 | 5708 | KMS 2026-27 |
| chickpea | 5800 | 5958 | RMS 2027-28 |
| wheat | 2425 | 2610 | RMS 2027-28 |
| mustard | 5950 | 6613 | RMS 2027-28 |

The reference prices of mango, chilli, tomato, banana, turmeric, onion, sugarcane, coconut and potato have no MSP
and no checked source; they are unverified. (Sugarcane has a Fair and Remunerative Price; it was not checked.)

### Fertilizer prices (`FERTILIZER_MRP_50KG_INR`, now defined in `datasets/msp.py`)

| Product | Old (Rs / 50 kg) | New | Source and reason |
|---|---:|---:|---|
| Urea | 266.50 | 269 | Lok Sabha replies: Rs 242 per **45 kg** bag before coating charge and taxes (Rs 5.37-5.38/kg). The old figure was a 45 kg bag price used as if it were 50 kg. The tool counts 50 kg units, so the price of 50 kg is used. |
| DAP | 1350 | 1350 | Unchanged; confirmed (2025-26, as on January 2026). |
| MOP | 1650 | 1700 | Average MRP Rs 1700.23 per 50 kg (2025-26, as on January 2026). |
| SSP | 480 | 507 | Average MRP of powdered SSP Rs 1013.90 per quintal (2024-25, as on March 2025); older, so partly verified. |

### Banned and restricted pesticides (`HAZARDOUS_OR_BANNED_CHEMICALS`)

The 9-entry hand-written table was replaced by 61 rules built from the official CIB&RC list.

| Chemical | Old claim | Now | Why |
|---|---|---|---|
| carbofuran | "Strictly restricted / phased out" | Restricted: all formulations except 3% CG are to be stopped from use; 50% SP banned | Official list, S.O. 4294(E) of 03.10.2023 and S.O. 678(E) of 2001. |
| paraquat | Listed beside banned products as "highly toxic herbicide with no antidote" | Only paraquat dimethyl sulphate is banned; paraquat dichloride 24% SL is registered | Banned list and CIB&RC registered-uses list. The "no antidote" statement was removed: no toxicity source was fetched. |
| methyl parathion, phorate, phosphamidon, monocrotophos | Carried WHO hazard classes (Ia / Ib) | WHO classes removed | WHO classification was not checked. The bans themselves are confirmed. |
| monocrotophos | "Banned on vegetables" | Restricted: banned for use on vegetables | Confirmed, S.O. 1482(E) of 10.10.2005. |
| endosulfan, dichlorvos | Banned | Banned | Confirmed in the list updated 31.07.2026. |
| phorate, phosphamidon, triazophos | Banned | Banned, marked partly verified | Confirmed in the full list as on 01.03.2021; their entries lie in the part of the 2026 list that could not be read. |
| (new) | absent | 40 more banned-product rules (46 rules now cover all 49 entries of the banned list), including dicofol, dinocap and methomyl (2023) and carbaryl, benomyl, diazinon, fenthion, alachlor (2018) | Official list. |
| (new) | absent | Crop-specific restrictions of 2023: malathion (not on tomato, mango, brinjal, bhindi and others), oxyfluorfen (not on potato, groundnut), chlorpyriphos, dimethoate, mancozeb, quinalphos; plus aluminium phosphide, captafol, DDT, fenitrothion, methyl bromide, trifluralin | Official list. |

Side finding: the ANGRAU and TNAU practice documents used above still recommend products that are now banned
(carbaryl, phorate, phosphamidon, fenthion, methyl parathion, monocrotophos on vegetables). The scanner flags them.

### Schemes (`datasets/schemes.py`)

| Scheme | What changed |
|---|---|
| Annadata Sukhibhava | Benefit was a vague "top-up"; now Rs 20,000 per family per year including Rs 6,000 PM-KISAN (G.O.Ms.No.33 of 01.08.2025). Eligibility rewritten from the Order. URL `apagrisnet.gov.in` -> `annadathasukhibhava.ap.gov.in`. |
| KCC | States 7% with 3% prompt-repayment subvention on loans up to Rs 3 lakh, and that PIB also reports a Rs 5 lakh limit (not settled). URL `nabard.org` -> `fasalrin.gov.in`. |
| Soil Health Card | "Free/subsidized" removed (fee not checked). 12 parameters confirmed. |
| PMKSY Per Drop More Crop | 55% / 45% confirmed; "up to 5 hectares per beneficiary" added; "SC/ST higher subsidy" removed (not in the source). |
| APMIP | Slabs rewritten from two AP district pages (100% / 90% / 70% / 50%; sprinklers 55%). **`apmip.ap.gov.in` has no DNS record**; URL -> `horticulturedept.ap.gov.in` (named as the APMIP site by Krishna district). The "up to 5 hectares" and crop-priority claims were removed. |
| e-NAM | URL `www.enam.gov.in` (timed out) -> `enam.gov.in/web/` (HTTP 200). The five AP mandis named are confirmed e-NAM mandis. |
| MIDH | "35%-50% subsidy" made precise: 35% general areas, 50% NE / Himalayan / scheduled areas, credit-linked and back-ended. |
| AIF | Confirmed; added "no capital subsidy". |
| SMAM | Rates rewritten from the August 2026 guidelines; "40%-75% for Kisan Drones" removed (not found). |
| PM-KISAN, PMFBY | Confirmed; PMFBY wording changed to "at most". |

The `documents_required` lists were not checked for any scheme.

### Mandi prices (`datasets/mandis.py`)

- Real prices could not be obtained: agmarknet.gov.in answered HTTP 403, `api.data.gov.in` refuses connections, and
  the e-NAM trade-data pages and Ajax endpoints returned the site's 404 page.
- The 37 records are therefore renamed `ILLUSTRATIVE_PLACEHOLDER_MANDI_RECORDS` (the old name remains as an
  alias for imports). Their `arrival_date`, formerly a made-up "2026-04-01", now reads
  "no date - illustrative placeholder, not a real price". The fallback output of `get_mandi_prices` carries the
  placeholder warning in `provenance.source`, `limitations` and `warnings`, has no source URLs, and confidence 0.10.
- Coordinates of 33 of the 37 markets (26 towns) were compared with the Open-Meteo geocoder: all within 4 km of
  the town centre, none changed. Not checked: Bengaluru Binny Mill Fruit Market, Bengaluru KR Market, Hyderabad Bowenpally Market, Hyderabad Gaddiannaram Fruit Market.
- District corrected: Ravulapalem "East Godavari" -> "Dr. B.R. Ambedkar Konaseema" (e-NAM mandi list).
- Whether markets of exactly these names exist was not checked.

## Not done

- Costs of cultivation (CACP): cacp.da.gov.in is blocked from here; no official per-acre cost was found. Unverified.
- Yields: only paddy and mango were compared with a source. ICAR post-harvest loss studies were not searched;
  shelf life and spoilage rates are unverified.
- Seasonal doses: the crop schema has one dose per crop. Paddy and maize need a rabi dose; the tool only says so.
- Durations, pH, water need, temperature and soil texture for most crops; all fields of turmeric and coconut.
- The gazetteer (`datasets/ap_locations.py`) was neither checked nor extended.
- The Kc "development" values, the `notes` text of each crop and the scheme `documents_required` lists.

## Records

### Crop field groups (V verified, P partly verified, - unverified)

| Crop | fertilizer dose | duration | ph | kc | yield | cost | reference price | shelf life | spoilage rate | climate water soil |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| paddy | P | P | - | V | P | - | V | - | - | - |
| mango | P | - | V | - | P | - | - | - | - | - |
| groundnut | V | V | - | V | - | - | V | - | - | - |
| chilli | V | - | - | P | - | - | - | - | - | - |
| cotton | P | - | - | V | - | - | V | - | - | - |
| tomato | V | - | - | V | - | - | - | - | - | - |
| maize | P | P | V | V | - | - | V | - | - | - |
| banana | - | P | - | V | - | - | - | - | - | - |
| red_gram | V | - | - | P | - | - | V | - | - | - |
| black_gram | V | - | - | P | - | - | V | - | - | - |
| green_gram | V | - | - | V | - | - | V | - | - | - |
| turmeric | - | - | - | - | - | - | - | - | - | - |
| onion | V | - | - | V | - | - | - | - | - | - |
| sugarcane | V | - | - | V | - | - | - | - | - | - |
| coconut | - | - | - | - | - | - | - | - | - | - |
| chickpea | P | - | - | V | - | - | V | - | - | - |
| wheat | - | - | - | P | - | - | V | - | - | - |
| soybean | V | - | - | V | - | - | V | - | - | - |
| potato | - | - | - | V | - | - | - | - | - | - |
| mustard | - | - | - | V | - | - | V | - | - | - |

### Crop fields that were checked

| Crop | Field group | Status | Current value | What the check found | Sources |
|---|---|---|---|---|---|
| paddy | fertilizer dose | partly verified | `{'N': 80.0, 'P2O5': 60.0, 'K2O': 40.0}` | 80-60-40 kg/ha is ANGRAU's KHARIF dose for the Southern zone; ANGRAU's rabi dose is 120-60-40 (corrected from 120-60-40, which is the rabi dose). ANGRAU kharif doses by zone, as quoted by CESS 2026: Godavari 90-60-60, Krishna 80 to 90-60-40 to 60. ICAR-IISS 2026 district recommendations for rice in AP range from 60 to 110 kg N/ha. The tool has one dose for all seasons and zones. | [angrau_rars_tirupati_2016], [cess_ap_fertiliser_2026], [icar_iiss_gfr_2026] |
| paddy | duration | partly verified | `115; 150` | 115-150 days lies inside the range of ANGRAU Southern-zone varieties (90-95 days for Varalu to 170 for Sri Ranga; MTU 1010 is 125). | [angrau_rars_tirupati_2016] |
| paddy | kc | verified | `{'initial': 1.05, 'development': 1.15, 'mid': 1.2, 'late': 0.9}` | FAO-56 Table 12, rice: Kc ini 1.05, mid 1.20, end 0.90-0.60. The 'development' value is RICE's own in-between figure; FAO-56 gives no development-stage Kc (it interpolates). | [fao56_table12] |
| paddy | yield | partly verified | `(22.0, 30.0)` | 22-30 qtl/acre lies inside the varietal yields ANGRAU lists (1.6-3.2 t/acre); these are variety potentials, not average farm yields. | [angrau_rars_tirupati_2016] |
| paddy | reference price | verified | `2441.0` | This is the minimum support price, paddy (common) Rs 2441/qtl for KMS 2026-27; Grade A is Rs 2461. It is not a market price: mandi prices can be lower or higher, and MSP procurement is not available for every crop in every district. | [pib_msp_kharif_2026_27] |
| mango | fertilizer dose | partly verified | `{'N': 100.0, 'P2O5': 100.0, 'K2O': 100.0}` | Mango is dosed PER TREE BY AGE, not per hectare. ANGRAU: 100 g each of N, P2O5 and K2O per tree per year of age, up to 1 kg each from the tenth year. TNAU: 1.0 kg N, 1.0 kg P2O5, 1.5 kg K2O per tree from the sixth year. The per-hectare figure 100-100-100 is DERIVED for trees ten years or older at 10 m x 10 m (100 trees/ha); ANGRAU spacing is 8-12 m (69-156 trees/ha). It is wrong for young or high-density orchards. Corrected from 100-50-100, which no source supported. | [angrau_rars_tirupati_2016], [tnau_mango] |
| mango | ph | verified | `(5.5, 7.5)` | ANGRAU: pH 5.5 to 7.5 for good growth and production of mango. | [angrau_rars_tirupati_2016] |
| mango | kc | unverified | `{'initial': 0.55, 'development': 0.75, 'mid': 0.9, 'late': 0.65}` | Mango is not listed in FAO-56 Table 12; these Kc values have no checked source. | [fao56_table12] |
| mango | yield | partly verified | `(35.0, 60.0)` | TNAU gives 8-10 t/ha up to 15 years and 15-20 t/ha from 15-20 years (32-81 qtl/acre); 35-60 qtl/acre lies inside that. Tamil Nadu figures, not AP. | [tnau_mango] |
| groundnut | fertilizer dose | verified | `{'N': 20.0, 'P2O5': 40.0, 'K2O': 50.0}` | ANGRAU: 20 N + 40 P2O5 + 50 K2O kg/ha as basal for kharif (rabi: the same plus 10 kg N/ha at flowering), phosphorus as single super phosphate; gypsum 500 kg/ha at flowering. | [angrau_rars_tirupati_2016] |
| groundnut | duration | verified | `105; 130` | Corrected from 100-120 to 105-130 days: ANGRAU kharif varieties take 105-110 days (bold types 125-130); rabi 110-140. | [angrau_rars_tirupati_2016] |
| groundnut | kc | verified | `{'initial': 0.4, 'development': 0.8, 'mid': 1.15, 'late': 0.6}` | FAO-56 Table 12, groundnut: Kc mid 1.15, end 0.60; legume-group Kc ini 0.40 (corrected from 0.45). The 'development' value is RICE's own in-between figure; FAO-56 gives no development-stage Kc (it interpolates). | [fao56_table12] |
| groundnut | reference price | verified | `7517.0` | This is the minimum support price, groundnut Rs 7517/qtl for KMS 2026-27. It is not a market price: mandi prices can be lower or higher, and MSP procurement is not available for every crop in every district. | [pib_msp_kharif_2026_27] |
| chilli | fertilizer dose | verified | `{'N': 300.0, 'P2O5': 60.0, 'K2O': 120.0}` | ANGRAU: 300 N + 60 P2O5 + 120 K2O kg/ha for IRRIGATED chilli, with 25 t FYM/ha (corrected from 150-60-80). The source gives no rainfed dose; a rainfed crop needs less. | [angrau_rars_tirupati_2016] |
| chilli | kc | partly verified | `{'initial': 0.6, 'development': 0.85, 'mid': 1.05, 'late': 0.9}` | Chilli is not listed separately in FAO-56 Table 12. Values equal the sweet pepper row (Kc ini 0.6 for the group, mid 1.05, end 0.90), used as a proxy. The 'development' value is RICE's own in-between figure; FAO-56 gives no development-stage Kc (it interpolates). | [fao56_table12] |
| cotton | fertilizer dose | partly verified | `{'N': 150.0, 'P2O5': 60.0, 'K2O': 60.0}` | DERIVED from ANGRAU: hybrids 48 N + 24 P2O5 + 24 K2O kg/acre (about 120-60-60 kg/ha) and, for Bt hybrids, 25% more N, giving about 150-60-60 (corrected from 120-60-60, the non-Bt hybrid dose). American varieties: 36-18-18 kg/acre. | [angrau_rars_tirupati_2016] |
| cotton | kc | verified | `{'initial': 0.35, 'development': 0.75, 'mid': 1.2, 'late': 0.65}` | FAO-56 Table 12, cotton: Kc ini 0.35, mid 1.15-1.20, end 0.70-0.50. The 'development' value is RICE's own in-between figure; FAO-56 gives no development-stage Kc (it interpolates). | [fao56_table12] |
| cotton | reference price | verified | `8267.0` | This is the minimum support price, cotton (medium staple) Rs 8267/qtl for 2026-27; long staple is Rs 8667. It is not a market price: mandi prices can be lower or higher, and MSP procurement is not available for every crop in every district. | [pib_msp_kharif_2026_27] |
| tomato | fertilizer dose | verified | `{'N': 100.0, 'P2O5': 50.0, 'K2O': 50.0}` | ANGRAU: 100 N, 50 P2O5, 50 K2O kg/ha for tomato, with 20-25 t FYM/ha (corrected from 120-60-60). | [angrau_rars_tirupati_2016] |
| tomato | kc | verified | `{'initial': 0.6, 'development': 0.85, 'mid': 1.15, 'late': 0.8}` | FAO-56 Table 12, tomato: Kc ini 0.6 (group), mid 1.15, end 0.70-0.90. The 'development' value is RICE's own in-between figure; FAO-56 gives no development-stage Kc (it interpolates). | [fao56_table12] |
| maize | fertilizer dose | partly verified | `{'N': 150.0, 'P2O5': 60.0, 'K2O': 50.0}` | Sources disagree, and the dose depends on season. ANGRAU RARS Tirupati: kharif 150-200 N, 60 P2O5, 60 K2O; rabi 200-250 N, 80, 80. ANGRAU Vyavasaya Panchangam as quoted by CESS 2026: 182-60-50. ICAR-IISS 2026 gives the earlier AP state dose as 120-50-40 (kharif) and district doses of 90-210 kg N. 150-60-50 sits at the low end of the ANGRAU kharif range. | [angrau_rars_tirupati_2016], [cess_ap_fertiliser_2026], [icar_iiss_gfr_2026] |
| maize | duration | partly verified | `95; 115` | ANGRAU hybrids: short under 90 days, medium 90-100, long 100-120. 95-115 covers the medium and long groups. | [angrau_rars_tirupati_2016] |
| maize | ph | verified | `(6.5, 7.5)` | ANGRAU: optimum pH 6.5 to 7.5 for maize (corrected from 5.8-7.5). | [angrau_rars_tirupati_2016] |
| maize | kc | verified | `{'initial': 0.3, 'development': 0.8, 'mid': 1.2, 'late': 0.6}` | FAO-56 Table 12, field maize: Kc mid 1.20, end 0.60-0.35; cereal-group Kc ini 0.30 (corrected from 0.35). The 'development' value is RICE's own in-between figure; FAO-56 gives no development-stage Kc (it interpolates). | [fao56_table12] |
| maize | reference price | verified | `2410.0` | This is the minimum support price, maize Rs 2410/qtl for KMS 2026-27. It is not a market price: mandi prices can be lower or higher, and MSP procurement is not available for every crop in every district. | [pib_msp_kharif_2026_27] |
| banana | fertilizer dose | unverified | `{'N': 200.0, 'P2O5': 60.0, 'K2O': 250.0}` | NOT SUPPORTED, and probably far too low. Banana is dosed PER PLANT: TNAU gives 110 g N, 35 g P2O5, 330 g K2O per plant (garden land, varieties other than Nendran) or 200:30:300 g per plant under fertigation, at about 3,080 plants/ha for Robusta spacing. That is several hundred kg N and K2O per hectare, against 200-60-250 here. No Andhra Pradesh recommendation was found, so the value was left unchanged. Do not dose banana from this tool. | [tnau_banana] |
| banana | duration | partly verified | `365; 455` | TNAU: bunches are ready 12 to 15 months after planting (corrected from 300-365 to 365-455 days). Tamil Nadu figure; tissue-culture Grand Naine in AP may be earlier (not checked). | [tnau_banana] |
| banana | kc | verified | `{'initial': 0.5, 'development': 0.85, 'mid': 1.1, 'late': 1.0}` | FAO-56 Table 12, banana first year: Kc ini 0.50, mid 1.10, end 1.00 (second year: 1.00, 1.20, 1.10). The 'development' value is RICE's own in-between figure; FAO-56 gives no development-stage Kc (it interpolates). | [fao56_table12] |
| red_gram | fertilizer dose | verified | `{'N': 20.0, 'P2O5': 50.0, 'K2O': 0.0}` | ANGRAU: kharif 20 N + 50 P2O5 kg/ha as basal, no potash (corrected from 20-50-20). CESS 2026 quotes the same 20-50-0 from Vyavasaya Panchangam. | [angrau_rars_tirupati_2016], [cess_ap_fertiliser_2026] |
| red_gram | kc | partly verified | `{'initial': 0.4, 'development': 0.75, 'mid': 1.15, 'late': 0.55}` | Pigeon pea is not listed separately in FAO-56 Table 12. Values now equal the legume group row (Kc ini 0.4, mid 1.15, end 0.55); mid corrected from 1.05. The 'development' value is RICE's own in-between figure; FAO-56 gives no development-stage Kc (it interpolates). | [fao56_table12] |
| red_gram | reference price | verified | `8450.0` | This is the minimum support price, tur/arhar Rs 8450/qtl for KMS 2026-27. It is not a market price: mandi prices can be lower or higher, and MSP procurement is not available for every crop in every district. | [pib_msp_kharif_2026_27] |
| black_gram | fertilizer dose | verified | `{'N': 20.0, 'P2O5': 50.0, 'K2O': 0.0}` | ANGRAU: 20:50:0 N:P:K kg/ha for black gram and green gram (corrected from 20-50-20). CESS 2026 quotes the same from Vyavasaya Panchangam. | [angrau_rars_tirupati_2016], [cess_ap_fertiliser_2026] |
| black_gram | kc | partly verified | `{'initial': 0.4, 'development': 0.75, 'mid': 1.05, 'late': 0.45}` | Black gram is not listed separately in FAO-56 Table 12. Values lie within the 'green gram and cowpeas' row (Kc ini 0.4 group, mid 1.05, end 0.60-0.35), used as a proxy. The 'development' value is RICE's own in-between figure; FAO-56 gives no development-stage Kc (it interpolates). | [fao56_table12] |
| black_gram | reference price | verified | `8200.0` | This is the minimum support price, urad Rs 8200/qtl for KMS 2026-27. It is not a market price: mandi prices can be lower or higher, and MSP procurement is not available for every crop in every district. | [pib_msp_kharif_2026_27] |
| green_gram | fertilizer dose | verified | `{'N': 20.0, 'P2O5': 50.0, 'K2O': 0.0}` | ANGRAU: 20:50:0 N:P:K kg/ha for black gram and green gram (corrected from 20-40-20). | [angrau_rars_tirupati_2016] |
| green_gram | kc | verified | `{'initial': 0.4, 'development': 0.75, 'mid': 1.05, 'late': 0.45}` | FAO-56 Table 12, green gram and cowpeas: Kc ini 0.4 (group), mid 1.05, end 0.60-0.35. The 'development' value is RICE's own in-between figure; FAO-56 gives no development-stage Kc (it interpolates). | [fao56_table12] |
| green_gram | reference price | verified | `8780.0` | This is the minimum support price, moong Rs 8780/qtl for KMS 2026-27. It is not a market price: mandi prices can be lower or higher, and MSP procurement is not available for every crop in every district. | [pib_msp_kharif_2026_27] |
| turmeric | kc | unverified | `{'initial': 0.5, 'development': 0.85, 'mid': 1.15, 'late': 0.75}` | Turmeric is not listed in FAO-56 Table 12; these Kc values have no checked source. | [fao56_table12] |
| onion | fertilizer dose | verified | `{'N': 100.0, 'P2O5': 50.0, 'K2O': 60.0}` | ANGRAU: 100:50:60 NPK kg/ha with 25 t FYM/ha (K2O corrected from 50 to 60). | [angrau_rars_tirupati_2016] |
| onion | kc | verified | `{'initial': 0.7, 'development': 0.9, 'mid': 1.05, 'late': 0.75}` | FAO-56 Table 12, dry onion: Kc ini 0.7 (group), mid 1.05, end 0.75. The 'development' value is RICE's own in-between figure; FAO-56 gives no development-stage Kc (it interpolates). | [fao56_table12] |
| sugarcane | fertilizer dose | verified | `{'N': 225.0, 'P2O5': 100.0, 'K2O': 120.0}` | ANGRAU: nitrogen 224 kg/ha in two splits, phosphorus 100 kg and potassium 120 kg/ha at planting (225-100-120 here). Early-planted crop: 168 kg N; ratoon: 336 kg N. | [angrau_rars_tirupati_2016] |
| sugarcane | kc | verified | `{'initial': 0.4, 'development': 0.9, 'mid': 1.25, 'late': 0.75}` | FAO-56 Table 12, sugar cane: Kc ini 0.40, mid 1.25, end 0.75. The 'development' value is RICE's own in-between figure; FAO-56 gives no development-stage Kc (it interpolates). | [fao56_table12] |
| coconut | kc | unverified | `{'initial': 0.8, 'development': 0.9, 'mid': 0.95, 'late': 0.85}` | Coconut is not listed in FAO-56 Table 12. The nearest row, 'palm trees', is 0.95 / 1.00 / 1.00, which differs from 0.80 / 0.95 / 0.85 here; left unchanged. | [fao56_table12] |
| chickpea | fertilizer dose | partly verified | `{'N': 20.0, 'P2O5': 50.0, 'K2O': 0.0}` | ANGRAU RARS Tirupati: 20 kg N, 50 kg P2O5 and 40 kg S per ha as basal, no potash (corrected from 20-50-20). CESS 2026 quotes a different figure (50-125-0) for Bengal gram from Vyavasaya Panchangam; the two were not reconciled. | [angrau_rars_tirupati_2016], [cess_ap_fertiliser_2026] |
| chickpea | kc | verified | `{'initial': 0.4, 'development': 0.75, 'mid': 1.0, 'late': 0.35}` | FAO-56 Table 12, chick pea: Kc ini 0.4 (group), mid 1.00, end 0.35. The 'development' value is RICE's own in-between figure; FAO-56 gives no development-stage Kc (it interpolates). | [fao56_table12] |
| chickpea | reference price | verified | `5958.0` | This is the minimum support price, gram Rs 5958/qtl for RMS 2027-28. It is not a market price: mandi prices can be lower or higher, and MSP procurement is not available for every crop in every district. | [pib_msp_rabi_2027_28] |
| wheat | kc | partly verified | `{'initial': 0.3, 'development': 0.75, 'mid': 1.15, 'late': 0.4}` | FAO-56 Table 12: spring wheat Kc mid 1.15, end 0.25-0.4, cereal-group Kc ini 0.3 (ini corrected from 0.35). FAO's winter-wheat row has Kc ini 0.7 on non-frozen soil; which row suits Indian rabi wheat was not checked. | [fao56_table12] |
| wheat | reference price | verified | `2610.0` | This is the minimum support price, wheat Rs 2610/qtl for RMS 2027-28. It is not a market price: mandi prices can be lower or higher, and MSP procurement is not available for every crop in every district. | [pib_msp_rabi_2027_28] |
| soybean | fertilizer dose | verified | `{'N': 30.0, 'P2O5': 60.0, 'K2O': 40.0}` | ANGRAU: 30 N + 60 P2O5 + 40 K2O kg/ha when the seed is inoculated with Rhizobium (N corrected from 25); 60-90 kg N if not inoculated. | [angrau_rars_tirupati_2016] |
| soybean | kc | verified | `{'initial': 0.4, 'development': 0.8, 'mid': 1.15, 'late': 0.5}` | FAO-56 Table 12, soybeans: Kc ini 0.4 (group), mid 1.15, end 0.50. The 'development' value is RICE's own in-between figure; FAO-56 gives no development-stage Kc (it interpolates). | [fao56_table12] |
| soybean | reference price | verified | `5708.0` | This is the minimum support price, soybean (yellow) Rs 5708/qtl for KMS 2026-27. It is not a market price: mandi prices can be lower or higher, and MSP procurement is not available for every crop in every district. | [pib_msp_kharif_2026_27] |
| potato | kc | verified | `{'initial': 0.5, 'development': 0.85, 'mid': 1.15, 'late': 0.75}` | FAO-56 Table 12, potato: Kc ini 0.5 (group), mid 1.15, end 0.75. The 'development' value is RICE's own in-between figure; FAO-56 gives no development-stage Kc (it interpolates). | [fao56_table12] |
| mustard | kc | verified | `{'initial': 0.35, 'development': 0.75, 'mid': 1.1, 'late': 0.35}` | FAO-56 Table 12, rapeseed/canola: Kc ini 0.35, mid 1.0-1.15, end 0.35. The 'development' value is RICE's own in-between figure; FAO-56 gives no development-stage Kc (it interpolates). | [fao56_table12] |
| mustard | reference price | verified | `6613.0` | This is the minimum support price, rapeseed & mustard Rs 6613/qtl for RMS 2027-28. It is not a market price: mandi prices can be lower or higher, and MSP procurement is not available for every crop in every district. | [pib_msp_rabi_2027_28] |

### Schemes

| Scheme | Status | Official URL in dataset | What the check found | Sources |
|---|---|---|---|---|
| pm-kisan | verified | https://pmkisan.gov.in/ | Rs 6000 a year in three instalments of Rs 2000 to landholding farmer families, subject to exclusion criteria (PIB). URL check: https://pmkisan.gov.in/ answered HTTP 200. The documents_required list was not checked. | [pib_pmkisan] |
| annadata-sukhibhava-ap | partly verified | https://annadathasukhibhava.ap.gov.in/ | Benefit rewritten from the Government Order G.O.Ms.No.33 of 01.08.2025 (Rs 20,000 per family per year including Rs 6,000 PM-KISAN), read from a copy on a non-government host, and a press report of the June 2026 instalment (Rs 5,000 State + Rs 2,000 PM-KISAN). The earlier text gave no amount. URL corrected from apagrisnet.gov.in to the scheme portal annadathasukhibhava.ap.gov.in; URL check: the host has a DNS record but refused the check machine (outside India), so the page itself was not seen. The documents_required list was not checked. | [ap_go_ms_33_annadata], [hindu_annadata_2026] |
| pmfby | verified | https://pmfby.gov.in/ | Farmer premium caps of 2% (kharif), 1.5% (rabi) and 5% (commercial / horticultural) confirmed in PIB releases of March and August 2026. URL check: https://pmfby.gov.in/ answered HTTP 200. Tenant-farmer eligibility and cut-off rules were not checked. The documents_required list was not checked. | [pib_pmfby_2026] |
| kcc | partly verified | https://fasalrin.gov.in/ | PIB (11 March 2026) states 7% interest with 3% prompt-repayment subvention (4% effective) on short-term loans up to Rs 3 lakh, and also that the MISS loan limit is enhanced to Rs 5 lakh; which limit is in force could not be settled (the RBI circular could not be fetched). URL corrected from nabard.org (not the scheme page) to the Kisan Rin portal; URL check: https://fasalrin.gov.in/ answered HTTP 200. The documents_required list was not checked. | [pib_kcc_miss_2026] |
| soil-health-card | partly verified | https://soilhealth.dac.gov.in/ | The 12 parameters are confirmed by the Soil Health Card portal. The earlier claim that testing is 'free/subsidized' was removed because no source was checked for the fee. URL check: the host has a DNS record but refused the check machine (outside India) (HTTP 403). The documents_required list was not checked. | [shc_support_page] |
| pmksy-pdmc | verified | https://pmksy.gov.in/ | 55% for small and marginal farmers, 45% for other farmers, up to five hectares per beneficiary (PIB, 29 August 2026). URL check: https://pmksy.gov.in/ - the host has a DNS record but refused the check machine (outside India) (HTTP 403). The water-source requirement was not checked. The documents_required list was not checked. | [pib_pdmc_2026] |
| apmip | partly verified | https://horticulturedept.ap.gov.in/ | Subsidy slabs taken from the Krishna and Tirupati district pages of the Government of Andhra Pradesh; the two pages do not list identical slabs and carry no date, so the current-year pattern is not confirmed. URL corrected: apmip.ap.gov.in has NO DNS record; the Krishna district page gives https://horticulturedept.ap.gov.in as the APMIP website (the host has a DNS record but refused the check machine (outside India)). The documents_required list was not checked. | [apmip_krishna_district], [apmip_tirupati_district] |
| enam | partly verified | https://enam.gov.in/web/ | Guntur, Kurnool, Adoni, Madanapalle and Duggirala are all in the list of 33 e-NAM mandis of Andhra Pradesh annexed to Lok Sabha question 1554 (9 December 2025). The description of platform features was not checked against a source. URL corrected to https://enam.gov.in/web/ (HTTP 200); https://www.enam.gov.in/ timed out. The documents_required list was not checked. | [ls_usq_1554_enam_ap] |
| midh-postharvest | partly verified | https://midh.gov.in/ | 35% (general areas) and 50% (NE, Himalayan, scheduled areas) credit-linked back-ended assistance is confirmed for pack-house and cold-chain components in the MIDH Operational Guidelines 2025; which components and cost ceilings apply was not checked item by item. URL check: https://midh.gov.in/ - the host has a DNS record but refused the check machine (outside India) (HTTP 403). The documents_required list was not checked. | [midh_guidelines_2025] |
| aif | verified | https://agriinfra.dac.gov.in/ | 3% interest subvention up to Rs 2 crore and CGTMSE credit-guarantee cover for loans up to Rs 2 crore, no capital subsidy (AIF portal main features and FAQs). URL check: https://agriinfra.dac.gov.in/ - the host has a DNS record but refused the check machine (outside India) (HTTP 403). The documents_required list was not checked. | [aif_main_features] |
| smam | verified | https://agrimachinery.nic.in/ | Rates rewritten from the Revised SMAM Guidelines of August 2026, fetched directly. The earlier '40%-75% for Kisan Drones' was not found there and was removed. URL check: https://agrimachinery.nic.in/ answered HTTP 200. The documents_required list was not checked. | [smam_guidelines_2026] |

### Pesticide rules

| Pesticide | Legal status | Rule | Check |
|---|---|---|---|
| Alachlor | banned | Banned in India for manufacture, import and use (S.O. 3951(E) dated 08.08.2018). | verified |
| Aldicarb | banned | Banned in India for manufacture, import and use (S.O. 682(E) dated 17.07.2001). | verified |
| Aldrin | banned | Banned in India for manufacture, import and use. | verified |
| Benzene Hexachloride | banned | Banned in India for manufacture, import and use. | verified |
| Benomyl | banned | Banned in India for manufacture, import and use (S.O. 3951(E) dated 08.08.2018). | verified |
| Calcium Cyanide | banned | Banned in India for manufacture, import and use. | verified |
| Carbaryl | banned | Banned in India for manufacture, import and use (S.O. 3951(E) dated 08.08.2018). | verified |
| Chlorbenzilate | banned | Banned in India for manufacture, import and use (S.O. 682(E) dated 17.07.2001). | verified |
| Chlordane | banned | Banned in India for manufacture, import and use. | verified |
| Chlorofenvinphos | banned | Banned in India for manufacture, import and use. | verified |
| Copper Acetoarsenite | banned | Banned in India for manufacture, import and use. | verified |
| Diazinon | banned | Banned in India for manufacture, import and use (S.O. 3951(E) dated 08.08.2018). | verified |
| Dibromochloropropane (DBCP) | banned | Banned in India for manufacture, import and use (S.O. 569(E) dated 25.07.1989). | verified |
| Dichlorvos | banned | Banned in India for manufacture, import and use (S.O. 3951(E) dated 08.08.2018). | verified |
| Dicofol | banned | Banned in India for manufacture, import and use (S.O. 4294(E) dated 03.10.2023). | verified |
| Dieldrin | banned | Banned in India for manufacture, import and use (S.O. 682(E) dated 17.07.2001). | verified |
| Dinocap | banned | Banned in India for manufacture, import and use (S.O. 4294(E) dated 03.10.2023). | verified |
| Endosulfan | banned | Banned in India for manufacture, import and use (Supreme Court order in Writ Petition (Civil) 213 of 2011, 13.05.2011, disposed 10.01.2017). | verified |
| Endrin | banned | Banned in India for manufacture, import and use. | verified |
| Ethyl Mercury Chloride / Methoxy Ethyl Mercury Chloride | banned | Banned in India for manufacture, import and use (methoxy ethyl mercury chloride: S.O. 3951(E) dated 08.08.2018). | verified |
| Ethylene Dibromide (EDB) | banned | Banned in India for manufacture, import and use (S.O. 682(E) dated 17.07.2001). | verified |
| Fenarimol | banned | Banned in India for manufacture, import and use (S.O. 3951(E) dated 08.08.2018). | verified |
| Fenthion | banned | Banned in India for manufacture, import and use (S.O. 3951(E) dated 08.08.2018). | verified |
| Heptachlor | banned | Banned in India for manufacture, import and use. | verified |
| Lindane (Gamma-HCH) | banned | Banned in India for manufacture, import and use. | verified |
| Linuron | banned | Banned in India for manufacture, import and use (S.O. 3951(E) dated 08.08.2018). | verified |
| Maleic Hydrazide | banned | Banned in India for manufacture, import and use (S.O. 682(E) dated 17.07.2001). | verified |
| Menazon | banned | Banned in India for manufacture, import and use. | verified |
| Methomyl | banned | Banned in India for manufacture, import and use (S.O. 4294(E) dated 03.10.2023). | verified |
| Parathion (Methyl Parathion and Ethyl Parathion) | banned | Banned in India for manufacture, import and use (methyl parathion: S.O. 3951(E) dated 08.08.2018). | verified |
| Metoxuron | banned | Banned in India for manufacture, import and use. | verified |
| Nitrofen | banned | Banned in India for manufacture, import and use. | verified |
| Pentachloro Nitrobenzene (PCNB) | banned | Banned in India for manufacture, import and use (S.O. 569(E) dated 25.07.1989). | verified |
| Pentachlorophenol | banned | Banned in India for manufacture, import and use. | partly verified |
| Phenyl Mercury Acetate | banned | Banned in India for manufacture, import and use. | partly verified |
| Phorate | banned | Banned in India for manufacture, import and use (S.O. 3951(E) dated 08.08.2018). | partly verified |
| Phosphamidon | banned | Banned in India for manufacture, import and use (S.O. 3951(E) dated 08.08.2018). | partly verified |
| Sodium Cyanide | banned | Banned in India for manufacture, import and use (S.O. 3951(E) dated 08.08.2018; banned for insecticidal purpose only). | partly verified |
| Sodium Methane Arsonate | banned | Banned in India for manufacture, import and use. | partly verified |
| Tetradifon | banned | Banned in India for manufacture, import and use. | partly verified |
| Thiometon | banned | Banned in India for manufacture, import and use (S.O. 3951(E) dated 08.08.2018). | partly verified |
| Toxaphene (Camphechlor) | banned | Banned in India for manufacture, import and use (S.O. 569(E) dated 25.07.1989). | partly verified |
| Triazophos | banned | Banned in India for manufacture, import and use (S.O. 3951(E) dated 08.08.2018). | partly verified |
| Tridemorph | banned | Banned in India for manufacture, import and use (S.O. 3951(E) dated 08.08.2018). | partly verified |
| Trichloro Acetic Acid (TCA) | banned | Banned in India for manufacture, import and use (S.O. 682(E) dated 17.07.2001). | partly verified |
| Trichlorfon | banned | Banned in India for manufacture, import and use (S.O. 3951(E) dated 08.08.2018). | partly verified |
| Aluminium Phosphide | restricted | Restricted in India: may be used only by government bodies or pest control operators under expert supervision (15% 12 g and 6% tablets excepted); tube packs of 10 and 20 tablets of 3 g are banned. | verified |
| Captafol | restricted | Restricted in India: foliar spray is banned; allowed only as a seed dresser. Captafol 80% powder is banned for use in the country. | verified |
| Carbofuran | restricted | Restricted in India: every formulation except carbofuran 3% encapsulated granule (CG), with its label crops, is to be stopped from use; carbofuran 50% SP is banned. | verified |
| Chlorpyriphos | restricted | Restricted in India (not a general ban): banned for use on ber, citrus and tobacco. | verified |
| DDT | restricted | Restricted in India: use in agriculture is withdrawn; allowed only for the public health programme. | verified |
| Dimethoate | restricted | Restricted in India (not a general ban): banned for use on fruits and vegetables that are eaten raw. | verified |
| Fenitrothion | restricted | Restricted in India: banned in agriculture except locust control in scheduled desert areas and public health. | verified |
| Malathion | restricted | Restricted in India (not a general ban): banned for use on sorghum, pea, soybean, castor, sunflower, bhindi, brinjal, cauliflower, radish, turnip, tomato, apple, mango and grape. | verified |
| Mancozeb | restricted | Restricted in India (not a general ban): banned for use on guava, jowar and tapioca. | verified |
| Methyl Bromide | restricted | Restricted in India: may be used only by government bodies or pest control operators under expert supervision. | verified |
| Monocrotophos | restricted | Restricted in India: banned for use on vegetables. | verified |
| Oxyfluorfen | restricted | Restricted in India (not a general ban): banned for use on potato and groundnut. | verified |
| Quinalphos | restricted | Restricted in India (not a general ban): banned for use on jute, cardamom and sorghum. | verified |
| Trifluralin | restricted | Restricted in India: every use except on wheat is banned; toxic to aquatic organisms, not to be used near water bodies. | verified |
| Paraquat | registered high hazard | Paraquat dimethyl sulphate is banned in India. Paraquat dichloride 24% SL is NOT banned: it is a registered herbicide for the crops on its label. Use it only as the label says, with protective equipment. | partly verified |

### Minimum support prices

| Commodity | Variety | Season | MSP (Rs/qtl) | Previous | RICE crop_id |
|---|---|---|---:|---:|---|
| Paddy | Common | KMS 2026-27 | 2441 | 2369 | paddy |
| Paddy | Grade A | KMS 2026-27 | 2461 | 2389 | paddy |
| Jowar | Hybrid | KMS 2026-27 | 4023 | 3699 | - |
| Jowar | Maldandi | KMS 2026-27 | 4073 | 3749 | - |
| Bajra | - | KMS 2026-27 | 2900 | 2775 | - |
| Ragi | - | KMS 2026-27 | 5205 | 4886 | - |
| Maize | - | KMS 2026-27 | 2410 | 2400 | maize |
| Tur / Arhar (Red Gram) | - | KMS 2026-27 | 8450 | 8000 | red_gram |
| Moong (Green Gram) | - | KMS 2026-27 | 8780 | 8768 | green_gram |
| Urad (Black Gram) | - | KMS 2026-27 | 8200 | 7800 | black_gram |
| Groundnut | - | KMS 2026-27 | 7517 | 7263 | groundnut |
| Sunflower Seed | - | KMS 2026-27 | 8343 | 7721 | - |
| Soybean | Yellow | KMS 2026-27 | 5708 | 5328 | soybean |
| Sesamum | - | KMS 2026-27 | 10346 | 9846 | - |
| Nigerseed | - | KMS 2026-27 | 10052 | 9537 | - |
| Cotton | Medium Staple | KMS 2026-27 | 8267 | 7710 | cotton |
| Cotton | Long Staple | KMS 2026-27 | 8667 | 8110 | cotton |
| Wheat | - | RMS 2027-28 | 2610 | 2585 | wheat |
| Barley | - | RMS 2027-28 | 2286 | 2150 | - |
| Gram (Chickpea) | - | RMS 2027-28 | 5958 | 5875 | chickpea |
| Lentil (Masur) | - | RMS 2027-28 | 7390 | 7000 | - |
| Rapeseed & Mustard | - | RMS 2027-28 | 6613 | 6200 | mustard |
| Safflower | - | RMS 2027-28 | 7215 | 6540 | - |

### Fertilizer prices

| Product | Rs per 50 kg | Status | Note |
|---|---:|---|---|
| Urea (46% N) | 269 | verified | Statutory MRP Rs 242 per 45 kg bag (Rs 5.37-5.38 per kg), excluding neem-coating charge and taxes, unchanged since 01.03.2018 (Lok Sabha replies of 28.03.2025 and 13.02.2026). Rs 269 is that price for 50 kg; a farmer pays slightly more with coating charge and GST. |
| DAP (18% N, 46% P2O5) | 1350 | verified | Average MRP Rs 1350 per 50 kg bag in 2025-26 as on January 2026 (Lok Sabha reply of 13.02.2026). |
| SSP (16% P2O5, 11% S) | 507 | partly verified | Average MRP of powdered SSP Rs 1013.90 per quintal (Rs 507 per 50 kg) in 2024-25 as on March 2025; granular SSP Rs 1082.49 per quintal (Lok Sabha reply of 28.03.2025). No 2025-26 or 2026-27 figure was found. SSP is decontrolled and prices vary by company. |
| MOP (60% K2O) | 1700 | verified | Average MRP Rs 1700.23 per 50 kg bag in 2025-26 as on January 2026 (Lok Sabha reply of 13.02.2026). MOP is decontrolled: companies set the MRP and it varies. |
