"""Plugin discovery for the RICE web app and MCP server.

Two in-tree drop-in folders and one entry-point group:

- ``rice_mcp/routers/<name>.py`` exposing ``router`` (a FastAPI ``APIRouter``) is included by
  ``create_web_app()``.
- ``rice_mcp/mcp_tools/<name>.py`` exposing ``register(mcp)`` is called by ``create_mcp_server()``.
- Installed packages that declare an entry point in the group ``rice_mcp.plugins`` are loaded too;
  the entry point resolves to a module (or object) exposing ``router`` and/or ``register(mcp)``.

A plugin that cannot be imported, or that exposes neither hook, raises ``PluginLoadError`` at
startup. Nothing is skipped silently, except modules whose name starts with ``_`` (private helpers).
See ``docs/EXTENDING.md``.
"""

from __future__ import annotations

import importlib
import logging
import pkgutil
from dataclasses import dataclass
from importlib.metadata import entry_points
from typing import Any

from fastapi import APIRouter, FastAPI
from fastapi.routing import APIRoute

from agridatakit.config import get_settings

logger = logging.getLogger("rice_mcp.plugins")

ENTRY_POINT_GROUP = "rice_mcp.plugins"
ROUTERS_PACKAGE = "rice_mcp.routers"
MCP_TOOLS_PACKAGE = "rice_mcp.mcp_tools"


class PluginLoadError(RuntimeError):
    """A plugin module is broken. Raised at startup so the fault is seen, not hidden."""


@dataclass(frozen=True)
class McpContext:
    """What a ``register(mcp)`` hook may need to know about the server it is joining."""

    transport: str = "stdio"
    farmer_data_tools_enabled: bool = True


def set_mcp_context(mcp: Any, context: McpContext) -> None:
    mcp.rice_context = context


def get_mcp_context(mcp: Any) -> McpContext:
    """Context of a server built by ``create_mcp_server()`` (defaults: stdio, farmer tools on)."""
    return getattr(mcp, "rice_context", None) or McpContext()


def _package_plugins(package_name: str) -> list[tuple[str, Any]]:
    """Import every public module of an in-tree plugin package, in name order."""
    package = importlib.import_module(package_name)
    found: list[tuple[str, Any]] = []
    for info in sorted(pkgutil.iter_modules(package.__path__), key=lambda i: i.name):
        if info.name.startswith("_"):
            continue
        full_name = f"{package_name}.{info.name}"
        try:
            found.append((full_name, importlib.import_module(full_name)))
        except Exception as exc:
            raise PluginLoadError(f"Plugin module '{full_name}' failed to import: {exc!r}") from exc
    return found


def _entry_point_plugins() -> list[tuple[str, Any]]:
    """Load third-party plugins declared under the ``rice_mcp.plugins`` entry-point group."""
    if not get_settings().load_entry_point_plugins:
        return []
    found: list[tuple[str, Any]] = []
    for ep in sorted(entry_points(group=ENTRY_POINT_GROUP), key=lambda e: e.name):
        label = f"entry point '{ep.name}' ({ep.value})"
        try:
            obj = ep.load()
        except Exception as exc:
            raise PluginLoadError(f"Plugin {label} failed to load: {exc!r}") from exc
        if not hasattr(obj, "router") and not hasattr(obj, "register"):
            raise PluginLoadError(
                f"Plugin {label} exposes neither `router` (APIRouter) nor `register(mcp)`."
            )
        found.append((label, obj))
    return found


def route_keys(routes: Any, prefix: str = "") -> set[tuple[str, str]]:
    """All (METHOD, path) pairs under a route list, including routers included into it.

    Old FastAPI flattens included routers into ``APIRoute`` objects; newer FastAPI keeps a
    wrapper holding ``original_router`` and an include ``prefix``. Both shapes are walked.
    """
    keys: set[tuple[str, str]] = set()
    for route in routes:
        if isinstance(route, APIRoute):
            keys.update((method, prefix + route.path) for method in route.methods)
            continue
        nested = getattr(route, "original_router", None)
        if nested is not None:
            nested_prefix = getattr(getattr(route, "include_context", None), "prefix", "") or ""
            keys |= route_keys(nested.routes, prefix + nested_prefix)
    return keys


def include_router_plugins(app: FastAPI) -> list[str]:
    """Include every router plugin in ``app``. Returns the names of the plugins loaded."""
    loaded: list[str] = []
    candidates = [(name, mod, True) for name, mod in _package_plugins(ROUTERS_PACKAGE)]
    candidates += [(name, obj, False) for name, obj in _entry_point_plugins()]
    for name, plugin, required in candidates:
        router = getattr(plugin, "router", None)
        if router is None:
            if required:
                raise PluginLoadError(
                    f"Plugin module '{name}' has no `router`. Expose `router = APIRouter()` "
                    "or rename the module with a leading underscore if it is a helper."
                )
            continue
        if not isinstance(router, APIRouter):
            raise PluginLoadError(
                f"Plugin '{name}': `router` must be a fastapi.APIRouter, got {type(router).__name__}."
            )
        new_keys = route_keys(router.routes)
        clash = sorted(route_keys(app.routes) & new_keys)
        if clash:
            raise PluginLoadError(
                f"Plugin '{name}' defines routes that already exist and would never be reached: {clash}"
            )
        try:
            app.include_router(router)
        except Exception as exc:
            raise PluginLoadError(f"Plugin '{name}': include_router failed: {exc!r}") from exc
        logger.info("Loaded router plugin %s (%d routes)", name, len(new_keys))
        loaded.append(name)
    return loaded


def register_mcp_plugins(mcp: Any) -> list[str]:
    """Call ``register(mcp)`` of every MCP tool plugin. Returns the names of the plugins loaded."""
    loaded: list[str] = []
    candidates = [(name, mod, True) for name, mod in _package_plugins(MCP_TOOLS_PACKAGE)]
    candidates += [(name, obj, False) for name, obj in _entry_point_plugins()]
    for name, plugin, required in candidates:
        register = getattr(plugin, "register", None)
        if register is None:
            if required:
                raise PluginLoadError(
                    f"Plugin module '{name}' has no `register(mcp)` function. Add one, or rename "
                    "the module with a leading underscore if it is a helper."
                )
            continue
        if not callable(register):
            raise PluginLoadError(f"Plugin '{name}': `register` must be callable.")
        try:
            register(mcp)
        except Exception as exc:
            raise PluginLoadError(f"Plugin '{name}': register(mcp) failed: {exc!r}") from exc
        logger.info("Loaded MCP tool plugin %s", name)
        loaded.append(name)
    return loaded
