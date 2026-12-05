"""Curated crop agronomy & post-harvest profiles (20 India & AP crops).

These profiles were first written from model memory. On 2026-12-05 the fertilizer doses, crop
coefficients, MSP-backed prices and a few durations / pH ranges were checked against official
sources and corrected; everything else (costs, most yields, shelf life, spoilage rates, water need,
temperature ranges, soil textures) is still UNVERIFIED. `CROP_FIELD_VERIFICATION` at the bottom of
this module records, per crop and per field group, what was checked and what was found. Ask
`agridatakit.datasets.verification.verification_for("crops", crop_id, field)` before trusting a value.
"""

from __future__ import annotations

import re

from agridatakit.datasets.verification import CHECKED_ON, NOT_CHECKED, VerificationRecord, record
from agridatakit.schemas import CropProfile

#: Date of the last verification pass. Kept under its old name because other modules import it;
#: it does NOT mean every value was verified on this date (see CROP_FIELD_VERIFICATION).
CROPS_DATASET_VERIFIED = CHECKED_ON
CROPS_DATASET_CHECKED_ON = CHECKED_ON

CROP_PROFILES: list[CropProfile] = [
    CropProfile(
        crop_id="paddy",
        name="Paddy (Rice)",
        local_names={"te": "వరి (Vari)", "hi": "धान (Dhan)"},
        category="Cereal",
        seasons=["kharif", "rabi"],
        duration_days_min=115,
        duration_days_max=150,
        optimal_temp_c=(22.0, 35.0),
        optimal_ph=(5.5, 7.2),
        water_requirement_mm=(1100.0, 1400.0),
        preferred_textures=["clay", "clay loam", "silty clay", "silty clay loam", "loam"],
        recommended_npk_kg_per_ha={"N": 80.0, "P2O5": 60.0, "K2O": 40.0},
        kc_stages={"initial": 1.05, "development": 1.15, "mid": 1.20, "late": 0.90},
        typical_yield_qtl_per_acre=(22.0, 30.0),
        typical_cost_inr_per_acre=26500.0,
        reference_price_inr_per_qtl=2441.0,
        shelf_life_days_ambient=180.0,
        spoilage_rate_pct_per_day_30c=0.08,
        major_states=["Andhra Pradesh", "Telangana", "Punjab", "West Bengal", "Tamil Nadu", "Uttar Pradesh"],
        notes="Flagship Krishna-Godavari delta crop (BPT-5204 Samba Masuri, MTU-1010, MTU-7029). Alternate wetting & drying (AWD) saves 20-25% water.",
    ),
    CropProfile(
        crop_id="mango",
        name="Mango (Banganapalli / Totapuri)",
        local_names={"te": "మామిడి (Mamidi)", "hi": "आम (Aam)"},
        category="Fruit Orchard",
        seasons=["perennial", "zaid"],
        duration_days_min=120,
        duration_days_max=160,
        optimal_temp_c=(24.0, 38.0),
        optimal_ph=(5.5, 7.5),
        water_requirement_mm=(700.0, 1100.0),
        preferred_textures=["sandy loam", "loam", "red loam", "clay loam", "sandy clay loam"],
        recommended_npk_kg_per_ha={"N": 100.0, "P2O5": 100.0, "K2O": 100.0},
        kc_stages={"initial": 0.55, "development": 0.75, "mid": 0.90, "late": 0.65},
        typical_yield_qtl_per_acre=(35.0, 60.0),
        typical_cost_inr_per_acre=42000.0,
        reference_price_inr_per_qtl=4800.0,
        shelf_life_days_ambient=5.5,
        spoilage_rate_pct_per_day_30c=8.5,
        major_states=["Andhra Pradesh", "Telangana", "Uttar Pradesh", "Karnataka", "Maharashtra", "Tamil Nadu"],
        notes="Nuzvid/Eluru GI-tagged Banganapalli & Chittoor Totapuri pulp belt. High ambient perishability above 32°C makes harvest timing, pre-cooling, and market choice critical.",
    ),
    CropProfile(
        crop_id="groundnut",
        name="Groundnut (Peanut)",
        local_names={"te": "వేరుశనగ (Verushanaga)", "hi": "मूंगफली (Moongfali)"},
        category="Oilseed / Legume",
        seasons=["kharif", "rabi"],
        duration_days_min=105,
        duration_days_max=130,
        optimal_temp_c=(22.0, 34.0),
        optimal_ph=(6.0, 7.2),
        water_requirement_mm=(450.0, 650.0),
        preferred_textures=["sandy loam", "loamy sand", "red loam", "loam", "sandy clay loam"],
        recommended_npk_kg_per_ha={"N": 20.0, "P2O5": 40.0, "K2O": 50.0},
        kc_stages={"initial": 0.40, "development": 0.80, "mid": 1.15, "late": 0.60},
        typical_yield_qtl_per_acre=(7.0, 12.0),
        typical_cost_inr_per_acre=22000.0,
        reference_price_inr_per_qtl=7517.0,
        shelf_life_days_ambient=120.0,
        spoilage_rate_pct_per_day_30c=0.15,
        major_states=["Andhra Pradesh", "Gujarat", "Rajasthan", "Tamil Nadu", "Karnataka"],
        notes="Major Rayalaseema (Anantapur, Kurnool, Chittoor) dryland & rabi crop (K-6, Dharani). Gypsum 200 kg/acre at pegging improves pod filling.",
    ),
    CropProfile(
        crop_id="chilli",
        name="Chilli (Dry Red / Green)",
        local_names={"te": "మిరప (Mirapa)", "hi": "मिर्च (Mirch)"},
        category="Spice / Commercial",
        seasons=["kharif", "rabi"],
        duration_days_min=150,
        duration_days_max=180,
        optimal_temp_c=(20.0, 34.0),
        optimal_ph=(6.0, 7.5),
        water_requirement_mm=(600.0, 850.0),
        preferred_textures=["clay loam", "loam", "black cotton clay", "sandy loam", "silty clay loam"],
        recommended_npk_kg_per_ha={"N": 300.0, "P2O5": 60.0, "K2O": 120.0},
        kc_stages={"initial": 0.60, "development": 0.85, "mid": 1.05, "late": 0.90},
        typical_yield_qtl_per_acre=(16.0, 24.0),
        typical_cost_inr_per_acre=78000.0,
        reference_price_inr_per_qtl=15500.0,
        shelf_life_days_ambient=150.0,
        spoilage_rate_pct_per_day_30c=0.12,
        major_states=["Andhra Pradesh", "Telangana", "Karnataka", "Madhya Pradesh"],
        notes="Guntur is Asia's largest chilli yard (Teja S17, Byadgi, 334). Sensitive to waterlogging and thrips/mites during dry hot spells.",
    ),
    CropProfile(
        crop_id="cotton",
        name="Cotton",
        local_names={"te": "పత్తి (Patti)", "hi": "कपास (Kapas)"},
        category="Fiber",
        seasons=["kharif"],
        duration_days_min=150,
        duration_days_max=180,
        optimal_temp_c=(21.0, 36.0),
        optimal_ph=(6.0, 8.0),
        water_requirement_mm=(650.0, 900.0),
        preferred_textures=["clay", "clay loam", "black cotton clay", "silty clay", "loam"],
        recommended_npk_kg_per_ha={"N": 150.0, "P2O5": 60.0, "K2O": 60.0},
        kc_stages={"initial": 0.35, "development": 0.75, "mid": 1.20, "late": 0.65},
        typical_yield_qtl_per_acre=(8.0, 13.0),
        typical_cost_inr_per_acre=32000.0,
        reference_price_inr_per_qtl=8267.0,
        shelf_life_days_ambient=240.0,
        spoilage_rate_pct_per_day_30c=0.05,
        major_states=["Andhra Pradesh", "Telangana", "Maharashtra", "Gujarat", "Punjab"],
        notes="Thrives in black cotton soils (Guntur, Prakasam, Kurnool, Adilabad). Monitor pink bollworm and avoid boll-opening rain damage.",
    ),
    CropProfile(
        crop_id="tomato",
        name="Tomato",
        local_names={"te": "టమాటా (Tamata)", "hi": "टमाटर (Tamatar)"},
        category="Vegetable",
        seasons=["kharif", "rabi", "zaid"],
        duration_days_min=95,
        duration_days_max=120,
        optimal_temp_c=(18.0, 30.0),
        optimal_ph=(6.0, 7.0),
        water_requirement_mm=(450.0, 650.0),
        preferred_textures=["loam", "sandy loam", "clay loam", "red loam"],
        recommended_npk_kg_per_ha={"N": 100.0, "P2O5": 50.0, "K2O": 50.0},
        kc_stages={"initial": 0.60, "development": 0.85, "mid": 1.15, "late": 0.80},
        typical_yield_qtl_per_acre=(120.0, 200.0),
        typical_cost_inr_per_acre=55000.0,
        reference_price_inr_per_qtl=1800.0,
        shelf_life_days_ambient=4.0,
        spoilage_rate_pct_per_day_30c=11.0,
        major_states=["Andhra Pradesh", "Karnataka", "Maharashtra", "Madhya Pradesh", "Telangana"],
        notes="Madanapalle (Annamayya) & Kolar belt are major South Indian tomato hubs. Extreme price volatility and high post-harvest spoilage require fast mandi routing.",
    ),
    CropProfile(
        crop_id="maize",
        name="Maize (Corn)",
        local_names={"te": "మొక్కజొన్న (Mokkajonna)", "hi": "मक्का (Makka)"},
        category="Cereal",
        seasons=["kharif", "rabi"],
        duration_days_min=95,
        duration_days_max=115,
        optimal_temp_c=(20.0, 33.0),
        optimal_ph=(6.5, 7.5),
        water_requirement_mm=(500.0, 700.0),
        preferred_textures=["loam", "sandy loam", "clay loam", "silt loam"],
        recommended_npk_kg_per_ha={"N": 150.0, "P2O5": 60.0, "K2O": 50.0},
        kc_stages={"initial": 0.30, "development": 0.80, "mid": 1.20, "late": 0.60},
        typical_yield_qtl_per_acre=(22.0, 32.0),
        typical_cost_inr_per_acre=21000.0,
        reference_price_inr_per_qtl=2410.0,
        shelf_life_days_ambient=180.0,
        spoilage_rate_pct_per_day_30c=0.10,
        major_states=["Andhra Pradesh", "Karnataka", "Madhya Pradesh", "Bihar", "Telangana"],
        notes="High-yielding rabi rice-fallow crop in Guntur, Krishna, and West Godavari. Critical irrigation stages: knee-high, tasseling, and silking.",
    ),
    CropProfile(
        crop_id="banana",
        name="Banana",
        local_names={"te": "అరటి (Arati)", "hi": "केला (Kela)"},
        category="Fruit",
        seasons=["perennial", "kharif", "rabi"],
        duration_days_min=365,
        duration_days_max=455,
        optimal_temp_c=(22.0, 35.0),
        optimal_ph=(6.0, 7.5),
        water_requirement_mm=(1200.0, 1800.0),
        preferred_textures=["loam", "clay loam", "silt loam", "alluvial loam"],
        recommended_npk_kg_per_ha={"N": 200.0, "P2O5": 60.0, "K2O": 250.0},
        kc_stages={"initial": 0.50, "development": 0.85, "mid": 1.10, "late": 1.00},
        typical_yield_qtl_per_acre=(180.0, 260.0),
        typical_cost_inr_per_acre=95000.0,
        reference_price_inr_per_qtl=1650.0,
        shelf_life_days_ambient=5.0,
        spoilage_rate_pct_per_day_30c=9.5,
        major_states=["Andhra Pradesh", "Tamil Nadu", "Maharashtra", "Gujarat", "Karnataka"],
        notes="Major Anantapur (Tadipatri) & Kadapa (Pulivendula) Grand Naine export belt. Drip fertigation boosts yield and grade-A bunch weight.",
    ),
    CropProfile(
        crop_id="red_gram",
        name="Red Gram (Pigeon Pea / Tur)",
        local_names={"te": "కంది (Kandi)", "hi": "अरहर / तूर (Arhar)"},
        category="Pulse",
        seasons=["kharif"],
        duration_days_min=150,
        duration_days_max=180,
        optimal_temp_c=(22.0, 35.0),
        optimal_ph=(6.0, 7.8),
        water_requirement_mm=(450.0, 650.0),
        preferred_textures=["sandy loam", "loam", "clay loam", "red loam"],
        recommended_npk_kg_per_ha={"N": 20.0, "P2O5": 50.0, "K2O": 0.0},
        kc_stages={"initial": 0.40, "development": 0.75, "mid": 1.15, "late": 0.55},
        typical_yield_qtl_per_acre=(5.0, 8.0),
        typical_cost_inr_per_acre=15500.0,
        reference_price_inr_per_qtl=8450.0,
        shelf_life_days_ambient=240.0,
        spoilage_rate_pct_per_day_30c=0.05,
        major_states=["Andhra Pradesh", "Karnataka", "Maharashtra", "Telangana", "Madhya Pradesh"],
        notes="Drought-tolerant nitrogen-fixing pulse (LRG-52, PRG-176); excellent intercrop with groundnut or cotton in Rayalaseema & Prakasam.",
    ),
    CropProfile(
        crop_id="black_gram",
        name="Black Gram (Urad)",
        local_names={"te": "మినుము (Minumu)", "hi": "उड़द (Urad)"},
        category="Pulse",
        seasons=["kharif", "rabi"],
        duration_days_min=70,
        duration_days_max=85,
        optimal_temp_c=(22.0, 34.0),
        optimal_ph=(6.0, 7.5),
        water_requirement_mm=(300.0, 450.0),
        preferred_textures=["clay loam", "loam", "silty clay", "black cotton clay"],
        recommended_npk_kg_per_ha={"N": 20.0, "P2O5": 50.0, "K2O": 0.0},
        kc_stages={"initial": 0.40, "development": 0.75, "mid": 1.05, "late": 0.45},
        typical_yield_qtl_per_acre=(4.5, 7.0),
        typical_cost_inr_per_acre=12500.0,
        reference_price_inr_per_qtl=8200.0,
        shelf_life_days_ambient=240.0,
        spoilage_rate_pct_per_day_30c=0.05,
        major_states=["Andhra Pradesh", "Madhya Pradesh", "Uttar Pradesh", "Tamil Nadu"],
        notes="Popular zero-tillage rice-fallow rabi pulse across Krishna, Guntur, and Godavari deltas (LBG-752, PU-31).",
    ),
    CropProfile(
        crop_id="green_gram",
        name="Green Gram (Moong)",
        local_names={"te": "పెసర (Pesara)", "hi": "मूंग (Moong)"},
        category="Pulse",
        seasons=["kharif", "rabi", "zaid"],
        duration_days_min=60,
        duration_days_max=75,
        optimal_temp_c=(24.0, 36.0),
        optimal_ph=(6.2, 7.5),
        water_requirement_mm=(280.0, 420.0),
        preferred_textures=["loam", "sandy loam", "clay loam"],
        recommended_npk_kg_per_ha={"N": 20.0, "P2O5": 50.0, "K2O": 0.0},
        kc_stages={"initial": 0.40, "development": 0.75, "mid": 1.05, "late": 0.45},
        typical_yield_qtl_per_acre=(3.5, 6.0),
        typical_cost_inr_per_acre=11500.0,
        reference_price_inr_per_qtl=8780.0,
        shelf_life_days_ambient=240.0,
        spoilage_rate_pct_per_day_30c=0.05,
        major_states=["Andhra Pradesh", "Rajasthan", "Maharashtra", "Karnataka"],
        notes="Short-duration catch crop that restores soil nitrogen between main seasons.",
    ),
    CropProfile(
        crop_id="turmeric",
        name="Turmeric",
        local_names={"te": "పసుపు (Pasupu)", "hi": "हल्दी (Haldi)"},
        category="Spice / Rhizome",
        seasons=["kharif"],
        duration_days_min=240,
        duration_days_max=270,
        optimal_temp_c=(20.0, 34.0),
        optimal_ph=(5.5, 7.5),
        water_requirement_mm=(1000.0, 1500.0),
        preferred_textures=["loam", "sandy loam", "clay loam", "red loam"],
        recommended_npk_kg_per_ha={"N": 120.0, "P2O5": 60.0, "K2O": 120.0},
        kc_stages={"initial": 0.50, "development": 0.85, "mid": 1.15, "late": 0.75},
        typical_yield_qtl_per_acre=(20.0, 30.0),
        typical_cost_inr_per_acre=82000.0,
        reference_price_inr_per_qtl=12500.0,
        shelf_life_days_ambient=300.0,
        spoilage_rate_pct_per_day_30c=0.04,
        major_states=["Andhra Pradesh", "Telangana", "Maharashtra", "Tamil Nadu"],
        notes="Duggirala (Guntur) & Kadapa cured turmeric hubs. Requires well-drained raised beds to avoid rhizome rot.",
    ),
    CropProfile(
        crop_id="onion",
        name="Onion",
        local_names={"te": "ఉల్లిపాయ (Ullipaya)", "hi": "प्याज (Pyaz)"},
        category="Vegetable",
        seasons=["kharif", "rabi"],
        duration_days_min=110,
        duration_days_max=135,
        optimal_temp_c=(16.0, 30.0),
        optimal_ph=(6.0, 7.5),
        water_requirement_mm=(450.0, 650.0),
        preferred_textures=["loam", "sandy loam", "clay loam", "silt loam"],
        recommended_npk_kg_per_ha={"N": 100.0, "P2O5": 50.0, "K2O": 60.0},
        kc_stages={"initial": 0.70, "development": 0.90, "mid": 1.05, "late": 0.75},
        typical_yield_qtl_per_acre=(70.0, 110.0),
        typical_cost_inr_per_acre=42000.0,
        reference_price_inr_per_qtl=2200.0,
        shelf_life_days_ambient=45.0,
        spoilage_rate_pct_per_day_30c=0.9,
        major_states=["Maharashtra", "Andhra Pradesh", "Karnataka", "Madhya Pradesh", "Gujarat"],
        notes="Kurnool & Kadapa kharif/rabi onion markets; Nashik Lasalgaon sets national benchmark. Stop irrigation 10-15 days pre-harvest for storage life.",
    ),
    CropProfile(
        crop_id="sugarcane",
        name="Sugarcane",
        local_names={"te": "చెరకు (Cheraku)", "hi": "गन्ना (Ganna)"},
        category="Cash Crop",
        seasons=["perennial", "kharif", "rabi"],
        duration_days_min=320,
        duration_days_max=365,
        optimal_temp_c=(22.0, 38.0),
        optimal_ph=(6.0, 7.8),
        water_requirement_mm=(1500.0, 2200.0),
        preferred_textures=["loam", "clay loam", "silt loam", "clay"],
        recommended_npk_kg_per_ha={"N": 225.0, "P2O5": 100.0, "K2O": 120.0},
        kc_stages={"initial": 0.40, "development": 0.90, "mid": 1.25, "late": 0.75},
        typical_yield_qtl_per_acre=(350.0, 480.0),
        typical_cost_inr_per_acre=65000.0,
        reference_price_inr_per_qtl=340.0,
        shelf_life_days_ambient=2.5,
        spoilage_rate_pct_per_day_30c=12.0,
        major_states=["Uttar Pradesh", "Maharashtra", "Karnataka", "Andhra Pradesh", "Tamil Nadu"],
        notes="Sucrose drops rapidly after 24-48h post-harvest; coordinate harvest strictly with sugar mill cutting order.",
    ),
    CropProfile(
        crop_id="coconut",
        name="Coconut",
        local_names={"te": "కొబ్బరి (Kobbari)", "hi": "नारियल (Nariyal)"},
        category="Plantation",
        seasons=["perennial"],
        duration_days_min=365,
        duration_days_max=365,
        optimal_temp_c=(22.0, 35.0),
        optimal_ph=(5.2, 8.0),
        water_requirement_mm=(1200.0, 1800.0),
        preferred_textures=["sandy loam", "loamy sand", "alluvial loam", "loam", "red loam"],
        recommended_npk_kg_per_ha={"N": 90.0, "P2O5": 55.0, "K2O": 210.0},
        kc_stages={"initial": 0.80, "development": 0.90, "mid": 0.95, "late": 0.85},
        typical_yield_qtl_per_acre=(45.0, 70.0),
        typical_cost_inr_per_acre=32000.0,
        reference_price_inr_per_qtl=2800.0,
        shelf_life_days_ambient=45.0,
        spoilage_rate_pct_per_day_30c=0.5,
        major_states=["Andhra Pradesh", "Kerala", "Tamil Nadu", "Karnataka"],
        notes="Konaseema / East & West Godavari coastal belt. Potash (K2O) is critical for nut size and copra oil content.",
    ),
    CropProfile(
        crop_id="chickpea",
        name="Chickpea (Bengal Gram / Chana)",
        local_names={"te": "శనగ (Sanaga)", "hi": "चना (Chana)"},
        category="Pulse",
        seasons=["rabi"],
        duration_days_min=95,
        duration_days_max=115,
        optimal_temp_c=(15.0, 28.0),
        optimal_ph=(6.0, 8.0),
        water_requirement_mm=(250.0, 400.0),
        preferred_textures=["clay", "clay loam", "black cotton clay", "loam"],
        recommended_npk_kg_per_ha={"N": 20.0, "P2O5": 50.0, "K2O": 0.0},
        kc_stages={"initial": 0.40, "development": 0.75, "mid": 1.00, "late": 0.35},
        typical_yield_qtl_per_acre=(5.5, 8.5),
        typical_cost_inr_per_acre=16000.0,
        reference_price_inr_per_qtl=5958.0,
        shelf_life_days_ambient=240.0,
        spoilage_rate_pct_per_day_30c=0.05,
        major_states=["Andhra Pradesh", "Madhya Pradesh", "Maharashtra", "Rajasthan", "Karnataka"],
        notes="Major rabi residual-moisture crop in Prakasam, Kurnool, and Anantapur black soils (JG-11, NBeG-49).",
    ),
    CropProfile(
        crop_id="wheat",
        name="Wheat",
        local_names={"te": "గోధుమ (Godhuma)", "hi": "गेहूँ (Gehun)"},
        category="Cereal",
        seasons=["rabi"],
        duration_days_min=115,
        duration_days_max=140,
        optimal_temp_c=(12.0, 25.0),
        optimal_ph=(6.0, 7.5),
        water_requirement_mm=(450.0, 600.0),
        preferred_textures=["loam", "clay loam", "silt loam"],
        recommended_npk_kg_per_ha={"N": 120.0, "P2O5": 60.0, "K2O": 40.0},
        kc_stages={"initial": 0.30, "development": 0.75, "mid": 1.15, "late": 0.40},
        typical_yield_qtl_per_acre=(16.0, 22.0),
        typical_cost_inr_per_acre=19500.0,
        reference_price_inr_per_qtl=2610.0,
        shelf_life_days_ambient=240.0,
        spoilage_rate_pct_per_day_30c=0.05,
        major_states=["Punjab", "Haryana", "Uttar Pradesh", "Madhya Pradesh", "Rajasthan"],
        notes="Cool rabi cereal; sensitive to terminal heat >32°C during grain filling. Crown Root Initiation (CRI) irrigation at 21 DAS is critical.",
    ),
    CropProfile(
        crop_id="soybean",
        name="Soybean",
        local_names={"te": "సోయాబీన్ (Soybean)", "hi": "सोयाबीन (Soybean)"},
        category="Oilseed / Legume",
        seasons=["kharif"],
        duration_days_min=90,
        duration_days_max=110,
        optimal_temp_c=(20.0, 32.0),
        optimal_ph=(6.0, 7.5),
        water_requirement_mm=(450.0, 650.0),
        preferred_textures=["clay loam", "loam", "black cotton clay", "silt loam"],
        recommended_npk_kg_per_ha={"N": 30.0, "P2O5": 60.0, "K2O": 40.0},
        kc_stages={"initial": 0.40, "development": 0.80, "mid": 1.15, "late": 0.50},
        typical_yield_qtl_per_acre=(6.0, 10.0),
        typical_cost_inr_per_acre=16500.0,
        reference_price_inr_per_qtl=5708.0,
        shelf_life_days_ambient=180.0,
        spoilage_rate_pct_per_day_30c=0.08,
        major_states=["Madhya Pradesh", "Maharashtra", "Rajasthan", "Telangana"],
        notes="Nitrogen-fixing kharif oilseed; sulphur (20 kg/ha) improves oil percentage.",
    ),
    CropProfile(
        crop_id="potato",
        name="Potato",
        local_names={"te": "బంగాళాదుంప (Bangaladumpa)", "hi": "आलू (Aloo)"},
        category="Vegetable / Tuber",
        seasons=["rabi"],
        duration_days_min=85,
        duration_days_max=110,
        optimal_temp_c=(14.0, 24.0),
        optimal_ph=(5.2, 6.5),
        water_requirement_mm=(450.0, 650.0),
        preferred_textures=["sandy loam", "loam", "silt loam"],
        recommended_npk_kg_per_ha={"N": 150.0, "P2O5": 80.0, "K2O": 100.0},
        kc_stages={"initial": 0.50, "development": 0.85, "mid": 1.15, "late": 0.75},
        typical_yield_qtl_per_acre=(85.0, 125.0),
        typical_cost_inr_per_acre=48000.0,
        reference_price_inr_per_qtl=1450.0,
        shelf_life_days_ambient=25.0,
        spoilage_rate_pct_per_day_30c=2.2,
        major_states=["Uttar Pradesh", "West Bengal", "Bihar", "Gujarat", "Punjab", "Karnataka"],
        notes="Requires cool night temperatures (<20°C) for tuberization and well-aerated loose soil.",
    ),
    CropProfile(
        crop_id="mustard",
        name="Mustard (Rapeseed-Mustard)",
        local_names={"te": "ఆవాలు (Avalu)", "hi": "सरसों (Sarson)"},
        category="Oilseed",
        seasons=["rabi"],
        duration_days_min=110,
        duration_days_max=135,
        optimal_temp_c=(12.0, 26.0),
        optimal_ph=(6.0, 7.8),
        water_requirement_mm=(250.0, 400.0),
        preferred_textures=["sandy loam", "loam", "silt loam"],
        recommended_npk_kg_per_ha={"N": 80.0, "P2O5": 40.0, "K2O": 20.0},
        kc_stages={"initial": 0.35, "development": 0.75, "mid": 1.10, "late": 0.35},
        typical_yield_qtl_per_acre=(5.5, 8.5),
        typical_cost_inr_per_acre=14000.0,
        reference_price_inr_per_qtl=6613.0,
        shelf_life_days_ambient=240.0,
        spoilage_rate_pct_per_day_30c=0.05,
        major_states=["Rajasthan", "Uttar Pradesh", "Madhya Pradesh", "Haryana"],
        notes="Low-water rabi oilseed; responds strongly to sulphur (SSP preferred over DAP).",
    ),
]

CROP_BY_ID: dict[str, CropProfile] = {c.crop_id: c for c in CROP_PROFILES}

CROP_ALIASES: dict[str, str] = {
    "rice": "paddy",
    "vari": "paddy",
    "dhan": "paddy",
    "mamidi": "mango",
    "banganapalli": "mango",
    "totapuri": "mango",
    "peanut": "groundnut",
    "verushanaga": "groundnut",
    "moongfali": "groundnut",
    "mirapa": "chilli",
    "chili": "chilli",
    "mirch": "chilli",
    "patti": "cotton",
    "kapas": "cotton",
    "tamata": "tomato",
    "corn": "maize",
    "mokkajonna": "maize",
    "arati": "banana",
    "kela": "banana",
    "pigeon pea": "red_gram",
    "tur": "red_gram",
    "arhar": "red_gram",
    "kandi": "red_gram",
    "urad": "black_gram",
    "minumu": "black_gram",
    "moong": "green_gram",
    "pesara": "green_gram",
    "haldi": "turmeric",
    "pasupu": "turmeric",
    "pyaz": "onion",
    "ullipaya": "onion",
    "ganna": "sugarcane",
    "cheraku": "sugarcane",
    "kobbari": "coconut",
    "chana": "chickpea",
    "bengal gram": "chickpea",
    "sanaga": "chickpea",
    "gehun": "wheat",
    "soya": "soybean",
    "aloo": "potato",
    "sarson": "mustard",
}


def find_crop(query: str) -> CropProfile | None:
    """Resolve a crop by ID, English name, or Telugu/Hindi alias using word-boundary matching."""
    key = query.strip().lower().replace("-", "_").replace(" ", "_")
    if key in CROP_BY_ID:
        return CROP_BY_ID[key]
    raw = query.strip().lower()
    if raw in CROP_ALIASES:
        return CROP_BY_ID[CROP_ALIASES[raw]]
    words = raw.replace("_", " ").replace("-", " ")
    for alias, cid in CROP_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", words):
            return CROP_BY_ID[cid]
    for crop in CROP_PROFILES:
        if raw in crop.name.lower() or any(raw in v.lower() for v in crop.local_names.values()):
            return crop
    return None


# ---------------------------------------------------------------------------
# Verification records (checked 2026-12-05). See docs/DATA_VERIFICATION.md.
# ---------------------------------------------------------------------------

#: Field groups of a crop profile and the CropProfile attributes each one covers.
CROP_FIELD_GROUPS: dict[str, tuple[str, ...]] = {
    "fertilizer_dose": ("recommended_npk_kg_per_ha",),
    "duration": ("duration_days_min", "duration_days_max"),
    "ph": ("optimal_ph",),
    "kc": ("kc_stages",),
    "yield": ("typical_yield_qtl_per_acre",),
    "cost": ("typical_cost_inr_per_acre",),
    "reference_price": ("reference_price_inr_per_qtl",),
    "shelf_life": ("shelf_life_days_ambient",),
    "spoilage_rate": ("spoilage_rate_pct_per_day_30c",),
    "climate_water_soil": ("optimal_temp_c", "water_requirement_mm", "preferred_textures"),
}

_ANGRAU = "angrau_rars_tirupati_2016"
_CESS = "cess_ap_fertiliser_2026"
_IISS = "icar_iiss_gfr_2026"
_FAO = "fao56_table12"
_KC_DEV = " The 'development' value is RICE's own in-between figure; FAO-56 gives no development-stage Kc (it interpolates)."


def _msp(text: str, key: str) -> VerificationRecord:
    return record(
        "verified",
        f"This is the minimum support price, {text}. It is not a market price: mandi prices can be lower or higher, "
        "and MSP procurement is not available for every crop in every district.",
        key,
    )


_KH = "pib_msp_kharif_2026_27"
_RB = "pib_msp_rabi_2027_28"

_OVERRIDES: dict[str, dict[str, VerificationRecord]] = {
    "paddy": {
        "fertilizer_dose": record(
            "partly_verified",
            "80-60-40 kg/ha is ANGRAU's KHARIF dose for the Southern zone; ANGRAU's rabi dose is 120-60-40 (corrected from 120-60-40, "
            "which is the rabi dose). ANGRAU kharif doses by zone, as quoted by CESS 2026: Godavari 90-60-60, Krishna 80 to 90-60-40 to 60. "
            "ICAR-IISS 2026 district recommendations for rice in AP range from 60 to 110 kg N/ha. The tool has one dose for all seasons and zones.",
            _ANGRAU, _CESS, _IISS,
        ),
        "duration": record(
            "partly_verified",
            "115-150 days lies inside the range of ANGRAU Southern-zone varieties (90-95 days for Varalu to 170 for Sri Ranga; MTU 1010 is 125).",
            _ANGRAU,
        ),
        "kc": record("verified", "FAO-56 Table 12, rice: Kc ini 1.05, mid 1.20, end 0.90-0.60." + _KC_DEV, _FAO),
        "yield": record(
            "partly_verified",
            "22-30 qtl/acre lies inside the varietal yields ANGRAU lists (1.6-3.2 t/acre); these are variety potentials, not average farm yields.",
            _ANGRAU,
        ),
        "reference_price": _msp("paddy (common) Rs 2441/qtl for KMS 2026-27; Grade A is Rs 2461", _KH),
    },
    "mango": {
        "fertilizer_dose": record(
            "partly_verified",
            "Mango is dosed PER TREE BY AGE, not per hectare. ANGRAU: 100 g each of N, P2O5 and K2O per tree per year of age, up to 1 kg each "
            "from the tenth year. TNAU: 1.0 kg N, 1.0 kg P2O5, 1.5 kg K2O per tree from the sixth year. The per-hectare figure 100-100-100 is "
            "DERIVED for trees ten years or older at 10 m x 10 m (100 trees/ha); ANGRAU spacing is 8-12 m (69-156 trees/ha). It is wrong for "
            "young or high-density orchards. Corrected from 100-50-100, which no source supported.",
            _ANGRAU, "tnau_mango",
        ),
        "ph": record("verified", "ANGRAU: pH 5.5 to 7.5 for good growth and production of mango.", _ANGRAU),
        "kc": record("unverified", "Mango is not listed in FAO-56 Table 12; these Kc values have no checked source.", _FAO),
        "yield": record(
            "partly_verified",
            "TNAU gives 8-10 t/ha up to 15 years and 15-20 t/ha from 15-20 years (32-81 qtl/acre); 35-60 qtl/acre lies inside that. Tamil Nadu figures, not AP.",
            "tnau_mango",
        ),
    },
    "groundnut": {
        "fertilizer_dose": record(
            "verified",
            "ANGRAU: 20 N + 40 P2O5 + 50 K2O kg/ha as basal for kharif (rabi: the same plus 10 kg N/ha at flowering), phosphorus as single super phosphate; gypsum 500 kg/ha at flowering.",
            _ANGRAU,
        ),
        "duration": record(
            "verified",
            "Corrected from 100-120 to 105-130 days: ANGRAU kharif varieties take 105-110 days (bold types 125-130); rabi 110-140.",
            _ANGRAU,
        ),
        "kc": record("verified", "FAO-56 Table 12, groundnut: Kc mid 1.15, end 0.60; legume-group Kc ini 0.40 (corrected from 0.45)." + _KC_DEV, _FAO),
        "reference_price": _msp("groundnut Rs 7517/qtl for KMS 2026-27", _KH),
    },
    "chilli": {
        "fertilizer_dose": record(
            "verified",
            "ANGRAU: 300 N + 60 P2O5 + 120 K2O kg/ha for IRRIGATED chilli, with 25 t FYM/ha (corrected from 150-60-80). The source gives no rainfed dose; a rainfed crop needs less.",
            _ANGRAU,
        ),
        "kc": record(
            "partly_verified",
            "Chilli is not listed separately in FAO-56 Table 12. Values equal the sweet pepper row (Kc ini 0.6 for the group, mid 1.05, end 0.90), used as a proxy." + _KC_DEV,
            _FAO,
        ),
    },
    "cotton": {
        "fertilizer_dose": record(
            "partly_verified",
            "DERIVED from ANGRAU: hybrids 48 N + 24 P2O5 + 24 K2O kg/acre (about 120-60-60 kg/ha) and, for Bt hybrids, 25% more N, giving about 150-60-60 "
            "(corrected from 120-60-60, the non-Bt hybrid dose). American varieties: 36-18-18 kg/acre.",
            _ANGRAU,
        ),
        "kc": record("verified", "FAO-56 Table 12, cotton: Kc ini 0.35, mid 1.15-1.20, end 0.70-0.50." + _KC_DEV, _FAO),
        "reference_price": _msp("cotton (medium staple) Rs 8267/qtl for 2026-27; long staple is Rs 8667", _KH),
    },
    "tomato": {
        "fertilizer_dose": record(
            "verified",
            "ANGRAU: 100 N, 50 P2O5, 50 K2O kg/ha for tomato, with 20-25 t FYM/ha (corrected from 120-60-60).",
            _ANGRAU,
        ),
        "kc": record("verified", "FAO-56 Table 12, tomato: Kc ini 0.6 (group), mid 1.15, end 0.70-0.90." + _KC_DEV, _FAO),
    },
    "maize": {
        "fertilizer_dose": record(
            "partly_verified",
            "Sources disagree, and the dose depends on season. ANGRAU RARS Tirupati: kharif 150-200 N, 60 P2O5, 60 K2O; rabi 200-250 N, 80, 80. "
            "ANGRAU Vyavasaya Panchangam as quoted by CESS 2026: 182-60-50. ICAR-IISS 2026 gives the earlier AP state dose as 120-50-40 (kharif) and "
            "district doses of 90-210 kg N. 150-60-50 sits at the low end of the ANGRAU kharif range.",
            _ANGRAU, _CESS, _IISS,
        ),
        "duration": record(
            "partly_verified",
            "ANGRAU hybrids: short under 90 days, medium 90-100, long 100-120. 95-115 covers the medium and long groups.",
            _ANGRAU,
        ),
        "ph": record("verified", "ANGRAU: optimum pH 6.5 to 7.5 for maize (corrected from 5.8-7.5).", _ANGRAU),
        "kc": record("verified", "FAO-56 Table 12, field maize: Kc mid 1.20, end 0.60-0.35; cereal-group Kc ini 0.30 (corrected from 0.35)." + _KC_DEV, _FAO),
        "reference_price": _msp("maize Rs 2410/qtl for KMS 2026-27", _KH),
    },
    "banana": {
        "fertilizer_dose": record(
            "unverified",
            "NOT SUPPORTED, and probably far too low. Banana is dosed PER PLANT: TNAU gives 110 g N, 35 g P2O5, 330 g K2O per plant (garden land, "
            "varieties other than Nendran) or 200:30:300 g per plant under fertigation, at about 3,080 plants/ha for Robusta spacing. That is several "
            "hundred kg N and K2O per hectare, against 200-60-250 here. No Andhra Pradesh recommendation was found, so the value was left unchanged. "
            "Do not dose banana from this tool.",
            "tnau_banana",
        ),
        "duration": record(
            "partly_verified",
            "TNAU: bunches are ready 12 to 15 months after planting (corrected from 300-365 to 365-455 days). Tamil Nadu figure; tissue-culture Grand Naine in AP may be earlier (not checked).",
            "tnau_banana",
        ),
        "kc": record("verified", "FAO-56 Table 12, banana first year: Kc ini 0.50, mid 1.10, end 1.00 (second year: 1.00, 1.20, 1.10)." + _KC_DEV, _FAO),
    },
    "red_gram": {
        "fertilizer_dose": record(
            "verified",
            "ANGRAU: kharif 20 N + 50 P2O5 kg/ha as basal, no potash (corrected from 20-50-20). CESS 2026 quotes the same 20-50-0 from Vyavasaya Panchangam.",
            _ANGRAU, _CESS,
        ),
        "kc": record(
            "partly_verified",
            "Pigeon pea is not listed separately in FAO-56 Table 12. Values now equal the legume group row (Kc ini 0.4, mid 1.15, end 0.55); mid corrected from 1.05." + _KC_DEV,
            _FAO,
        ),
        "reference_price": _msp("tur/arhar Rs 8450/qtl for KMS 2026-27", _KH),
    },
    "black_gram": {
        "fertilizer_dose": record(
            "verified",
            "ANGRAU: 20:50:0 N:P:K kg/ha for black gram and green gram (corrected from 20-50-20). CESS 2026 quotes the same from Vyavasaya Panchangam.",
            _ANGRAU, _CESS,
        ),
        "kc": record(
            "partly_verified",
            "Black gram is not listed separately in FAO-56 Table 12. Values lie within the 'green gram and cowpeas' row (Kc ini 0.4 group, mid 1.05, end 0.60-0.35), used as a proxy." + _KC_DEV,
            _FAO,
        ),
        "reference_price": _msp("urad Rs 8200/qtl for KMS 2026-27", _KH),
    },
    "green_gram": {
        "fertilizer_dose": record(
            "verified",
            "ANGRAU: 20:50:0 N:P:K kg/ha for black gram and green gram (corrected from 20-40-20).",
            _ANGRAU,
        ),
        "kc": record("verified", "FAO-56 Table 12, green gram and cowpeas: Kc ini 0.4 (group), mid 1.05, end 0.60-0.35." + _KC_DEV, _FAO),
        "reference_price": _msp("moong Rs 8780/qtl for KMS 2026-27", _KH),
    },
    "turmeric": {
        "kc": record("unverified", "Turmeric is not listed in FAO-56 Table 12; these Kc values have no checked source.", _FAO),
    },
    "onion": {
        "fertilizer_dose": record(
            "verified",
            "ANGRAU: 100:50:60 NPK kg/ha with 25 t FYM/ha (K2O corrected from 50 to 60).",
            _ANGRAU,
        ),
        "kc": record("verified", "FAO-56 Table 12, dry onion: Kc ini 0.7 (group), mid 1.05, end 0.75." + _KC_DEV, _FAO),
    },
    "sugarcane": {
        "fertilizer_dose": record(
            "verified",
            "ANGRAU: nitrogen 224 kg/ha in two splits, phosphorus 100 kg and potassium 120 kg/ha at planting (225-100-120 here). "
            "Early-planted crop: 168 kg N; ratoon: 336 kg N.",
            _ANGRAU,
        ),
        "kc": record("verified", "FAO-56 Table 12, sugar cane: Kc ini 0.40, mid 1.25, end 0.75." + _KC_DEV, _FAO),
    },
    "coconut": {
        "fertilizer_dose": record(
            "unverified",
            "Not checked. Coconut is normally dosed per palm, not per hectare; treat the per-hectare figure with caution.",
        ),
        "kc": record(
            "unverified",
            "Coconut is not listed in FAO-56 Table 12. The nearest row, 'palm trees', is 0.95 / 1.00 / 1.00, which differs from 0.80 / 0.95 / 0.85 here; left unchanged.",
            _FAO,
        ),
    },
    "chickpea": {
        "fertilizer_dose": record(
            "partly_verified",
            "ANGRAU RARS Tirupati: 20 kg N, 50 kg P2O5 and 40 kg S per ha as basal, no potash (corrected from 20-50-20). "
            "CESS 2026 quotes a different figure (50-125-0) for Bengal gram from Vyavasaya Panchangam; the two were not reconciled.",
            _ANGRAU, _CESS,
        ),
        "kc": record("verified", "FAO-56 Table 12, chick pea: Kc ini 0.4 (group), mid 1.00, end 0.35." + _KC_DEV, _FAO),
        "reference_price": _msp("gram Rs 5958/qtl for RMS 2027-28", _RB),
    },
    "wheat": {
        "kc": record(
            "partly_verified",
            "FAO-56 Table 12: spring wheat Kc mid 1.15, end 0.25-0.4, cereal-group Kc ini 0.3 (ini corrected from 0.35). "
            "FAO's winter-wheat row has Kc ini 0.7 on non-frozen soil; which row suits Indian rabi wheat was not checked.",
            _FAO,
        ),
        "reference_price": _msp("wheat Rs 2610/qtl for RMS 2027-28", _RB),
    },
    "soybean": {
        "fertilizer_dose": record(
            "verified",
            "ANGRAU: 30 N + 60 P2O5 + 40 K2O kg/ha when the seed is inoculated with Rhizobium (N corrected from 25); 60-90 kg N if not inoculated.",
            _ANGRAU,
        ),
        "kc": record("verified", "FAO-56 Table 12, soybeans: Kc ini 0.4 (group), mid 1.15, end 0.50." + _KC_DEV, _FAO),
        "reference_price": _msp("soybean (yellow) Rs 5708/qtl for KMS 2026-27", _KH),
    },
    "potato": {
        "kc": record("verified", "FAO-56 Table 12, potato: Kc ini 0.5 (group), mid 1.15, end 0.75." + _KC_DEV, _FAO),
    },
    "mustard": {
        "kc": record("verified", "FAO-56 Table 12, rapeseed/canola: Kc ini 0.35, mid 1.0-1.15, end 0.35." + _KC_DEV, _FAO),
        "reference_price": _msp("rapeseed & mustard Rs 6613/qtl for RMS 2027-28", _RB),
    },
}

_NO_MSP_PRICE = VerificationRecord(
    status="unverified",
    note="No MSP exists for this crop and no market-price source was checked; the reference price was written from model memory.",
)

CROP_FIELD_VERIFICATION: dict[str, dict[str, VerificationRecord]] = {}
for _crop in CROP_PROFILES:
    _fields = {group: NOT_CHECKED for group in CROP_FIELD_GROUPS}
    _fields["reference_price"] = _NO_MSP_PRICE
    _fields.update(_OVERRIDES.get(_crop.crop_id, {}))
    CROP_FIELD_VERIFICATION[_crop.crop_id] = _fields


def crop_trust_notes(crop_id: str, fields: tuple[str, ...]) -> list[str]:
    """Lines for a tool's `limitations`: one per requested field group that is not fully verified."""
    crop = CROP_BY_ID.get(crop_id)
    name = crop.name if crop else crop_id
    notes: list[str] = []
    for f in fields:
        rec = CROP_FIELD_VERIFICATION.get(crop_id, {}).get(f, NOT_CHECKED)
        label = f.replace("_", " ")
        if rec.status == "verified":
            continue
        notes.append(f"{label} for {name}: {rec.status.replace('_', ' ').upper()}. {rec.note}")
    return notes


def crop_trust_summary(crop_id: str, fields: tuple[str, ...]) -> str:
    """Short text for `provenance.freshness`, e.g. 'fertilizer dose: verified; cost: unverified (checked 2026-12-05)'."""
    parts = []
    for f in fields:
        rec = CROP_FIELD_VERIFICATION.get(crop_id, {}).get(f, NOT_CHECKED)
        parts.append(f"{f.replace('_', ' ')}: {rec.status.replace('_', ' ')}")
    return "; ".join(parts) + f" (data check of {CHECKED_ON})"
