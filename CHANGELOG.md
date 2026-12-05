# Changelog

## 1.1.0 — 2026-12-05

Status: pilot prototype. Not field-validated. Not for unsupervised use by farmers.

- **Honest docs:** README and deployment notes rewritten; the "production-grade" and "ready for
  thousands of farmers" claims of 1.0.0 are withdrawn. The README lists what was run live, what was
  only mock-tested, and what is unverified.
- **Security:** per-farm access tokens and an admin token on farm routes; WhatsApp webhook
  signatures verified; API keys scrubbed from tool output, including what is sent to the LLM;
  shared-load posting and cancelling need a farm or admin token (`docs/SECURITY.md`).
- **Data:** every curated field group checked or labelled unverified; the bundled mandi prices are
  labelled illustrative placeholders (`docs/DATA_VERIFICATION.md`).
- **Markets:** stored price history and trends, sell-or-hold, OSRM road routing, pack-house and
  cold-storage directory, load sharing (`docs/MARKETS.md`). The AGMARKNET sync is mock-tested only.
- **Agronomy:** FAO-56 soil-water balance, yield loss from water stress, crop calendar, pest-risk
  rules, orchard fertilizer, Sentinel-2 NDVI (`docs/AGRONOMY_METHODS.md`).
- **Copilot:** answers farming questions only; refuses medical, legal and political questions.
- **Ops:** Docker image, plugin routers and MCP tool modules (`docs/EXTENDING.md`); the AGMARKNET
  connector fails fast and remembers a failure for 10 minutes.

## 1.0.0

First tagged version. Its README overstated readiness; see 1.1.0.
