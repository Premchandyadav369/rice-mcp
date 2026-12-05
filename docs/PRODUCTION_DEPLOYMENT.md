# Deployment notes (pilot only)

> RICE is a pilot prototype. It has not been deployed in India, not been field-validated, and its
> WhatsApp code has only run against mocks. These notes describe how to run it for a **supervised
> pilot**. They are not a production guide. Read [SECURITY.md](SECURITY.md) first.

## 1. Server

Use a server in India: `api.data.gov.in` (live AGMARKNET mandi prices) refused connections from the
development sandbox outside India, so the live price path has never been run. Until it works,
`get_mandi_prices` returns illustrative placeholder prices and says so.

## 2. Environment (`.env`)

See `.env.example` for every setting. The minimum for a pilot:

```bash
DATA_GOV_IN_API_KEY=<key>          # live mandi prices (India only)
OPENWEATHER_API_KEY=<key>          # optional second weather source and air quality
GROQ_API_KEY=<key>                 # AI answers and voice
RICE_API_AUTH_TOKEN=<long random>  # admin token; without it admin routes are refused
RICE_DATA_DIR=/var/lib/rice
RICE_PUBLIC_BASE_URL=https://rice.example.org   # needed for Twilio signature checks behind a proxy
```

Use new keys: rotate any key that was used in development.

## 3. Run

```bash
docker compose up --build -d
curl http://localhost:8080/health
```

- Web app on port 8080: studio `/`, farmer page `/farmer`, API docs `/docs`, `/metrics`.
- MCP over HTTP on `127.0.0.1:8000`. It has **no login**: keep it private or put an authenticating
  proxy in front of it.
- Put the web app behind an HTTPS reverse proxy (Caddy or Nginx) and set `RICE_TRUSTED_PROXY_COUNT`.
- Farms are in SQLite under `RICE_DATA_DIR`. Back that directory up; there is no built-in backup.

Capacity: one load test on the development machine with 2,000 farms gave about 225 requests/second
at 10 concurrent clients with no errors. That is one measurement, not a capacity guarantee.

## 4. WhatsApp (mock-tested only)

Webhooks: `POST /webhook/whatsapp/twilio` and `/webhook/whatsapp/meta`. Signatures are verified
(`TWILIO_AUTH_TOKEN`, `META_APP_SECRET`); with no secret set, every request is refused. None of this
has been connected to a real WhatsApp number. Test it end to end before any farmer uses it.

## 5. Before any farmer uses it

1. On the India server, check that mandi prices come back with `data_mode: "live_api"`, and run
   `scripts/sync_mandi_prices.py` (see [MARKETS.md](MARKETS.md)).
2. Have an agronomist (KVK or ANGRAU) audit the crop tables, fertilizer doses, pest rules and
   spoilage rates. See [DATA_VERIFICATION.md](DATA_VERIFICATION.md) for what is unverified.
3. Run a supervised pilot with a small group of farmers, with a person reviewing the advice.
