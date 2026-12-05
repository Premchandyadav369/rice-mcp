"""Plugin structure: drop-in routers and MCP tool modules, entry points, loud failure."""

from __future__ import annotations

import importlib
import sys
import textwrap
from importlib.metadata import EntryPoint
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import rice_mcp.plugins as plugins
from rice_mcp.plugins import PluginLoadError
from rice_mcp.server import create_mcp_server
from rice_mcp.web import create_web_app

GOOD_ROUTER = """
from fastapi import APIRouter
router = APIRouter()

@router.get("/api/demo/ping")
async def ping():
    return {"pong": True}
"""

GOOD_TOOL = """
def register(mcp):
    @mcp.tool(name="demo_echo")
    def demo_echo(text: str) -> dict:
        '''Echo text back.'''
        return {"echo": text}
"""


@pytest.fixture()
def make_package(tmp_path, monkeypatch):
    """Create a throw-away importable package from {module_name: source}."""
    created: list[str] = []

    def _make(name: str, modules: dict[str, str]) -> str:
        pkg_dir: Path = tmp_path / name
        pkg_dir.mkdir()
        (pkg_dir / "__init__.py").write_text("")
        for mod, src in modules.items():
            (pkg_dir / f"{mod}.py").write_text(textwrap.dedent(src))
        created.append(name)
        return name

    monkeypatch.syspath_prepend(str(tmp_path))
    importlib.invalidate_caches()
    yield _make
    for name in created:
        for key in [k for k in sys.modules if k == name or k.startswith(name + ".")]:
            del sys.modules[key]


@pytest.fixture()
def no_entry_points(monkeypatch):
    monkeypatch.setattr(plugins, "entry_points", lambda group: [])


def test_in_tree_router_and_tool_modules_are_loaded():
    app = create_web_app()
    assert "rice_mcp.routers.farms" in app.state.router_plugins
    assert ("GET", "/api/farms/{farm_id}/status") in plugins.route_keys(app.routes)
    assert ("GET", "/health") in plugins.route_keys(app.routes)


def test_drop_in_router_is_served_without_touching_web_py(make_package, monkeypatch, no_entry_points):
    pkg = make_package("demo_routers_ok", {"ping": GOOD_ROUTER, "_helper": "raise RuntimeError('never imported')"})
    monkeypatch.setattr(plugins, "ROUTERS_PACKAGE", pkg)
    app = FastAPI()
    assert plugins.include_router_plugins(app) == [f"{pkg}.ping"]
    assert TestClient(app).get("/api/demo/ping").json() == {"pong": True}


def test_broken_router_module_fails_loudly(make_package, monkeypatch, no_entry_points):
    pkg = make_package("demo_routers_broken", {"ok": GOOD_ROUTER, "zz_bad": "import not_a_real_module_xyz"})
    monkeypatch.setattr(plugins, "ROUTERS_PACKAGE", pkg)
    with pytest.raises(PluginLoadError, match="zz_bad"):
        plugins.include_router_plugins(FastAPI())


def test_router_module_without_router_fails_loudly(make_package, monkeypatch, no_entry_points):
    pkg = make_package("demo_routers_norouter", {"typo": "routr = 1"})
    monkeypatch.setattr(plugins, "ROUTERS_PACKAGE", pkg)
    with pytest.raises(PluginLoadError, match="has no `router`"):
        plugins.include_router_plugins(FastAPI())


def test_router_of_wrong_type_and_duplicate_route_fail_loudly(make_package, monkeypatch, no_entry_points):
    pkg = make_package("demo_routers_wrongtype", {"bad": "router = object()"})
    monkeypatch.setattr(plugins, "ROUTERS_PACKAGE", pkg)
    with pytest.raises(PluginLoadError, match="APIRouter"):
        plugins.include_router_plugins(FastAPI())

    pkg2 = make_package("demo_routers_dupe", {"a": GOOD_ROUTER, "b": GOOD_ROUTER})
    monkeypatch.setattr(plugins, "ROUTERS_PACKAGE", pkg2)
    with pytest.raises(PluginLoadError, match="already exist"):
        plugins.include_router_plugins(FastAPI())


async def test_drop_in_mcp_tool_is_registered(make_package, monkeypatch, no_entry_points):
    pkg = make_package("demo_tools_ok", {"echo": GOOD_TOOL})
    monkeypatch.setattr(plugins, "MCP_TOOLS_PACKAGE", pkg)
    server = create_mcp_server()
    names = {t.name for t in await server.list_tools()}
    assert "demo_echo" in names
    assert "get_weather" in names


def test_broken_mcp_tool_module_fails_loudly(make_package, monkeypatch, no_entry_points):
    pkg = make_package("demo_tools_broken", {"boom": "def register(mcp):\n    raise ValueError('boom')"})
    monkeypatch.setattr(plugins, "MCP_TOOLS_PACKAGE", pkg)
    with pytest.raises(PluginLoadError, match="boom"):
        create_mcp_server()

    pkg2 = make_package("demo_tools_noreg", {"typo": "def regster(mcp): pass"})
    monkeypatch.setattr(plugins, "MCP_TOOLS_PACKAGE", pkg2)
    with pytest.raises(PluginLoadError, match="register"):
        create_mcp_server()


async def test_entry_point_plugin_adds_route_and_tool(make_package, monkeypatch):
    pkg = make_package("thirdparty_rice_plugin", {"plugin": GOOD_ROUTER + GOOD_TOOL})
    eps = [EntryPoint(name="demo", value=f"{pkg}.plugin", group=plugins.ENTRY_POINT_GROUP)]
    monkeypatch.setattr(plugins, "entry_points", lambda group: eps if group == "rice_mcp.plugins" else [])

    app = create_web_app()
    assert TestClient(app).get("/api/demo/ping").json() == {"pong": True}
    names = {t.name for t in await create_mcp_server().list_tools()}
    assert "demo_echo" in names


def test_broken_entry_point_plugin_fails_loudly(make_package, monkeypatch):
    eps = [EntryPoint(name="ghost", value="no_such_pkg_abc.plugin", group=plugins.ENTRY_POINT_GROUP)]
    monkeypatch.setattr(plugins, "entry_points", lambda group: eps)
    with pytest.raises(PluginLoadError, match="ghost"):
        create_web_app()
    with pytest.raises(PluginLoadError, match="ghost"):
        create_mcp_server()

    pkg = make_package("thirdparty_empty_plugin", {"plugin": "x = 1"})
    eps[:] = [EntryPoint(name="empty", value=f"{pkg}.plugin", group=plugins.ENTRY_POINT_GROUP)]
    with pytest.raises(PluginLoadError, match="neither"):
        create_web_app()


def test_entry_point_plugins_can_be_switched_off(monkeypatch):
    from agridatakit.config import get_settings

    eps = [EntryPoint(name="ghost", value="no_such_pkg_abc.plugin", group=plugins.ENTRY_POINT_GROUP)]
    monkeypatch.setattr(plugins, "entry_points", lambda group: eps)
    monkeypatch.setenv("RICE_LOAD_ENTRY_POINT_PLUGINS", "0")
    get_settings.cache_clear()
    try:
        create_web_app()  # does not raise
    finally:
        get_settings.cache_clear()


async def test_tool_names_unchanged_and_no_private_rename_hack():
    names = [t.name for t in await create_mcp_server().list_tools()]
    assert len(names) == len(set(names))
    # the 20 original names must all still be there (other workstreams may add more)
    assert {
        "get_weather", "get_rainfall", "get_soil_profile", "analyze_soil", "search_crops",
        "recommend_crop", "calculate_fertilizer", "get_irrigation_advice", "get_mandi_prices",
        "compare_commodities", "compare_markets_net_profit", "calculate_farm_profit",
        "find_schemes", "get_agri_advisory", "get_spray_and_air_quality",
        "diagnose_crop_symptoms", "ask_rice_agent", "register_farm", "log_farm_event",
        "get_farm_twin_status",
    } <= set(names)
    assert not [n for n in names if n.endswith("_tool")]
    src_dir = Path(plugins.__file__).parent
    for path in src_dir.rglob("*.py"):
        assert "_tool_manager" not in path.read_text(), path


async def test_farm_tools_hidden_on_http_transports_unless_enabled(monkeypatch):
    from agridatakit.config import get_settings

    farm_tools = {"register_farm", "log_farm_event", "get_farm_twin_status"}
    names = {t.name for t in await create_mcp_server(transport="streamable-http").list_tools()}
    assert not (farm_tools & names)
    assert "get_weather" in names

    monkeypatch.setenv("RICE_MCP_HTTP_FARM_TOOLS", "1")
    get_settings.cache_clear()
    try:
        names = {t.name for t in await create_mcp_server(transport="sse").list_tools()}
        assert farm_tools <= names
    finally:
        get_settings.cache_clear()


async def test_extending_md_example_works(make_package, monkeypatch):
    """The example in docs/EXTENDING.md is loaded as an entry-point plugin and exercised."""
    doc = (Path(__file__).parent.parent / "docs" / "EXTENDING.md").read_text()
    code = doc.split("<!-- example:plugin -->", 1)[1].split("```python\n", 1)[1].split("```", 1)[0]
    assert len([ln for ln in code.splitlines() if ln.strip()]) <= 22
    pkg = make_package("extending_md_example", {"example": code})
    eps = [EntryPoint(name="example", value=f"{pkg}.example", group=plugins.ENTRY_POINT_GROUP)]
    monkeypatch.setattr(plugins, "entry_points", lambda group: eps)

    client = TestClient(create_web_app())
    ok = client.get("/api/example/fertilizer", params={"crop": "mango", "area_acres": 2})
    assert ok.status_code == 200 and ok.json()["tool"] == "calculate_fertilizer"
    assert client.get("/api/example/fertilizer", params={"crop": "mars_potato"}).status_code == 400

    server = create_mcp_server()
    assert "example_fertilizer" in {t.name for t in await server.list_tools()}
    raw = await server.call_tool("example_fertilizer", {"crop": "mars_potato"})
    content = raw[0] if isinstance(raw, tuple) else raw
    assert '"status": "error"' in content[0].text
