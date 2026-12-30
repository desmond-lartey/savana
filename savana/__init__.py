"""savana: savanna land systems, their change and conservation planning.

savana turns the methods of a PhD project into steps that anyone can run on
another savanna, from a notebook, from QGIS (plugin "Savana") or through an
AI assistant built on GeoAgent. Work is organised in *themes*, each an
ordered list of numbered *steps* that follow one paper:

1. ``landsystems``: six land systems at 10 m from satellite embeddings,
   Sentinel-2 phenology and automatic labels; change and rainfall use
   efficiency (Paper 1).
2. ``landchange``: annual 30 m maps from HLS + CCDC, Intensity Analysis,
   accuracy, hypothetical errors and independent corroboration (Paper 2).
3. ``rainfall``: which rainfall product to use for the region.

Add-ons (e.g. wildfire mapping, climate assessment) register further themes
through the ``savana.themes`` entry-point group; see :mod:`savana.themes`.

Quick start::

    import savana

    s = savana.Session.load("my_study")
    s.update(project="my-ee-project", aoi="projects/my-ee-project/assets/park",
             study_name="park", asset_root="projects/my-ee-project/assets/park")
    s.save()
    print(savana.describe("landsystems.classify"))
    res = savana.run_step("landsystems.classify", s)
    print(res.message)

Earth Engine and the AI packages are only imported when needed.
"""

from __future__ import annotations

import importlib

__version__ = "0.2.1"
__author__ = "Desmond Lartey, Paul Aplin, Esther Amoako"

_LAZY = {
    "Session": ("session", "Session"),
    "StepResult": ("session", "StepResult"),
    "run_step": ("session", "run_step"),
    "list_themes": ("themes", "list_themes"),
    "get_theme": ("themes", "get_theme"),
    "describe": ("themes", "describe"),
    "catalogue": ("themes", "catalogue"),
    "register_theme": ("themes", "register_theme"),
    "Theme": ("themes", "Theme"),
    "Step": ("themes", "Step"),
    "Param": ("themes", "Param"),
    "initialize": ("ee_init", "initialize"),
    "authenticate": ("ee_init", "authenticate"),
    "load_aoi": ("ee_init", "load_aoi"),
    "intensity_analysis": ("landchange.intensity", "intensity_analysis"),
    "olofsson": ("accuracy.estimators", "olofsson"),
    "for_savana": ("agent", "for_savana"),
}

_SUBMODULES = {"config", "ee_init", "ee_utils", "session", "themes", "study", "landsystems", "landchange",
               "accuracy", "rainfall", "agent", "cli"}


def __getattr__(name):
    if name in _SUBMODULES:
        mod = importlib.import_module(f".{name}", __name__)
        globals()[name] = mod
        return mod
    if name in _LAZY:
        mod_name, attr = _LAZY[name]
        val = getattr(importlib.import_module(f".{mod_name}", __name__), attr)
        globals()[name] = val
        return val
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(list(globals()) + list(_LAZY) + list(_SUBMODULES))


__all__ = ["__version__", *_LAZY]
