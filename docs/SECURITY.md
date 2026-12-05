# RICE security model

RICE is a pilot prototype. This page says who can do what, which checks exist, and what is
**not** protected yet. Read it before you put a server on the internet.

## Who can do what (REST)

| Route | Who |
| --- | --- |
| Agronomy read routes (`/api/weather`, `/api/crops`, `/api/fertilizer`, `/api/mandi`, ...) | anyone (rate limited) |
| `POST /api/ask`, `/api/doctor`, `/api/voice/ask` (spend LLM money) | anyone, with a stricter rate limit |
| `POST /api/farms` (create) | anyone, unless `RICE_OPEN_FARM_REGISTRATION=0` (then admin) |
| `POST /api/farms` with an existing `farm_id` (update) | that farm's token, or admin |
| `GET /api/farms/{id}/status`, `/export`, `POST /api/farms/{id}/events`, `DELETE /api/farms/{id}` | that farm's token, or admin |
| `POST /api/markets/loads`, `POST /api/markets/loads/{id}/cancel` (shared truck loads) | any farm's token, or admin |
| `GET /api/farms` (list all farms) | admin only; **refused (403) if no admin token is configured** |
| `POST /api/farms/{id}/token` (issue a new farm token) | admin only |
| `POST /api/whatsapp/simulate` (acts as any phone number) | admin only |
| `GET /metrics` | open if no admin token is configured, admin once one is |
| `GET /health`, `/`, `/farmer`, `/manifest.json`, `/sw.js`, `/icons/*` | anyone |

- **Admin token:** `RICE_API_AUTH_TOKEN`, sent as `Authorization: Bearer <token>`. Use a long random
  value (`python -c "import secrets; print(secrets.token_urlsafe(32))"`).
- **Farm token:** creating a farm returns `access_token` **once**
  (`secrets.token_urlsafe(32)`). Only its SHA-256 is stored (`farms.access_token_hash`); the server
  cannot show it again. Send it as `Authorization: Bearer <token>`.
- A wrong token and an unknown farm ID give the same `401`, so farm IDs cannot be probed.
  Callers cannot choose the ID of a new farm.
- A phone number can be linked to a farm only by an admin or by registering from that phone over
  WhatsApp. The REST API cannot check who owns a number, and a farm linked to someone else's
  number would change what that person sees in WhatsApp.
- Code: `src/rice_mcp/security.py` (`require_admin`, `require_farm_access`,
  `require_admin_if_configured`). New routes that touch farmer records must use them.

### Farms created before tokens existed

The `access_token_hash` column is added to existing databases on first start. Old farms have no
token: only the admin token reaches them until an admin calls `POST /api/farms/{id}/token`.

### Lost token

The farmer page keeps the token in the phone's `localStorage`. If the phone is reset or the
browser data is cleared, the token is gone. The page then says so and offers to register again;
it does not silently create a duplicate. To restore access, an admin calls
`POST /api/farms/{id}/token` and gives the farmer the returned `relink_url`
(`/farmer#farm=<id>&token=<token>`). The token is in the URL fragment, which browsers do not send
to the server; the page stores it and removes it from the address bar. Treat that link like a
password: anyone who opens it gets the farm.

## MCP server

| Transport | Farm tools (`register_farm`, `log_farm_event`, `get_farm_twin_status`) |
| --- | --- |
| `stdio` (local operator: Claude Desktop, Cursor) | available |
| `streamable-http`, `sse` | **not registered**, unless `RICE_MCP_HTTP_FARM_TOOLS=1` |

The MCP HTTP endpoint has **no login of its own**. Anyone who can reach the port can call every
registered tool, including `ask_rice_agent` and `diagnose_crop_symptoms`, which spend LLM money.
Keep it on localhost or a private network (the bundled `docker-compose.yml` publishes it on
`127.0.0.1` only), or put an authenticating reverse proxy in front of it. Set
`RICE_MCP_HTTP_FARM_TOOLS=1` only behind such a proxy: with it, any caller can read and change
any farm by ID.

## WhatsApp webhooks

- **Twilio** (`POST /webhook/whatsapp/twilio`): `X-Twilio-Signature` is verified with
  `TWILIO_AUTH_TOKEN` (HMAC-SHA1 over the full URL plus the sorted POST parameters, base64).
  Twilio signs the public URL, so behind a proxy set `RICE_PUBLIC_BASE_URL`
  (for example `https://rice.example.org`).
- **Meta** (`POST /webhook/whatsapp/meta`): `X-Hub-Signature-256` is verified with
  `META_APP_SECRET` over the raw body. `GET` verification needs `WHATSAPP_VERIFY_TOKEN`
  (there is no default any more).
- With no secret configured a webhook **refuses every request**. `RICE_WHATSAPP_ALLOW_UNSIGNED=1`
  turns the check off for local development; never set it on a reachable server, because the
  sender's phone number is the identity and anyone could then act as any farmer.
- Repeated message IDs (provider retries) are ignored. The memory of seen IDs is per process and
  is lost on restart.
- Meta replies are sent with the Graph API (`META_WHATSAPP_TOKEN`, `META_PHONE_NUMBER_ID`) from a
  background task. Twilio replies are returned inline if ready within
  `RICE_WHATSAPP_REPLY_TIMEOUT_SECONDS` (default 10); otherwise they are sent later through the
  Twilio REST API when `TWILIO_ACCOUNT_SID` is set, or the farmer gets a clear "took too long"
  message.
- Free-text questions (LLM) are limited per sender (`RICE_LLM_RATE_LIMIT_PER_MIN`).

**Status: mock-tested only.** The signature code is tested against hand-computed HMACs and the
send paths against mocked HTTP. None of it has been run against real Twilio or Meta.

## Secrets in logs and responses

- OpenWeather and data.gov.in take the API key as a URL query parameter, and `httpx` logs full
  URLs at INFO. Every log record in the process is passed through a redactor
  (`agridatakit.config.redact_secrets`, installed by `get_settings()`): `appid=`, `api-key=`,
  `key=`, `token=`... query values, `Bearer ...` tokens and the exact values of configured secrets
  are replaced by `REDACTED`. This covers the web app, the MCP server, both CLIs and SDK use.
- Upstream errors can carry the request URL. Configured secret values are also scrubbed from REST
  response bodies (`rice_mcp.ops`) and MCP tool results (`rice_mcp.envelopes.scrub_secrets`).
- Not covered: tool results that the copilot sends to the LLM provider inside
  `agridatakit.connectors.groq_ai` (they are built before these scrubbers run), and anything a
  connector writes somewhere other than logs or responses.
- `.env` is not copied into the Docker image (`.dockerignore`, and the image reads no env file);
  pass keys at run time.

## Rate limits

- General limit per client address: `RICE_RATE_LIMIT_PER_MIN` (default 120).
- LLM endpoints (`/api/ask`, `/api/doctor`, `/api/voice/ask`) share a stricter limit:
  `RICE_LLM_RATE_LIMIT_PER_MIN` (default 10).
- `X-Forwarded-For` is ignored unless `RICE_TRUSTED_PROXY_COUNT` says how many of **your** proxies
  append to it (default 0 = use the socket address). With N proxies the client is the Nth entry
  from the right. Behind a proxy with the default 0, all users share one limit (the proxy's
  address); with a number that is too high, callers can forge their address.
- Limits are in memory, per process. With several worker processes each has its own counters.

## Farmer page

- All server and LLM text is HTML-escaped before it is placed in the page (`esc()` in the farmer
  page, `escDeep()` on every response in the studio page).
- The service worker caches only the page shell and icons, never `/api/` responses. The last farm
  plan is kept in `localStorage` on the phone so it can be shown offline; anyone holding the
  unlocked phone can read it, and the farm token with it.

## Known gaps (not done)

- No login for the public agronomy and LLM routes beyond rate limits; a determined caller with
  many addresses can still spend the LLM budget. Set provider-side spending limits.
- No login on the MCP HTTP endpoint (see above).
- Farm tokens do not expire and there is one per farm (no per-device tokens, no revocation list;
  re-issuing replaces the token).
- SQLite files are not encrypted at rest. Farmer names, villages and coordinates are stored in
  plain text; phone numbers only as a truncated SHA-256 (which can be brute-forced for a known
  number range, so treat the database as personal data).
- No audit trail of who read which farm. No CSRF concern for token-in-header calls, but no
  Content-Security-Policy header is set either.
- No TLS in the app: terminate HTTPS in a reverse proxy.

## Reporting a problem

Open a private issue with the maintainers before publishing details of a vulnerability.
