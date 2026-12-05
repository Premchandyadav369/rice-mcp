# Extending RICE

You can add REST routes and MCP tools **without editing `web.py` or `server.py`**. Drop a module in
a folder, or ship a separate package that declares an entry point. Discovery lives in
`src/rice_mcp/plugins.py`.

| You want to add | Put it here | It must expose |
| --- | --- | --- |
| REST routes | `src/rice_mcp/routers/<name>.py` | `router` — a FastAPI `APIRouter` |
| MCP tools / resources / prompts | `src/rice_mcp/mcp_tools/<name>.py` | `register(mcp)` — a function |
| Either, from your own package | entry point in group `rice_mcp.plugins` | `router` and/or `register(mcp)` |

Rules that apply to all three:

- **Broken plugins stop the server.** If a module fails to import, has no hook (for example a typo
  such as `routr`), has a `router` of the wrong type, raises inside `register(mcp)`, or defines a
  route (same method and path) that already exists, startup fails with `PluginLoadError` naming the
  module. Nothing is skipped quietly.
- Modules whose file name starts with `_` are ignored. Use that for shared helpers.
- Modules load in alphabetical order, in-tree folders first, then entry points.
- MCP tool names are a public contract. Set them explicitly: `@mcp.tool(name="my_tool")`.
  FastMCP only logs a warning when two tools share a name and keeps the first, so pick a unique name.
- `RICE_LOAD_ENTRY_POINT_PLUGINS=0` turns entry-point plugins off (in-tree folders still load).

## Example: one plugin with a route and a tool

<!-- example:plugin -->
```python
"""Example RICE plugin: a REST route and an MCP tool that wrap one SDK function."""
from typing import Any

from fastapi import APIRouter, HTTPException

from agridatakit import calculate_fertilizer
from rice_mcp.envelopes import error_envelope

router = APIRouter(tags=["example"])

@router.get("/api/example/fertilizer")
async def example_fertilizer(crop: str, area_acres: float = 1.0) -> dict[str, Any]:
    try:
        return calculate_fertilizer(crop=crop, area_acres=area_acres).model_dump(mode="json")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

def register(mcp) -> None:
    @mcp.tool(name="example_fertilizer")
    def example_fertilizer_tool(crop: str, area_acres: float = 1.0) -> dict[str, Any]:
        """Fertilizer plan for a crop and area (example plugin tool)."""
        try:
            return calculate_fertilizer(crop=crop, area_acres=area_acres).model_dump(mode="json")
        except Exception as exc:
            return error_envelope("example_fertilizer", exc)
```

This exact block is run by `tests/test_foundation_plugins.py::test_extending_md_example_works`.

- **In-tree:** put the `router` half in `src/rice_mcp/routers/example.py` and the `register` half in
  `src/rice_mcp/mcp_tools/example.py`. (A file in `routers/` is only asked for `router`; a file in
  `mcp_tools/` only for `register`.)
- **As your own package:** keep it as one module and declare it in your `pyproject.toml`:

  ```toml
  [project.entry-points."rice_mcp.plugins"]
  example = "my_rice_plugin.example"
  ```

  After `pip install my-rice-plugin` in the same environment, `rice-web` serves the route and
  `rice-mcp` lists the tool.

## Add a REST router

1. Create `src/rice_mcp/routers/<name>.py` with `router = APIRouter(tags=["<name>"])`.
2. Use full paths (`/api/<area>/...`); no prefix is added for you.
3. Return a `ToolEnvelope` dumped with `.model_dump(mode="json")` so callers get `data`,
   `provenance`, `confidence`, `limitations` and `warnings`. Turn `ValueError` into HTTP 400.
4. Routes that read or change a farmer's record or act for a phone number must use the guards in
   `rice_mcp.security` (see `docs/SECURITY.md`):
   `dependencies=[Depends(require_farm_access)]` for `/api/farms/{farm_id}/...` routes,
   `Depends(require_admin)` for operator routes. Do not add an open route to farmer data.
   A route that spends LLM money must be added to `LLM_PATHS` in `rice_mcp/ops.py`
   (the one place a plugin author has to touch outside the plugin; say so in your PR).
5. Upstream calls: pass `client=getattr(request.app.state, "http_client", None)` to SDK functions
   that accept `client`. Creating an `httpx.AsyncClient` per request costs about 27 ms of CPU.
6. Add a test under `tests/` using the `make_client` fixture (`tests/conftest.py`).

## Add an MCP tool

1. Create `src/rice_mcp/mcp_tools/<name>.py` with `def register(mcp): ...`.
2. Inside it, decorate functions with `@mcp.tool(name="...")`. The docstring is what the model
   reads, so say what the tool returns and when its numbers are not live.
3. Catch exceptions and return `error_envelope(tool_name, exc)` (from `rice_mcp.envelopes`) so an
   agent gets a structured error, not a traceback.
4. If the tool reads or writes farmer records, check the server context first, as
   `mcp_tools/farm_twin.py` does:

   ```python
   from rice_mcp.plugins import get_mcp_context

   def register(mcp):
       if not get_mcp_context(mcp).farmer_data_tools_enabled:
           return  # HTTP transport without RICE_MCP_HTTP_FARM_TOOLS=1
       ...
   ```

5. `mcp.resource(...)` and `mcp.prompt()` work the same way inside `register`.

## Add a data connector

Connectors live in `src/agridatakit/connectors/` (see `nasa_power.py` for a small one). They are
plain async functions; they are not auto-discovered, because tools call them directly.

1. One module per upstream. Keep the base URL in a module constant so tests can mock it with `respx`.
2. Accept `client: httpx.AsyncClient | None = None` and close the client only if you created it.
   Use `get_settings().http_timeout_seconds`.
3. Put API keys in headers when the upstream allows it. If the key must go in the query string,
   logs are only safe for the parameter names matched by `_SECRET_QUERY_RE` in
   `agridatakit/config.py` (`appid`, `api-key`, `key`, `token`, ...); add yours there.
   Never put `str(exc)` of an httpx error into an envelope without `redact_secrets()`:
   `httpx.HTTPStatusError` messages contain the full request URL.
4. Read keys from `agridatakit.config.get_settings()` (add a field with an env alias), add the
   field name to `SECRET_FIELDS` in the same file so its value is scrubbed from logs and
   responses, and add the variable, empty, to `.env.example`.
5. Return a `ToolEnvelope` with honest `Provenance`: `data_mode` must say whether the value is
   live, cached, curated or a fallback, and `limitations` must say what the data cannot tell.
   When the upstream is down, either raise or return a fallback that is clearly marked as one.
6. Tests: mock every request (`respx`). The offline suite fails on any real network call.
   Add a `@pytest.mark.live` test for the real endpoint and run it once before you claim it works.
7. Expose it through a router and/or an MCP tool module as above.

## Add a crop

Crops are records in `src/agridatakit/datasets/crops.py` (`CROP_PROFILES`, schema `CropProfile`
in `schemas.py`). Fertilizer, irrigation, profit, recommendation and the farm twin all read that
record, so one entry enables the crop everywhere; `find_crop()` resolves names and aliases.

1. Add a `CropProfile(...)` with every field. The numbers drive money decisions
   (`recommended_npk_kg_per_ha`, `kc_stages`, `typical_cost_inr_per_acre`,
   `reference_price_inr_per_qtl`, `spoilage_rate_pct_per_day_30c`).
2. **Source every number.** Cite the document (ICAR/ANGRAU package of practices, FAO-56 table,
   CACP report) with URL and date fetched. Do not write values from memory and do not mark a
   record verified unless you fetched the source and it matches. A value you cannot source stays
   out or is marked unverified, and the tool output must say so in `limitations`.
3. Add local names (`te`, `hi`) and aliases so farmers' spellings resolve.
4. If the crop is sold in mandis, add reference prices in `datasets/mandis.py` under the same rule.
5. Add the crop to the farmer page's crop list in `src/rice_mcp/farmer_pwa.py`.
6. Add a test: `find_crop("<name>")`, a fertilizer calculation, and an irrigation call for it.

The dataset layout is being reworked in a parallel workstream (provenance per value); check
`docs/DATA_SOURCES_AND_LICENSING.md` and the module docstrings for the current format before you add
a record.
