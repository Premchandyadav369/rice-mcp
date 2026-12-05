# Deploying RICE v1.0 for Village Smallholder Farmers (India Production Guide)

This guide covers deploying RICE v1.0 on an **India-region server** (recommended: AWS `ap-south-1` Mumbai, AWS `ap-south-2` Hyderabad, GCP `asia-south1`, or DigitalOcean `blr1`) so `api.data.gov.in` AGMARKNET streams live daily mandi auctions with low latency to Andhra Pradesh & pan-India villages.

---

## 1. Environment Variables (`.env`)

```bash
# Required for live Indian mandi prices, dual weather/AQI, and EN/TE/HI AI + Voice
DATA_GOV_IN_API_KEY=<your-rotated-key>
OPENWEATHER_API_KEY=<your-rotated-key>
GROQ_API_KEY=<your-rotated-key>

# Production security & scaling
RICE_DATA_DIR=/var/lib/rice
RICE_API_AUTH_TOKEN=<strong-random-32-byte-token>
RICE_RATE_LIMIT_PER_MIN=120
WHATSAPP_VERIFY_TOKEN=<your-meta-webhook-secret>
RICE_CACHE_TTL_SECONDS=900
```

> **Why SQLite WAL + Shared Mandal Caching Scales to Thousands of Farmers:**  
> 5,000 farmers in Eluru / Nuzvid share the same 10 km Open-Meteo / OpenWeather / SoilGrids grid cells. With `RICE_CACHE_TTL_SECONDS=900` persisted in `data/rice_cache.db`, 95%+ of upstream API requests hit the local cache (<2 ms latency), staying well inside free/low-cost API tiers while supporting hundreds of concurrent village queries per minute.

---

## 2. One-Command Docker Production Launch

```bash
docker compose up -d --build
```

Expose behind **Caddy** or **Nginx** with automatic Let's Encrypt HTTPS:

```caddyfile
agri.yourdomain.in {
    reverse_proxy localhost:8080
}
mcp.yourdomain.in {
    reverse_proxy localhost:8000
}
```

- **Village Farmer Offline PWA:** `https://agri.yourdomain.in/farmer` (installable on Android Chrome via "Add to Home Screen")
- **Agronomist / FPO Studio & OpenAPI:** `https://agri.yourdomain.in/` and `/docs`
- **Prometheus Metrics:** `https://agri.yourdomain.in/metrics`
- **Remote MCP Agents (Streamable HTTP):** `https://mcp.yourdomain.in/mcp`

---

## 3. Connect WhatsApp Business (Twilio or Meta Cloud API)

### Option A — Twilio WhatsApp Sandbox / Production
Set your Twilio WhatsApp Inbound Webhook URL to:
`POST https://agri.yourdomain.in/webhook/whatsapp/twilio`

### Option B — Meta WhatsApp Cloud API
Set Callback URL to `https://agri.yourdomain.in/webhook/whatsapp/meta` and Verify Token to `WHATSAPP_VERIFY_TOKEN`.

Farmers can immediately text:
- `HI` / `నమస్కారం` / `नमस्ते`
- `REGISTER Ravi, Nuzvid, mango, 3`
- `STATUS` (live weather + closed-loop irrigation liters + spray window + best net mandi)
- `WATER 12mm` (logs actual irrigation; automatically subtracted from next 48h water recommendation)
- Any free-form Telugu, Hindi, or English farming question (answered with deterministic Verified Fact Cards & CIBRC banned-pesticide safety alerts).

---

## 4. Field-Validation Checklist Before Broad Rural Rollout

1. **Agronomist Sign-Off:** Partner with local **KVK (Krishi Vigyan Kendra)** or **ANGRAU** scientists to audit crop NPK/Kc tables and district mango spoilage rates on 20–50 pilot orchards.
2. **Live AGMARKNET Smoke Test:** From your India VPS, run `uv run rice-cli mandi --commodity Mango --state "Andhra Pradesh"` and confirm `data_mode: "live_api"`.
3. **Key Rotation & Backups:** Rotate API keys before go-live and schedule hourly SQLite WAL backups of `/var/lib/rice/rice_farms.db`.
