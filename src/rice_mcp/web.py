"""RICE Farm Intelligence Studio — Ready-to-use FastAPI REST API + Interactive Web Dashboard (`rice-web`)."""

from __future__ import annotations

import argparse
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
import uvicorn
from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

from agribench.runner import run_benchmark
from agridatakit import (
    analyze_soil,
    ask_rice_agent,
    calculate_farm_profit,
    calculate_fertilizer,
    compare_commodities,
    compare_markets_net_profit,
    diagnose_crop_symptoms,
    fetch_mandi_prices,
    fetch_rainfall,
    fetch_soil_profile,
    fetch_spray_and_air_quality,
    fetch_weather,
    find_schemes,
    get_agri_advisory,
    get_farm_store,
    get_irrigation_advice,
    recommend_crop,
    search_crops,
    transcribe_farmer_voice,
)
from agridatakit.config import get_settings, redact_secrets
from agridatakit.connectors.groq_ai import LANGUAGE_NAMES, whisper_language_code
from rice_mcp.ops import METRICS, ProductionOpsMiddleware
from rice_mcp.plugins import include_router_plugins
from rice_mcp.security import require_admin_if_configured

MAX_VOICE_UPLOAD_BYTES = 10 * 1024 * 1024


class AskRequest(BaseModel):
    question: str
    language: str = "auto"


class DoctorRequest(BaseModel):
    crop: str = "mango"
    symptoms: str
    location: str | None = "Nuzvid"
    latitude: float | None = None
    longitude: float | None = None
    growth_stage: str = "mid"
    language: str = "English"


class SoilAnalyzeRequest(BaseModel):
    ph: float | None = None
    organic_carbon_pct: float | None = None
    nitrogen_kg_ha: float | None = None
    phosphorus_kg_ha: float | None = None
    potassium_kg_ha: float | None = None
    ec_ds_m: float | None = None
    soil_texture: str | None = None
    location: str | None = None
    latitude: float | None = None
    longitude: float | None = None


class RecommendCropRequest(BaseModel):
    season: str = "kharif"
    location: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    soil_ph: float | None = None
    soil_texture: str | None = None
    avg_temp_c: float | None = None
    expected_rainfall_mm: float | None = None
    irrigation_available: bool = True
    top_k: int = 5


class FertilizerRequest(BaseModel):
    crop: str = "paddy"
    area_acres: float = 2.0
    soil_n_kg_ha: float | None = None
    soil_p_kg_ha: float | None = None
    soil_k_kg_ha: float | None = None
    prefer_ssp_over_dap: bool = False


class ProfitRequest(BaseModel):
    crop: str = "mango"
    area_acres: float = 2.0
    expected_price_inr_per_qtl: float | None = None
    custom_cost_inr_per_acre: float | None = None
    land_lease_inr_per_acre: float = 0.0


class PostHarvestRequest(BaseModel):
    commodity: str = "Mango"
    origin_location: str | None = "Nuzvid"
    latitude: float | None = None
    longitude: float | None = None
    quantity_qtl: float = Field(default=30.0, gt=0)
    days_since_harvest: float = Field(default=0.5, ge=0)
    ambient_temp_c: float | None = None
    cold_chain: bool = False


class AdvisoryRequest(BaseModel):
    crop: str = "mango"
    location: str | None = "Nuzvid"
    latitude: float | None = None
    longitude: float | None = None
    growth_stage: str = "mid"
    area_acres: float = 2.0
    irrigation_method: str = "drip"
    soil_n_kg_ha: float | None = None
    soil_p_kg_ha: float | None = None
    soil_k_kg_ha: float | None = None
    farm_id: str = "AP-FARM-001"


STUDIO_HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>RICE — Open Agricultural Intelligence Studio</title>
  <style>
    :root {
      --bg: #f6f5f0;
      --surface: #ffffff;
      --ink: #1a241c;
      --muted: #58655a;
      --border: #dfe3da;
      --accent: #1d6f42;
      --accent-soft: #e6f4ec;
      --warn: #b45309;
      --warn-soft: #fef3c7;
      --danger: #b91c1c;
      --danger-soft: #fee2e2;
      --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0; font-family: var(--sans); background: var(--bg); color: var(--ink);
      line-height: 1.5;
    }
    header {
      background: linear-gradient(135deg, #123c24 0%, #1d6f42 60%, #2d8a56 100%);
      color: #fff; padding: 24px 28px; border-bottom: 1px solid rgba(255,255,255,0.15);
    }
    .header-inner { max-width: 1240px; margin: 0 auto; display: flex; flex-wrap: wrap; gap: 16px; justify-content: space-between; align-items: center; }
    .brand h1 { margin: 0; font-size: 1.55rem; letter-spacing: -0.02em; }
    .brand p { margin: 4px 0 0; opacity: 0.9; font-size: 0.92rem; }
    .pill-row { display: flex; flex-wrap: wrap; gap: 8px; }
    .pill {
      background: rgba(255,255,255,0.14); border: 1px solid rgba(255,255,255,0.22);
      padding: 4px 10px; border-radius: 999px; font-size: 0.78rem; color: #fff; text-decoration: none;
    }
    .pill:hover { background: rgba(255,255,255,0.24); }
    main { max-width: 1240px; margin: 22px auto 60px; padding: 0 20px; }
    .tabs { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 18px; }
    .tab-btn {
      background: var(--surface); border: 1px solid var(--border); color: var(--ink);
      padding: 9px 14px; border-radius: 10px; cursor: pointer; font-weight: 600; font-size: 0.88rem;
      transition: all 0.15s ease;
    }
    .tab-btn.active { background: var(--accent); color: #fff; border-color: var(--accent); }
    .tab-btn:hover:not(.active) { border-color: var(--accent); color: var(--accent); }
    .grid { display: grid; grid-template-columns: 360px 1fr; gap: 20px; align-items: start; }
    @media (max-width: 920px) { .grid { grid-template-columns: 1fr; } }
    .card {
      background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
      padding: 18px 20px; box-shadow: 0 1px 3px rgba(0,0,0,0.03);
    }
    .card h2 { margin: 0 0 12px; font-size: 1.05rem; }
    .card h3 { margin: 14px 0 8px; font-size: 0.94rem; color: var(--muted); }
    label { display: block; font-size: 0.82rem; font-weight: 600; color: var(--muted); margin: 10px 0 4px; }
    input, select {
      width: 100%; padding: 9px 10px; border: 1px solid var(--border); border-radius: 8px;
      font-size: 0.9rem; background: #fff; color: var(--ink);
    }
    .row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    .btn {
      margin-top: 14px; width: 100%; padding: 10px 14px; border: 0; border-radius: 10px;
      background: var(--accent); color: #fff; font-weight: 700; font-size: 0.92rem; cursor: pointer;
    }
    .btn:hover { filter: brightness(1.06); }
    .btn-secondary {
      background: var(--accent-soft); color: var(--accent); border: 1px solid #c3e6d0; margin-top: 8px;
    }
    .presets { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }
    .preset-chip {
      font-size: 0.76rem; padding: 4px 9px; border-radius: 999px; border: 1px solid var(--border);
      background: var(--bg); cursor: pointer; color: var(--ink);
    }
    .preset-chip:hover { border-color: var(--accent); color: var(--accent); }
    .provenance-bar {
      display: flex; flex-wrap: wrap; gap: 8px; align-items: center;
      padding: 10px 12px; border-radius: 10px; background: var(--accent-soft); border: 1px solid #c8e7d3;
      margin-bottom: 14px; font-size: 0.82rem;
    }
    .badge {
      display: inline-block; padding: 2px 8px; border-radius: 999px; font-weight: 700; font-size: 0.74rem;
      text-transform: uppercase; letter-spacing: 0.03em;
    }
    .badge-high { background: #166534; color: #fff; }
    .badge-medium { background: #b45309; color: #fff; }
    .badge-low { background: #991b1b; color: #fff; }
    .kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; margin-bottom: 14px; }
    .kpi { background: var(--bg); border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px; }
    .kpi .label { font-size: 0.74rem; color: var(--muted); text-transform: uppercase; font-weight: 600; }
    .kpi .val { font-size: 1.15rem; font-weight: 800; margin-top: 2px; color: var(--ink); }
    table { width: 100%; border-collapse: collapse; font-size: 0.84rem; margin: 10px 0; }
    th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--border); }
    th { background: var(--bg); font-weight: 700; color: var(--muted); }
    tr.best-row td { background: var(--accent-soft); font-weight: 600; }
    .alert-box {
      padding: 9px 12px; border-radius: 9px; margin: 8px 0; font-size: 0.84rem;
      background: var(--warn-soft); border: 1px solid #fcd34d; color: #78350f;
    }
    .list { margin: 6px 0 12px; padding-left: 18px; font-size: 0.88rem; }
    .list li { margin-bottom: 5px; }
    details { margin-top: 12px; }
    summary { cursor: pointer; font-size: 0.82rem; font-weight: 600; color: var(--muted); }
    pre {
      background: #141a16; color: #dcfce7; padding: 12px; border-radius: 10px; overflow-x: auto;
      font-family: var(--mono); font-size: 0.78rem; max-height: 360px;
    }
    .hidden { display: none; }
  </style>
</head>
<body>
  <header>
    <div class="header-inner">
      <div class="brand">
        <h1>RICE Open Agriculture Platform v1.0</h1>
        <p>20 MCP Tools &middot; Persistent Farm Digital Twins &middot; WhatsApp Village Bot &middot; Offline Farmer PWA &middot; Groq AI + Whisper &middot; AgriBench</p>
      </div>
      <div class="pill-row">
        <a class="pill" href="/farmer" style="background:#fff;color:#123c24;font-weight:700;">📱 Open Village Farmer PWA</a>
        <a class="pill" href="/docs" target="_blank">REST OpenAPI /docs</a>
        <a class="pill" href="/metrics" target="_blank">/metrics</a>
        <span class="pill" title="See docs/SECURITY.md">Pilot prototype · supervised use only</span>
      </div>
    </div>
  </header>

  <main>
    <div class="tabs" id="tabs">
      <button class="tab-btn active" data-tab="advisory">Farm Digital Twin</button>
      <button class="tab-btn" data-tab="copilot">AI Copilot (EN/TE/HI)</button>
      <button class="tab-btn" data-tab="whatsapp">WhatsApp Village Bot</button>
      <button class="tab-btn" data-tab="doctor">Crop Doctor</button>
      <button class="tab-btn" data-tab="spray">Spray Window &amp; AQI</button>
      <button class="tab-btn" data-tab="postharvest">Mango &amp; Mandi Net Profit</button>
      <button class="tab-btn" data-tab="soil">Soil Health &amp; Fertilizer</button>
      <button class="tab-btn" data-tab="crops">Crop Recommender</button>
      <button class="tab-btn" data-tab="schemes">Govt Schemes</button>
      <button class="tab-btn" data-tab="bench">AgriBench v1.0 Eval</button>
    </div>

    <div class="grid">
      <section class="card" id="control-panel">
        <!-- ADVISORY PANEL -->
        <div class="panel" id="panel-advisory">
          <h2>Integrated Farm Advisory</h2>
          <div class="presets">
            <button class="preset-chip" onclick="presetAdvisory('Nuzvid','mango','mid',2,'drip')">Nuzvid Mango (2 ac)</button>
            <button class="preset-chip" onclick="presetAdvisory('Guntur','chilli','mid',3,'drip')">Guntur Chilli (3 ac)</button>
            <button class="preset-chip" onclick="presetAdvisory('Anantapur','groundnut','development',4,'sprinkler')">Anantapur Groundnut</button>
            <button class="preset-chip" onclick="presetAdvisory('Tenali','paddy','mid',2.5,'flood')">Tenali Paddy</button>
          </div>
          <label>Village / District</label>
          <input id="adv-loc" value="Nuzvid" />
          <div class="row2">
            <div><label>Crop</label><input id="adv-crop" value="mango" /></div>
            <div><label>Area (acres)</label><input id="adv-acres" type="number" step="0.5" value="2" /></div>
          </div>
          <div class="row2">
            <div>
              <label>Growth Stage</label>
              <select id="adv-stage"><option>initial</option><option>development</option><option selected>mid</option><option>late</option></select>
            </div>
            <div>
              <label>Irrigation</label>
              <select id="adv-method"><option selected>drip</option><option>sprinkler</option><option>furrow</option><option>flood</option></select>
            </div>
          </div>
          <button class="btn" onclick="runAdvisory()">Run Live Farm Digital Twin</button>
        </div>

        <!-- POST-HARVEST PANEL -->
        <div class="panel hidden" id="panel-postharvest">
          <h2>Post-Harvest &amp; Spoilage Router</h2>
          <div class="presets">
            <button class="preset-chip" onclick="presetPH('Mango','Nuzvid',30,0.5,false)">Nuzvid Mango Ambient</button>
            <button class="preset-chip" onclick="presetPH('Mango','Nuzvid',30,0.5,true)">Nuzvid Mango Cold-Chain</button>
            <button class="preset-chip" onclick="presetPH('Tomato','Madanapalle',25,0.5,false)">Madanapalle Tomato</button>
          </div>
          <div class="row2">
            <div><label>Commodity</label><input id="ph-comm" value="Mango" /></div>
            <div><label>Origin</label><input id="ph-loc" value="Nuzvid" /></div>
          </div>
          <div class="row2">
            <div><label>Quantity (Quintals)</label><input id="ph-qty" type="number" value="30" /></div>
            <div><label>Days Since Harvest</label><input id="ph-days" type="number" step="0.5" value="0.5" /></div>
          </div>
          <div class="row2">
            <div><label>Ambient Temp °C (blank=live)</label><input id="ph-temp" placeholder="live weather" /></div>
            <div>
              <label>Cold Chain / Reefer?</label>
              <select id="ph-cold"><option value="false" selected>No (Ambient Truck)</option><option value="true">Yes (Pre-cooled Reefer)</option></select>
            </div>
          </div>
          <button class="btn" onclick="runPostHarvest()">Compare Mandi Net Realization</button>
        </div>

        <!-- SOIL & FERTILIZER PANEL -->
        <div class="panel hidden" id="panel-soil">
          <h2>Soil Health Card &amp; NPK Bags</h2>
          <label>Location (optional SoilGrids fill)</label>
          <input id="soil-loc" value="Nuzvid" />
          <div class="row2">
            <div><label>Soil pH</label><input id="soil-ph" type="number" step="0.1" value="6.4" /></div>
            <div><label>Organic Carbon (%)</label><input id="soil-oc" type="number" step="0.05" value="0.45" /></div>
          </div>
          <div class="row2">
            <div><label>Avail. N (kg/ha)</label><input id="soil-n" type="number" value="240" /></div>
            <div><label>Avail. P (kg/ha)</label><input id="soil-p" type="number" value="14" /></div>
          </div>
          <div class="row2">
            <div><label>Avail. K (kg/ha)</label><input id="soil-k" type="number" value="190" /></div>
            <div><label>Crop &amp; Acres (for NPK)</label><input id="soil-crop" value="mango,2" /></div>
          </div>
          <button class="btn" onclick="runSoilAndFert()">Analyze Soil + Compute Fertilizer Plan</button>
        </div>

        <!-- CROP RECOMMENDER PANEL -->
        <div class="panel hidden" id="panel-crops">
          <h2>Transparent Crop Recommender</h2>
          <label>Location</label>
          <input id="rec-loc" value="Anantapur" />
          <div class="row2">
            <div><label>Season</label><select id="rec-season"><option selected>kharif</option><option>rabi</option><option>zaid</option></select></div>
            <div><label>Irrigated?</label><select id="rec-irr"><option value="true">Yes</option><option value="false" selected>No (Rainfed)</option></select></div>
          </div>
          <div class="row2">
            <div><label>Soil pH (optional)</label><input id="rec-ph" value="6.6" /></div>
            <div><label>Texture (optional)</label><input id="rec-tex" value="Sandy Loam" /></div>
          </div>
          <button class="btn" onclick="runRecommend()">Score &amp; Rank Crops</button>
        </div>

        <!-- SCHEMES PANEL -->
        <div class="panel hidden" id="panel-schemes">
          <h2>Government Schemes Discovery</h2>
          <label>State</label>
          <input id="sch-state" value="Andhra Pradesh" />
          <label>Keyword (optional: drip, cold chain, insurance)</label>
          <input id="sch-q" placeholder="e.g. cold chain or drip" />
          <label>Landholding (acres)</label>
          <input id="sch-acres" type="number" step="0.5" value="2.5" />
          <button class="btn" onclick="runSchemes()">Find Matching Schemes</button>
        </div>

        <!-- AI COPILOT PANEL -->
        <div class="panel hidden" id="panel-copilot">
          <h2>Groq Tool-Calling Farmer Copilot</h2>
          <div class="presets">
            <button class="preset-chip" onclick="presetAsk('I have 3 acres of Banganapalli mango in Nuzvid. Should I irrigate today and which mandi nets the most for 30 quintals?')">English Mango Query</button>
            <button class="preset-chip" onclick="presetAsk('నూజివీడులో 2 ఎకరాల మామిడి తోట ఉంది. ఈ వారం నీరు పెట్టాలా? ప్రభుత్వ పథకాలు ఏమున్నాయి?')">తెలుగు ప్రశ్న</button>
            <button class="preset-chip" onclick="presetAsk('गुंटूर में 2 एकड़ मिर्च की खेती के लिए खाद और सिंचाई सलाह बताएं।')">हिन्दी प्रश्न</button>
          </div>
          <label>Ask in English, Telugu, or Hindi</label>
          <textarea id="ask-q" rows="4" style="width:100%;padding:9px;border:1px solid var(--border);border-radius:8px;font-family:var(--sans);font-size:0.9rem;">I have 3 acres of Banganapalli mango in Nuzvid. Should I irrigate today and where should I sell 30 quintals?</textarea>
          <label>Reply Language</label>
          <select id="ask-lang"><option value="auto" selected>Auto (match farmer)</option><option>English</option><option>Telugu</option><option>Hindi</option></select>
          <button class="btn" onclick="runCopilot()">Ask RICE AI Copilot</button>
          <label style="margin-top:14px;">Or Upload Voice Clip (Groq Whisper EN/TE/HI)</label>
          <input id="voice-file" type="file" accept="audio/*" />
          <button class="btn btn-secondary" onclick="runVoiceAsk()">Transcribe Voice &amp; Ask Copilot</button>
        </div>

        <!-- WHATSAPP VILLAGE BOT SIMULATOR -->
        <div class="panel hidden" id="panel-whatsapp">
          <h2>WhatsApp Village Bot Simulator</h2>
          <p style="font-size:0.82rem;color:var(--muted);margin-top:0;">Runs the same bot logic as the WhatsApp webhooks (<code>/webhook/whatsapp/twilio</code>, <code>/webhook/whatsapp/meta</code>) without sending a message. It can act as any phone number, so it needs the admin token.</p>
          <div class="presets">
            <button class="preset-chip" onclick="presetWA('REGISTER Ravi, Nuzvid, mango, 3')">1. Register Farm</button>
            <button class="preset-chip" onclick="presetWA('STATUS')">2. Get Status</button>
            <button class="preset-chip" onclick="presetWA('WATER 12mm')">3. Log Water 12mm</button>
            <button class="preset-chip" onclick="presetWA('STATUS')">4. Re-Check Closed Loop</button>
          </div>
          <label>Admin token (RICE_API_AUTH_TOKEN; kept for this browser tab only)</label>
          <input id="admin-token" type="password" autocomplete="off" placeholder="required for the simulator" />
          <label>Simulated Farmer Phone (stored only as SHA-256 hash)</label>
          <input id="wa-phone" value="+919876543210" />
          <label>Inbound WhatsApp Message</label>
          <input id="wa-msg" value="REGISTER Ravi, Nuzvid, mango, 3" />
          <button class="btn" onclick="runWA()">Send Simulated WhatsApp Message</button>
        </div>

        <!-- CROP DOCTOR PANEL -->
        <div class="panel hidden" id="panel-doctor">
          <h2>RICE Crop Doctor (IPM Triage)</h2>
          <div class="presets">
            <button class="preset-chip" onclick="presetDoctor('mango','Nuzvid','Black sunken spots on mango fruits and dark necrotic patches on young panicles after humid morning dew')">Mango Anthracnose</button>
            <button class="preset-chip" onclick="presetDoctor('chilli','Guntur','Upward curling of young leaves with silvery sheen underneath during hot dry weather')">Chilli Thrips/Mites</button>
          </div>
          <div class="row2">
            <div><label>Crop</label><input id="doc-crop" value="mango" /></div>
            <div><label>Location</label><input id="doc-loc" value="Nuzvid" /></div>
          </div>
          <label>Observed Symptoms</label>
          <textarea id="doc-sym" rows="4" style="width:100%;padding:9px;border:1px solid var(--border);border-radius:8px;font-family:var(--sans);font-size:0.9rem;">Black sunken spots on mango fruits and dark patches on tender leaves after humid mornings</textarea>
          <label>Language</label>
          <select id="doc-lang"><option selected>English</option><option>Telugu</option><option>Hindi</option></select>
          <button class="btn" onclick="runDoctor()">Run Crop Doctor Triage</button>
        </div>

        <!-- SPRAY WINDOW & AQI PANEL -->
        <div class="panel hidden" id="panel-spray">
          <h2>Spray Window &amp; Air Quality (OpenWeather)</h2>
          <label>Village / District</label>
          <input id="spray-loc" value="Nuzvid" />
          <button class="btn" onclick="runSpray()">Check Live Spray Window &amp; AQI</button>
        </div>

        <!-- AGRIBENCH PANEL -->
        <div class="panel hidden" id="panel-bench">
          <h2>AgriBench Scientific Evaluation</h2>
          <p style="font-size:0.86rem;color:var(--muted);">Runs all 25 reproducible scientific tests across Soil Science, Fertilizer Stoichiometry, Crop Agronomy, Q10 Post-Harvest Economics, Geospatial/Schemes, and Safety/Provenance Refusals.</p>
          <button class="btn" onclick="runBench()">Execute Full AgriBench Suite (25 Cases)</button>
        </div>
      </section>

      <section class="card" id="output-panel">
        <h2>Intelligence Output</h2>
        <div id="output-body">
          <p style="color:var(--muted);">Select a module on the left and click Run. Every response includes live provenance, confidence score, and explicit limitations.</p>
        </div>
      </section>
    </div>
  </main>

  <script>
    const tabs = document.querySelectorAll('.tab-btn');
    tabs.forEach(btn => btn.addEventListener('click', () => {
      tabs.forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      document.querySelectorAll('.panel').forEach(p => p.classList.add('hidden'));
      document.getElementById('panel-' + btn.dataset.tab).classList.remove('hidden');
    }));

    function presetAdvisory(loc, crop, stage, acres, method) {
      document.getElementById('adv-loc').value = loc;
      document.getElementById('adv-crop').value = crop;
      document.getElementById('adv-stage').value = stage;
      document.getElementById('adv-acres').value = acres;
      document.getElementById('adv-method').value = method;
      runAdvisory();
    }
    function presetPH(comm, loc, qty, days, cold) {
      document.getElementById('ph-comm').value = comm;
      document.getElementById('ph-loc').value = loc;
      document.getElementById('ph-qty').value = qty;
      document.getElementById('ph-days').value = days;
      document.getElementById('ph-cold').value = String(cold);
      runPostHarvest();
    }

    // Every string in a server response is HTML-escaped once, on receipt (escDeep), so the
    // `${...}` templates below cannot inject markup from server or LLM text.
    const ESC_MAP = {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;','`':'&#96;'};
    function esc(v) { return String(v === null || v === undefined ? '' : v).replace(/[&<>"'`]/g, c => ESC_MAP[c]); }
    function escDeep(v) {
      if (typeof v === 'string') return esc(v);
      if (Array.isArray(v)) return v.map(escDeep);
      if (v && typeof v === 'object') { const o = {}; Object.keys(v).forEach(k => { o[esc(k)] = escDeep(v[k]); }); return o; }
      return v;
    }
    async function safeJson(res) { return escDeep(await res.json()); }
    function safeUrl(u) { return /^https?:[/][/]/i.test(String(u || '')) ? u : '#'; }
    function adminHeaders(extra) {
      const h = Object.assign({}, extra || {});
      const t = (document.getElementById('admin-token') || {}).value || sessionStorage.getItem('rice_admin_token') || '';
      if (t) { sessionStorage.setItem('rice_admin_token', t); h['Authorization'] = 'Bearer ' + t; }
      return h;
    }

    function setLoading(msg) {
      document.getElementById('output-body').innerHTML = `<p style="color:var(--muted);">${msg}...</p>`;
    }

    function renderProvenance(env) {
      const p = env.provenance; const c = env.confidence;
      const badgeCls = c.level === 'high' ? 'badge-high' : (c.level === 'medium' ? 'badge-medium' : 'badge-low');
      let warns = (env.warnings || []).map(w => `<div class="alert-box"><strong>Heads-up:</strong> ${w}</div>`).join('');
      let lims = (env.limitations || []).length
        ? `<p style="font-size:0.8rem;color:var(--muted);margin-top:10px;"><strong>Limitations:</strong> ${env.limitations.join(' &bull; ')}</p>`
        : '';
      return {
        top: `<div class="provenance-bar">
          <span class="badge ${badgeCls}">${c.level} (${Math.round(c.score*100)}%)</span>
          <strong>${p.source}</strong>
          <span style="color:var(--muted);">Mode: <code>${p.data_mode}</code> &middot; ${p.freshness}</span>
        </div>${warns}`,
        bottom: `${lims}<details><summary>Inspect Raw MCP JSON Envelope</summary><pre>${JSON.stringify(env, null, 2)}</pre></details>`
      };
    }

    async function runAdvisory() {
      setLoading('Fetching live weather, FAO-56 ET0, SoilGrids, NPK plan & market routing');
      const res = await fetch('/api/advisory', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          location: document.getElementById('adv-loc').value,
          crop: document.getElementById('adv-crop').value,
          area_acres: parseFloat(document.getElementById('adv-acres').value || '2'),
          growth_stage: document.getElementById('adv-stage').value,
          irrigation_method: document.getElementById('adv-method').value
        })
      });
      const env = await safeJson(res);
      if (!res.ok) { document.getElementById('output-body').innerHTML = `<div class="alert-box">${env.detail}</div>`; return; }
      const d = env.data; const prov = renderProvenance(env);
      document.getElementById('output-body').innerHTML = `
        ${prov.top}
        <div class="kpi-grid">
          <div class="kpi"><div class="label">Location</div><div class="val">${d.location.name}</div></div>
          <div class="kpi"><div class="label">Live Temp / RH</div><div class="val">${d.weather_snapshot.temperature_c}°C / ${d.weather_snapshot.relative_humidity_pct}%</div></div>
          <div class="kpi"><div class="label">Irrigation Action</div><div class="val">${d.irrigation_action}</div></div>
          <div class="kpi"><div class="label">Season NPK Est.</div><div class="val">₹${Math.round(d.fertilizer_cost_estimate_inr || 0).toLocaleString()}</div></div>
        </div>
        <h3>Prioritized Farm Actions</h3>
        <ul class="list">${d.priority_actions.map(a => `<li>${a}</li>`).join('')}</ul>
        <h3>Soil Baseline</h3>
        <p style="font-size:0.88rem;">${d.soil_summary}</p>
        <h3>Multilingual Executive Brief (English / Telugu / Hindi)</h3>
        <ul class="list">
          <li><strong>EN:</strong> ${d.localized_summary.en}</li>
          <li><strong>TE:</strong> ${d.localized_summary.te}</li>
          <li><strong>HI:</strong> ${d.localized_summary.hi}</li>
        </ul>
        ${prov.bottom}
      `;
    }

    async function runPostHarvest() {
      setLoading('Computing Q10 thermal spoilage, Haversine road freight, and mandi net realization');
      const tempVal = document.getElementById('ph-temp').value.trim();
      const res = await fetch('/api/postharvest/compare', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          commodity: document.getElementById('ph-comm').value,
          origin_location: document.getElementById('ph-loc').value,
          quantity_qtl: parseFloat(document.getElementById('ph-qty').value || '30'),
          days_since_harvest: parseFloat(document.getElementById('ph-days').value || '0.5'),
          ambient_temp_c: tempVal ? parseFloat(tempVal) : null,
          cold_chain: document.getElementById('ph-cold').value === 'true'
        })
      });
      const env = await safeJson(res);
      if (!res.ok) { document.getElementById('output-body').innerHTML = `<div class="alert-box">${env.detail}</div>`; return; }
      const d = env.data; const prov = renderProvenance(env);
      document.getElementById('output-body').innerHTML = `
        ${prov.top}
        <div class="kpi-grid">
          <div class="kpi"><div class="label">Best Net Market</div><div class="val">${d.best_market}</div></div>
          <div class="kpi"><div class="label">Gain vs Nearest</div><div class="val">+₹${Math.round(d.net_gain_vs_nearest_inr).toLocaleString()}</div></div>
          <div class="kpi"><div class="label">Origin Temp</div><div class="val">${d.ambient_temp_c}°C</div></div>
          <div class="kpi"><div class="label">Spoilage Urgency</div><div class="val">${d.spoilage_risk_level}</div></div>
        </div>
        <table>
          <thead><tr><th>Mandi</th><th>Road km</th><th>Modal ₹/qtl</th><th>Spoilage %</th><th>Transport ₹</th><th>Net Profit ₹</th><th>Net ₹/qtl</th></tr></thead>
          <tbody>
            ${d.options.map((o, idx) => `<tr class="${idx===0?'best-row':''}">
              <td>${o.market}<br><small style="color:var(--muted)">${o.state}</small></td>
              <td>${o.distance_km_road}</td>
              <td>₹${Math.round(o.modal_price_inr_per_qtl).toLocaleString()}</td>
              <td>${o.spoilage_loss_pct}%</td>
              <td>₹${Math.round(o.transport_cost_inr).toLocaleString()}</td>
              <td><strong>₹${Math.round(o.net_realization_inr).toLocaleString()}</strong></td>
              <td>₹${Math.round(o.net_inr_per_qtl).toLocaleString()}</td>
            </tr>`).join('')}
          </tbody>
        </table>
        <h3>Post-Harvest Actions</h3>
        <ul class="list">${d.post_harvest_actions.map(a => `<li>${a}</li>`).join('')}</ul>
        ${prov.bottom}
      `;
    }

    async function runSoilAndFert() {
      setLoading('Analyzing Soil Health Card under ICAR standards & balancing commercial NPK bags');
      const [cropName, acreStr] = (document.getElementById('soil-crop').value || 'mango,2').split(',');
      const n = parseFloat(document.getElementById('soil-n').value);
      const p = parseFloat(document.getElementById('soil-p').value);
      const k = parseFloat(document.getElementById('soil-k').value);
      const [sRes, fRes] = await Promise.all([
        fetch('/api/soil/analyze', {
          method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({
            location: document.getElementById('soil-loc').value || null,
            ph: parseFloat(document.getElementById('soil-ph').value),
            organic_carbon_pct: parseFloat(document.getElementById('soil-oc').value),
            nitrogen_kg_ha: n, phosphorus_kg_ha: p, potassium_kg_ha: k
          })
        }),
        fetch('/api/fertilizer', {
          method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({
            crop: (cropName || 'mango').trim(),
            area_acres: parseFloat((acreStr || '2').trim()),
            soil_n_kg_ha: n, soil_p_kg_ha: p, soil_k_kg_ha: k
          })
        })
      ]);
      const sEnv = await safeJson(sRes); const fEnv = await safeJson(fRes);
      if (!sRes.ok || !fRes.ok) { document.getElementById('output-body').innerHTML = `<div class="alert-box">${sEnv.detail || fEnv.detail}</div>`; return; }
      const prov = renderProvenance(fEnv);
      document.getElementById('output-body').innerHTML = `
        ${prov.top}
        <div class="kpi-grid">
          <div class="kpi"><div class="label">Soil Health Score</div><div class="val">${sEnv.data.overall_health_score}/100 (${sEnv.data.overall_rating})</div></div>
          <div class="kpi"><div class="label">Texture</div><div class="val">${sEnv.data.soil_texture || 'Lab Only'}</div></div>
          <div class="kpi"><div class="label">NPK Bag Cost</div><div class="val">₹${Math.round(fEnv.data.total_estimated_cost_inr).toLocaleString()}</div></div>
        </div>
        <h3>Soil Health Card Ratings</h3>
        <table>
          <thead><tr><th>Parameter</th><th>Reading</th><th>ICAR Rating</th><th>Optimal</th></tr></thead>
          <tbody>${sEnv.data.assessments.map(a => `<tr><td>${a.parameter}</td><td>${a.value} ${a.unit}</td><td><strong>${a.rating}</strong></td><td>${a.optimal_range}</td></tr>`).join('')}</tbody>
        </table>
        <h3>Commercial Fertilizer Plan (${fEnv.data.crop_name}, ${fEnv.data.area_acres} acres)</h3>
        <table>
          <thead><tr><th>Product</th><th>kg/acre</th><th>Total kg</th><th>50 kg Bags</th><th>Est. MRP ₹</th></tr></thead>
          <tbody>${fEnv.data.commercial_products.map(pr => `<tr><td>${pr.product}</td><td>${pr.kg_per_acre}</td><td>${pr.total_kg}</td><td><strong>${pr.bags_50kg}</strong></td><td>₹${Math.round(pr.estimated_cost_inr).toLocaleString()}</td></tr>`).join('')}</tbody>
        </table>
        <ul class="list">${fEnv.data.split_schedule.map(s => `<li>${s}</li>`).join('')}</ul>
        ${prov.bottom}
      `;
    }

    async function runRecommend() {
      setLoading('Scoring 20 Indian/AP crops across live weather, soil pH, texture, and water');
      const res = await fetch('/api/crops/recommend', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          location: document.getElementById('rec-loc').value,
          season: document.getElementById('rec-season').value,
          irrigation_available: document.getElementById('rec-irr').value === 'true',
          soil_ph: document.getElementById('rec-ph').value ? parseFloat(document.getElementById('rec-ph').value) : null,
          soil_texture: document.getElementById('rec-tex').value || null,
          top_k: 6
        })
      });
      const env = await safeJson(res);
      if (!res.ok) { document.getElementById('output-body').innerHTML = `<div class="alert-box">${env.detail}</div>`; return; }
      const prov = renderProvenance(env);
      document.getElementById('output-body').innerHTML = `
        ${prov.top}
        <table>
          <thead><tr><th>Crop</th><th>Score</th><th>Band</th><th>Yield (qtl/ac)</th><th>Est. Net/ac</th></tr></thead>
          <tbody>${env.data.recommendations.map((r, i) => `<tr class="${i===0?'best-row':''}">
            <td><strong>${r.crop_name}</strong><br><small style="color:var(--muted)">${r.local_names.te || ''}</small></td>
            <td><strong>${r.suitability_score}</strong></td>
            <td>${r.suitability_band}</td>
            <td>${r.expected_yield_qtl_per_acre[0]}–${r.expected_yield_qtl_per_acre[1]}</td>
            <td>₹${Math.round(r.estimated_net_profit_inr_per_acre).toLocaleString()}</td>
          </tr>`).join('')}</tbody>
        </table>
        ${prov.bottom}
      `;
    }

    async function runSchemes() {
      setLoading('Matching Central & State agricultural schemes');
      const st = encodeURIComponent(document.getElementById('sch-state').value);
      const q = encodeURIComponent(document.getElementById('sch-q').value);
      const ac = encodeURIComponent(document.getElementById('sch-acres').value);
      const res = await fetch(`/api/schemes?state=${st}&query=${q}&farmer_land_acres=${ac}`);
      const env = await safeJson(res);
      const prov = renderProvenance(env);
      document.getElementById('output-body').innerHTML = `
        ${prov.top}
        <table>
          <thead><tr><th>Scheme</th><th>Level</th><th>Category</th><th>Benefit</th></tr></thead>
          <tbody>${env.data.schemes.map(s => `<tr>
            <td><a href="${safeUrl(s.official_url)}" target="_blank" rel="noopener noreferrer"><strong>${s.name}</strong></a></td>
            <td>${s.level}</td>
            <td>${s.category}</td>
            <td>${s.benefit_summary}</td>
          </tr>`).join('')}</tbody>
        </table>
        ${prov.bottom}
      `;
    }

    async function runBench() {
      setLoading('Executing all 25 AgriBench scientific evaluation cases');
      const res = await fetch('/api/agribench/run');
      const r = await safeJson(res);
      document.getElementById('output-body').innerHTML = `
        <div class="kpi-grid">
          <div class="kpi"><div class="label">Benchmark</div><div class="val">${r.benchmark_version}</div></div>
          <div class="kpi"><div class="label">Passed</div><div class="val">${r.passed_cases} / ${r.total_cases}</div></div>
          <div class="kpi"><div class="label">Pass Rate</div><div class="val">${r.pass_rate_pct}%</div></div>
          <div class="kpi"><div class="label">Runtime</div><div class="val">${r.total_duration_ms} ms</div></div>
        </div>
        <table>
          <thead><tr><th>ID</th><th>Category</th><th>Case</th><th>Status</th><th>Evidence</th></tr></thead>
          <tbody>${r.results.map(x => `<tr>
            <td><code>${x.case_id}</code></td><td>${x.category}</td><td>${x.title}</td>
            <td><span class="badge ${x.passed ? 'badge-high':'badge-low'}">${x.passed ? 'PASS':'FAIL'}</span></td>
            <td style="font-size:0.78rem;color:var(--muted);">${x.evidence}</td>
          </tr>`).join('')}</tbody>
        </table>
      `;
    }

    function presetAsk(q) {
      document.getElementById('ask-q').value = q;
      runCopilot();
    }
    function presetDoctor(crop, loc, sym) {
      document.getElementById('doc-crop').value = crop;
      document.getElementById('doc-loc').value = loc;
      document.getElementById('doc-sym').value = sym;
      runDoctor();
    }
    async function runCopilot() {
      setLoading('Groq AI Copilot is invoking live RICE tools and synthesizing your answer');
      const res = await fetch('/api/ask', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          question: document.getElementById('ask-q').value,
          language: document.getElementById('ask-lang').value
        })
      });
      const env = await safeJson(res);
      if (!res.ok) { document.getElementById('output-body').innerHTML = `<div class="alert-box">${env.detail}</div>`; return; }
      const d = env.data; const prov = renderProvenance(env);
      const vFacts = (d.verified_facts || []).map(f => `<div class="alert-box" style="background:var(--accent-soft);border-color:#86efac;color:var(--ink);"><strong>✅ ${f.metric}:</strong> ${f.value}</div>`).join('');
      const sAlerts = (d.safety_alerts || []).map(a => `<div class="alert-box" style="background:var(--danger-soft);border-color:#fca5a5;color:var(--danger);"><strong>⚠️ ${a}</strong></div>`).join('');
      document.getElementById('output-body').innerHTML = `
        ${prov.top}${sAlerts}${vFacts}
        <div class="kpi-grid">
          <div class="kpi"><div class="label">Model</div><div class="val" style="font-size:0.9rem">${d.model_used}</div></div>
          <div class="kpi"><div class="label">Live Tools Called</div><div class="val" style="font-size:0.9rem">${(d.tools_invoked || []).join(', ') || 'None'}</div></div>
        </div>
        <div style="white-space:pre-wrap;font-size:0.94rem;line-height:1.6;padding:12px;background:var(--bg);border-radius:10px;border:1px solid var(--border);">${d.answer.replace(/</g,'&lt;')}</div>
        ${prov.bottom}
      `;
    }
    function presetWA(msg) { document.getElementById('wa-msg').value = msg; runWA(); }
    async function runWA() {
      setLoading('Processing inbound WhatsApp village farmer message');
      const res = await fetch('/api/whatsapp/simulate', {
        method: 'POST', headers: adminHeaders({'Content-Type': 'application/json'}),
        body: JSON.stringify({ phone: document.getElementById('wa-phone').value, message: document.getElementById('wa-msg').value })
      });
      const data = await safeJson(res);
      if (!res.ok) { document.getElementById('output-body').innerHTML = `<div class="alert-box">${data.detail}</div>`; return; }
      document.getElementById('output-body').innerHTML = `
        <div class="provenance-bar"><span class="badge badge-high">${data.intent}</span><strong>WhatsApp Village Engine</strong><span>Farm ID: <code>${data.farm_id || 'none'}</code></span></div>
        <div style="white-space:pre-wrap;font-size:0.95rem;line-height:1.55;padding:14px;background:#e7fce8;border:1px solid #bbf7d0;border-radius:14px;max-width:520px;">${(data.reply||'').replace(/</g,'&lt;')}</div>
        <details><summary>Inspect Webhook Payload</summary><pre>${JSON.stringify(data, null, 2)}</pre></details>
      `;
    }
    async function runVoiceAsk() {
      const f = document.getElementById('voice-file').files[0];
      if (!f) { alert('Choose an audio file first.'); return; }
      setLoading('Transcribing with Groq Whisper and running RICE Copilot');
      const fd = new FormData();
      fd.append('audio', f);
      fd.append('language', document.getElementById('ask-lang').value);
      const res = await fetch('/api/voice/ask', { method: 'POST', body: fd });
      const data = await safeJson(res);
      if (!res.ok) { document.getElementById('output-body').innerHTML = `<div class="alert-box">${data.detail}</div>`; return; }
      { const ta = document.createElement('textarea'); ta.innerHTML = data.transcript.text; document.getElementById('ask-q').value = ta.value; }
      const env = data.advisory; const d = env.data; const prov = renderProvenance(env);
      document.getElementById('output-body').innerHTML = `
        ${prov.top}
        <div class="alert-box" style="background:var(--accent-soft);border-color:#c8e7d3;color:var(--ink);"><strong>Whisper Transcript (${data.transcript.language}):</strong> ${data.transcript.text}</div>
        <div style="white-space:pre-wrap;font-size:0.94rem;line-height:1.6;padding:12px;background:var(--bg);border-radius:10px;border:1px solid var(--border);">${d.answer.replace(/</g,'&lt;')}</div>
        ${prov.bottom}
      `;
    }
    async function runDoctor() {
      setLoading('Analyzing symptoms with Groq IPM reasoning + live local microclimate');
      const res = await fetch('/api/doctor', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          crop: document.getElementById('doc-crop').value,
          location: document.getElementById('doc-loc').value || null,
          symptoms: document.getElementById('doc-sym').value,
          language: document.getElementById('doc-lang').value
        })
      });
      const env = await safeJson(res);
      if (!res.ok) { document.getElementById('output-body').innerHTML = `<div class="alert-box">${env.detail}</div>`; return; }
      const d = env.data; const prov = renderProvenance(env);
      document.getElementById('output-body').innerHTML = `
        ${prov.top}
        <p style="font-size:0.86rem;color:var(--muted);"><strong>Weather Context:</strong> ${d.weather_context || 'N/A'}</p>
        <h3>Ranked Differential Diagnoses</h3>
        ${d.differentials.map(df => `<div class="card" style="margin-bottom:10px;padding:12px;">
          <strong>${df.condition}</strong> <span class="badge ${df.likelihood==='High'?'badge-high':(df.likelihood==='Moderate'?'badge-medium':'badge-low')}">${df.likelihood}</span> <small style="color:var(--muted)">(${df.category})</small>
          <ul class="list" style="margin-top:6px;">${df.cultural_and_ipm_actions.map(a => `<li>${a}</li>`).join('')}</ul>
        </div>`).join('')}
        <h3>Immediate Field Checks</h3>
        <ul class="list">${d.immediate_field_checks.map(c => `<li>${c}</li>`).join('')}</ul>
        <div class="alert-box"><strong>Agronomist Escalation:</strong> ${d.escalation_guidance}</div>
        ${prov.bottom}
      `;
    }
    async function runSpray() {
      setLoading('Fetching live OpenWeatherMap wind, humidity, temperature & AQI');
      const loc = encodeURIComponent(document.getElementById('spray-loc').value);
      const res = await fetch(`/api/spray?location=${loc}`);
      const env = await safeJson(res);
      if (!res.ok) { document.getElementById('output-body').innerHTML = `<div class="alert-box">${env.detail}</div>`; return; }
      const d = env.data; const prov = renderProvenance(env);
      document.getElementById('output-body').innerHTML = `
        ${prov.top}
        <div class="kpi-grid">
          <div class="kpi"><div class="label">Spray Window</div><div class="val">${d.spray_suitability}</div></div>
          <div class="kpi"><div class="label">Wind / Temp</div><div class="val">${d.wind_speed_kmh} km/h · ${d.temperature_c}°C</div></div>
          <div class="kpi"><div class="label">Humidity / Pressure</div><div class="val">${d.humidity_pct}% · ${d.pressure_hpa} hPa</div></div>
          <div class="kpi"><div class="label">AQI / PM2.5</div><div class="val">${d.aqi_label || 'N/A'} (${d.pm2_5_ug_m3 ?? '-'} µg/m³)</div></div>
        </div>
        <h3>Assessment</h3>
        <ul class="list">${d.spray_reasons.map(r => `<li>${r}</li>`).join('')}</ul>
        <p style="font-size:0.86rem;color:var(--muted);">${d.best_spray_hours_note}</p>
        ${prov.bottom}
      `;
    }

    // Auto-run Nuzvid Mango pilot on first load for instant live impression
    window.addEventListener('DOMContentLoaded', () => runAdvisory());
  </script>
</body>
</html>
"""


def create_web_app() -> FastAPI:
    """Create the FastAPI application serving Studio, Offline Farmer PWA, REST API, WhatsApp Webhooks & Metrics."""
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # One HTTP client for the whole process. Building a client per request costs ~27 ms of
        # CPU (TLS context + CA bundle) even when every upstream answer comes from the cache;
        # that capped the server at ~40 farm-status requests/second (scripts/load_test.py).
        app.state.http_client = httpx.AsyncClient(timeout=get_settings().http_timeout_seconds)
        try:
            yield
        finally:
            await app.state.http_client.aclose()
            app.state.http_client = None

    app = FastAPI(
        lifespan=lifespan,
        title="RICE Open Agriculture Intelligence Platform",
        version="1.1.0",
        description=(
            "Evidence-first agricultural intelligence for smallholder farmers, FPOs, agronomists and "
            "AI agents. Pilot prototype: use under supervision. Farm routes need the farm's access "
            "token or the admin token (docs/SECURITY.md)."
        ),
    )
    app.add_middleware(ProductionOpsMiddleware)

    @app.exception_handler(httpx.HTTPError)
    async def upstream_error(_request: Request, exc: httpx.HTTPError) -> JSONResponse:
        """An upstream API (weather, LLM, speech) failed and the route did not handle it:
        answer 502 with a short reason instead of a bare 500. No URL or key is included."""
        reason = type(exc).__name__
        if isinstance(exc, httpx.HTTPStatusError):
            reason = f"HTTP {exc.response.status_code} from {exc.request.url.host}"
            try:
                upstream_message = exc.response.json().get("error", {}).get("message")
            except Exception:
                upstream_message = None
            if upstream_message:
                reason += f": {redact_secrets(str(upstream_message))[:300]}"
        return JSONResponse(status_code=502, content={"detail": f"An upstream service failed ({reason}). Please try again."})

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    async def index() -> str:
        return STUDIO_HTML

    @app.get(
        "/metrics",
        response_class=PlainTextResponse,
        dependencies=[Depends(require_admin_if_configured)],
    )
    async def prometheus_metrics() -> str:
        """Prometheus metrics. Needs the admin token when RICE_API_AUTH_TOKEN is set."""
        return METRICS.render_prometheus()

    @app.get("/health")
    async def health() -> dict[str, Any]:
        settings = get_settings()
        return {
            "status": "ok",
            "service": "rice-open-agriculture-platform",
            "version": "1.1.0",
            "live_agmarknet_configured": bool(settings.data_gov_in_api_key),
            "openweather_configured": bool(settings.openweather_api_key),
            "groq_configured": bool(settings.groq_api_key),
            "groq_model": settings.groq_model,
            "admin_token_configured": bool(settings.api_auth_token),
            "farm_access": "per-farm token or admin token",
            "rate_limit_per_min": settings.rate_limit_per_min,
            "llm_rate_limit_per_min": settings.llm_rate_limit_per_min,
            "router_plugins": list(getattr(app.state, "router_plugins", [])),
            "store_stats": get_farm_store().stats(),
        }

    @app.get("/api/weather")
    async def api_weather(
        location: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        forecast_days: int = Query(default=7, ge=1, le=14),
    ) -> dict[str, Any]:
        try:
            return (await fetch_weather(location, latitude, longitude, forecast_days)).model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/rainfall")
    async def api_rainfall(
        location: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        history_days: int = Query(default=30, ge=3, le=180),
        forecast_days: int = Query(default=7, ge=1, le=14),
    ) -> dict[str, Any]:
        try:
            return (await fetch_rainfall(location, latitude, longitude, history_days, forecast_days)).model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/soil/profile")
    async def api_soil_profile(
        location: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
    ) -> dict[str, Any]:
        try:
            return (await fetch_soil_profile(location, latitude, longitude)).model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/soil/analyze")
    async def api_soil_analyze(req: SoilAnalyzeRequest) -> dict[str, Any]:
        try:
            return (await analyze_soil(**req.model_dump())).model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/crops")
    async def api_crops(
        query: str | None = None,
        season: str | None = None,
        state: str | None = None,
        category: str | None = None,
    ) -> dict[str, Any]:
        return search_crops(query=query, season=season, state=state, category=category).model_dump(mode="json")

    @app.post("/api/crops/recommend")
    async def api_recommend(req: RecommendCropRequest) -> dict[str, Any]:
        try:
            return (await recommend_crop(**req.model_dump())).model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/fertilizer")
    async def api_fertilizer(req: FertilizerRequest) -> dict[str, Any]:
        try:
            return calculate_fertilizer(**req.model_dump()).model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/irrigation")
    async def api_irrigation(
        crop: str,
        location: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        growth_stage: str = "mid",
        area_acres: float = 1.0,
        irrigation_method: str = "drip",
    ) -> dict[str, Any]:
        try:
            return (
                await get_irrigation_advice(
                    crop=crop,
                    location=location,
                    latitude=latitude,
                    longitude=longitude,
                    growth_stage=growth_stage,
                    area_acres=area_acres,
                    irrigation_method=irrigation_method,
                )
            ).model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/mandi")
    async def api_mandi(
        commodity: str = "Mango",
        state: str | None = None,
        district: str | None = None,
        limit: int = Query(default=20, ge=1, le=100),
    ) -> dict[str, Any]:
        return (await fetch_mandi_prices(commodity=commodity, state=state, district=district, limit=limit)).model_dump(mode="json")

    @app.get("/api/commodities/compare")
    async def api_compare_commodities(
        commodities: str = Query(default="Mango,Tomato,Paddy,Chilli", description="Comma-separated list"),
        state: str | None = None,
    ) -> dict[str, Any]:
        items = [c.strip() for c in commodities.split(",") if c.strip()]
        try:
            return (await compare_commodities(commodities=items, state=state)).model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/postharvest/compare")
    async def api_postharvest(req: PostHarvestRequest) -> dict[str, Any]:
        try:
            return (await compare_markets_net_profit(**req.model_dump())).model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/profit")
    async def api_profit(req: ProfitRequest) -> dict[str, Any]:
        try:
            return calculate_farm_profit(**req.model_dump()).model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/schemes")
    async def api_schemes(
        state: str = "Andhra Pradesh",
        category: str | None = None,
        query: str | None = None,
        farmer_land_acres: float | None = None,
    ) -> dict[str, Any]:
        return find_schemes(
            state=state, category=category, query=query or None, farmer_land_acres=farmer_land_acres
        ).model_dump(mode="json")

    @app.post("/api/advisory")
    async def api_advisory(req: AdvisoryRequest, request: Request) -> dict[str, Any]:
        try:
            client = getattr(request.app.state, "http_client", None)
            return (await get_agri_advisory(**req.model_dump(), client=client)).model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/spray")
    async def api_spray(
        location: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
    ) -> dict[str, Any]:
        try:
            return (await fetch_spray_and_air_quality(location, latitude, longitude)).model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/ask")
    async def api_ask(req: AskRequest) -> dict[str, Any]:
        try:
            return (await ask_rice_agent(question=req.question, language=req.language)).model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/doctor")
    async def api_doctor(req: DoctorRequest) -> dict[str, Any]:
        try:
            return (await diagnose_crop_symptoms(**req.model_dump())).model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/voice/ask")
    async def api_voice_ask(
        audio: UploadFile = File(...),
        language: str = Form("auto"),
    ) -> dict[str, Any]:
        """Voice question: Whisper transcript, then the copilot.

        `language` is an ISO code (`te`, `hi`, `en`), a language name, or `auto`.
        Whisper receives the ISO code; the copilot is told the language name.
        """
        try:
            raw_bytes = await audio.read(MAX_VOICE_UPLOAD_BYTES + 1)
            if len(raw_bytes) > MAX_VOICE_UPLOAD_BYTES:
                raise HTTPException(status_code=413, detail="Audio clip is too large (limit 10 MB).")
            code = whisper_language_code(language)
            transcript = await transcribe_farmer_voice(
                audio_bytes=raw_bytes,
                filename=audio.filename or "voice.webm",
                language=code,
            )
            if not transcript["text"]:
                raise HTTPException(status_code=422, detail="No speech was recognised in the audio clip.")
            advisory_env = await ask_rice_agent(
                question=transcript["text"],
                language=LANGUAGE_NAMES.get(code, "auto") if code else "auto",
            )
            return {
                "transcript": transcript,
                "advisory": advisory_env.model_dump(mode="json"),
            }
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/agribench/run")
    async def api_agribench(category: str | None = None) -> dict[str, Any]:
        report = await run_benchmark(category_filter=category)
        return report.model_dump(mode="json")

    @app.get("/api/agribench/leaderboard")
    async def api_agribench_leaderboard() -> dict[str, Any]:
        lb_path = Path(__file__).resolve().parents[2] / "benchmarks" / "leaderboard.json"
        if not lb_path.exists():
            raise HTTPException(status_code=404, detail="leaderboard.json not found")
        return json.loads(lb_path.read_text(encoding="utf-8"))

    @app.get("/.well-known/mcp.json")
    async def api_well_known_mcp() -> dict[str, Any]:
        manifest_path = Path(__file__).resolve().parents[2] / "server.json"
        if not manifest_path.exists():
            raise HTTPException(status_code=404, detail="server.json not found")
        return json.loads(manifest_path.read_text(encoding="utf-8"))

    # Drop-in route modules (rice_mcp/routers/*.py) and entry-point plugins. Fails loudly.
    app.state.router_plugins = include_router_plugins(app)
    return app


app = create_web_app()


def main() -> None:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Run the RICE Farm Intelligence Web Studio & REST API.")
    parser.add_argument("--host", default=settings.web_host)
    parser.add_argument("--port", type=int, default=settings.web_port)
    args = parser.parse_args()
    # proxy_headers=False: X-Forwarded-For is handled in rice_mcp.ops.client_ip, and only for the
    # number of proxies named by RICE_TRUSTED_PROXY_COUNT.
    uvicorn.run("rice_mcp.web:app", host=args.host, port=args.port, reload=False, proxy_headers=False)


if __name__ == "__main__":
    main()
