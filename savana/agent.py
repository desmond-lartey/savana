"""AI assistant for savana, built on the GeoAgent framework.

The assistant uses the same tools as the buttons of the QGIS plugin: it lists
the themes and steps, explains a step's method, runs it with the parameters
the user agrees to, and reads the result tables. It never computes results
itself, so every number it reports comes from a savana step.

In a notebook::

    import leafmap
    from savana.agent import for_savana

    m = leafmap.Map()
    agent = for_savana(m, workdir="my_study", provider="anthropic")
    agent.chat("Which steps do I need to map land systems for my park?")

In the QGIS Python console (the plugin's AI panel does the same in a worker)::

    from savana.agent import for_savana_qgis
    agent = for_savana_qgis(iface, workdir="my_study")

Requires ``pip install "savana[agent]"`` (GeoAgent + a model provider). API
keys are read from the environment (``ANTHROPIC_API_KEY``, ``OPENAI_API_KEY``,
``GEMINI_API_KEY`` …), exactly as in GeoAgent.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

SYSTEM_PROMPT = """You are the savana assistant. savana maps savanna land systems and their change with Google
Earth Engine, following published methods. Work is organised in themes (one per paper or add-on), each an ordered
list of numbered steps. Rules:
- Use the savana tools. Before running a step, call describe_step and tell the user, in plain words, what it
  does, which parameters you will use and what it needs from earlier steps; then run it.
- Keep the defaults of the method unless the user asks to change them; say when a change departs from the paper.
- Never invent numbers. Report only what a step or read_table returned, and say where it came from.
- Earth Engine export steps start tasks that run for minutes to hours; say so, and use task_status to check.
- If a step fails, explain the error simply and suggest the fix (often: run an earlier step, or set the study).
Keep replies short and clear; the users are students and conservation staff."""

LayerCallback = Callable[[dict[str, Any]], None]


def _short(obj: Any, limit: int = 6000) -> str:
    s = obj if isinstance(obj, str) else json.dumps(obj, indent=1, default=str)
    return s if len(s) <= limit else s[:limit] + " …(truncated)"


def savana_tools(workdir: str | Path = ".", on_layer: LayerCallback | None = None) -> list[Any]:
    """GeoAgent tools for one study folder.

    Args:
        workdir: Study folder holding ``savana_session.json`` and ``outputs/``.
        on_layer: Called with each map layer a step returns
            (``{"name", "url", ...}``); e.g. add it to a leafmap map or QGIS.
    """
    from geoagent import geo_tool

    from . import ee_utils
    from .session import Session
    from .session import run_step as _run
    from .themes import describe, get_step
    from .themes import list_themes as _themes

    workdir = Path(workdir)

    @geo_tool(category="savana", available_in=("full", "fast"))
    def list_themes() -> str:
        """List the savana themes and their numbered steps (id, number, title)."""
        out = []
        for t in _themes():
            out.append(f"## {t.title} [{t.id}]\n{t.description}\nReference: {t.reference}")
            out += [f"  {s.number}. {s.title}  (id: {s.id})" for s in t.steps]
        return "\n".join(out)

    @geo_tool(category="savana", available_in=("full", "fast"))
    def describe_step(step_id: str) -> str:
        """Explain one step: purpose, method, inputs, parameters with defaults and outputs.

        Args:
            step_id: Step ID such as ``landchange.intensity``.
        """
        return describe(step_id)

    @geo_tool(category="savana", available_in=("full", "fast"))
    def study_status() -> str:
        """Show the study settings and which steps have been run, with their messages."""
        s = Session.load(workdir)
        info = {k: getattr(s, k) for k in ("project", "aoi", "name_filter", "study_name", "asset_root",
                                            "drive_folder", "crs")}
        done = {sid: r.get("message", "")[:400] for sid, r in s.results.items()}
        return _short({"workdir": str(workdir.resolve()), "settings": info, "steps_run": done})

    @geo_tool(category="savana")
    def set_study(project: str = "", aoi: str = "", name_filter: str = "", study_name: str = "",
                  asset_root: str = "", drive_folder: str = "") -> str:
        """Save study settings (only the ones given): Earth Engine project, study area, names and folders.

        Args:
            project: Google Cloud project registered for Earth Engine.
            aoi: Study area: Earth Engine asset ID or local vector file.
            name_filter: NAME of the feature to keep in ``aoi``.
            study_name: Short name used in file and asset names.
            asset_root: Earth Engine folder, e.g. ``projects/<project>/assets/<study>``.
            drive_folder: Google Drive folder for exports.
        """
        s = Session.load(workdir)
        s.update(project=project or None, aoi=aoi or None, name_filter=name_filter or None,
                 study_name=study_name or None, asset_root=asset_root or None, drive_folder=drive_folder or None)
        s.save()
        return "Saved. " + study_status()

    @geo_tool(category="savana", requires_confirmation=True, long_running=True)
    def run_step(step_id: str, params_json: str = "{}") -> str:
        """Run one savana step and return its message, tables, files and started tasks.

        Args:
            step_id: Step ID such as ``landsystems.classify``.
            params_json: JSON object with parameters that differ from the defaults, e.g. ``{"tag": "v6"}``.
        """
        get_step(step_id)
        try:
            params = json.loads(params_json or "{}")
        except json.JSONDecodeError as exc:
            return f"params_json is not valid JSON: {exc}"
        s = Session.load(workdir)
        try:
            res = _run(step_id, s, **params)
        except Exception as exc:  # report, do not crash the conversation
            return f"Step {step_id} failed: {type(exc).__name__}: {exc}"
        for layer in res.layers:
            if on_layer is not None:
                try:
                    on_layer(layer)
                except Exception:
                    pass
        return _short({"message": res.message, "tables": res.tables, "files": res.files,
                       "tasks": res.tasks, "layers": [lyr.get("name") for lyr in res.layers]})

    @geo_tool(category="savana", available_in=("full", "fast"))
    def read_table(name: str, max_rows: int = 40) -> str:
        """Read a result table of this study (a table name from a step result, or a CSV file name in outputs/).

        Args:
            name: Table name (e.g. ``ia_category``) or file name.
            max_rows: Maximum rows to return.
        """
        import pandas as pd

        s = Session.load(workdir)
        path = None
        for r in reversed(list(s.results.values())):
            if name in r.get("tables", {}):
                path = Path(r["tables"][name])
                break
        if path is None:
            path = workdir / "outputs" / Path(name).name
        root = workdir.resolve()
        if not path.resolve().is_relative_to(root) or not path.exists():
            return f"No table {name!r} in this study."
        df = pd.read_csv(path)
        return f"{path.name} ({len(df)} rows)\n" + df.head(int(max_rows)).to_csv(index=False)

    @geo_tool(category="savana", available_in=("full", "fast"))
    def task_status() -> str:
        """State of the Earth Engine export tasks started by this study's steps."""
        s = Session.load(workdir)
        s.ee()
        ids = [t["id"] for r in s.results.values() for t in r.get("tasks", []) if t.get("id")]
        return _short(ee_utils.task_status(ids))

    return [list_themes, describe_step, study_status, set_study, run_step, read_table, task_status]


def _context(workdir: str | Path, **kw: Any):
    from geoagent import GeoAgentContext

    return GeoAgentContext(workdir=Path(workdir), metadata={"system_prompt": SYSTEM_PROMPT,
                                                            "integration": "savana"}, **kw)


def _agent(ctx, tools, registry, provider, model_id, config, confirm, fast, **kw):
    from geoagent import GeoAgent, GeoAgentConfig

    cfg = config or GeoAgentConfig()
    return GeoAgent(context=ctx, config=cfg, tools=tools, registry=registry, provider=provider, model_id=model_id,
                    fast=fast, confirm=confirm, **kw)


def for_savana(m: Any = None, workdir: str | Path = ".", *, provider: str | None = None,
               model_id: str | None = None, config: Any = None, confirm: Any = None, fast: bool = False,
               model: Any = None):
    """A GeoAgent bound to a leafmap map (or none) with the savana tools.

    Step layers are added to ``m`` as tile layers. Confirmation-required tools
    (running a step) are approved by ``confirm``; GeoAgent's default refuses
    them, so pass ``geoagent.auto_approve_all`` in a notebook you control.
    """
    from geoagent.core.factory import assemble_tools

    def add(layer):
        if m is not None:
            m.add_tile_layer(url=layer["url"], name=layer["name"], attribution="Google Earth Engine")

    ctx = _context(workdir, map_obj=m)
    tools, registry = assemble_tools(context=ctx, include_leafmap=m is not None,
                                     extra_tools=savana_tools(workdir, add), fast=fast)
    return _agent(ctx, tools, registry, provider, model_id, config, confirm, fast, model=model)


def for_savana_qgis(iface: Any, workdir: str | Path = ".", project: Any = None, *, provider: str | None = None,
                    model_id: str | None = None, config: Any = None, confirm: Any = None, fast: bool = False):
    """A GeoAgent bound to QGIS with the GeoAgent QGIS tools and the savana tools."""
    from geoagent.core.factory import assemble_tools

    def add(layer):
        from qgis.core import QgsProject, QgsRasterLayer

        uri = f"type=xyz&url={layer['url']}&zmax=18&zmin=0"
        lyr = QgsRasterLayer(uri, layer["name"], "wms")
        if lyr.isValid():
            (project or QgsProject.instance()).addMapLayer(lyr)

    ctx = _context(workdir, qgis_iface=iface, qgis_project=project)
    tools, registry = assemble_tools(context=ctx, include_qgis=True, extra_tools=savana_tools(workdir, add),
                                     fast=fast)
    return _agent(ctx, tools, registry, provider, model_id, config, confirm, fast, qgis_safe_mode=True)


def chat_turn(workdir: str | Path, message: str, history: list[dict[str, str]] | None = None,
              provider: str | None = None, model_id: str | None = None, allow_run: bool = False) -> dict[str, Any]:
    """One conversation turn without a map (used by the QGIS plugin in its own Python).

    Earlier turns are passed as ``history`` (``[{"role": "user"|"assistant", "text": ...}]``)
    because each turn runs in a new process. Layers produced by steps are
    returned so the caller can add them.
    """
    from geoagent import GeoAgentConfig, auto_approve_all, auto_approve_safe_only
    from geoagent.core.factory import assemble_tools

    layers: list[dict[str, Any]] = []
    ctx = _context(workdir)
    tools, registry = assemble_tools(context=ctx, extra_tools=savana_tools(workdir, layers.append))
    agent = _agent(ctx, tools, registry, provider, model_id, GeoAgentConfig(),
                   auto_approve_all if allow_run else auto_approve_safe_only, False)
    prompt = message
    if history:
        past = "\n".join(f"{h['role'].upper()}: {h['text']}" for h in history[-12:])
        prompt = f"Conversation so far:\n{past}\n\nUSER: {message}"
    resp = agent.chat(prompt)
    return {"answer": resp.answer_text or "", "success": resp.success, "error": resp.error_message,
            "tools": resp.executed_tools, "cancelled": resp.cancelled_tools, "layers": layers}


__all__ = ["SYSTEM_PROMPT", "savana_tools", "for_savana", "for_savana_qgis", "chat_turn"]
