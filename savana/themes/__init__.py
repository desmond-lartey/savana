"""Themes and steps: the extension point of savana.

A *theme* is one line of work (a paper, or a future module such as wildfire
mapping or climate assessment). It is an ordered list of *steps* that follow
the method of that work. The QGIS plugin builds its buttons and forms from
this registry, and the AI assistant reads it to explain and run steps, so a
new theme appears everywhere once it is registered.

Built-in themes are registered when this package is imported. Add-ons, i.e.
separate packages, register theirs through the ``savana.themes`` entry-point
group::

    # pyproject.toml of an add-on package
    [project.entry-points."savana.themes"]
    wildfire = "savana_wildfire:THEME"

where ``THEME`` is a :class:`Theme` (or a function returning one).
"""

from __future__ import annotations

import importlib
from dataclasses import asdict, dataclass, field
from typing import Any, Callable


@dataclass
class Param:
    """One input of a step, rendered as a form field in QGIS.

    ``kind`` is one of ``str``, ``int``, ``float``, ``bool``, ``years`` (list of
    years), ``choice``, ``asset`` (Earth Engine asset ID), ``file`` (local path).
    """

    name: str
    label: str
    kind: str = "str"
    default: Any = None
    help: str = ""
    choices: list[Any] = field(default_factory=list)


@dataclass
class Step:
    """One methodological step of a theme."""

    id: str
    number: str
    title: str
    summary: str
    method: str
    run: str  # "module:function", imported only when the step runs
    params: list[Param] = field(default_factory=list)
    outputs: str = ""
    requires: list[str] = field(default_factory=list)
    earth_engine: bool = True
    long_running: bool = False

    def load(self) -> Callable[..., Any]:
        """Import and return the function that runs this step."""
        module, _, func = self.run.partition(":")
        return getattr(importlib.import_module(module), func)

    def defaults(self) -> dict[str, Any]:
        """Default value of every parameter."""
        return {p.name: p.default for p in self.params}


@dataclass
class Theme:
    """A line of work made of ordered steps."""

    id: str
    title: str
    description: str
    reference: str
    steps: list[Step] = field(default_factory=list)
    order: int = 100

    def step(self, step_id: str) -> Step:
        for s in self.steps:
            if s.id == step_id:
                return s
        raise KeyError(f"Theme {self.id!r} has no step {step_id!r}")


_REGISTRY: dict[str, Theme] = {}
_LOADED = False


def register_theme(theme: Theme | Callable[[], Theme]) -> Theme:
    """Add a theme (or a factory returning one) to the registry."""
    if callable(theme) and not isinstance(theme, Theme):
        theme = theme()
    _REGISTRY[theme.id] = theme
    return theme


def _load() -> None:
    global _LOADED
    if _LOADED:
        return
    _LOADED = True
    for name in ("landsystems", "landchange", "rainfall"):
        importlib.import_module(f"{__name__}.{name}")
    try:
        from importlib.metadata import entry_points

        for ep in entry_points(group="savana.themes"):
            try:
                register_theme(ep.load())
            except Exception as exc:  # an add-on must never break the core
                import warnings

                warnings.warn(f"savana add-on {ep.name!r} could not be loaded: {exc}", stacklevel=2)
    except Exception:
        pass


def list_themes() -> list[Theme]:
    """All registered themes, in display order."""
    _load()
    return sorted(_REGISTRY.values(), key=lambda t: (t.order, t.title))


def get_theme(theme_id: str) -> Theme:
    _load()
    return _REGISTRY[theme_id]


def get_step(step_id: str) -> tuple[Theme, Step]:
    """Find a step by its ID (``theme.step``)."""
    _load()
    theme_id = step_id.split(".", 1)[0]
    theme = _REGISTRY.get(theme_id)
    if theme is None:
        raise KeyError(f"Unknown theme for step {step_id!r}")
    return theme, theme.step(step_id)


def catalogue() -> list[dict[str, Any]]:
    """The whole registry as plain dictionaries (JSON for the QGIS plugin)."""
    out = []
    for t in list_themes():
        d = asdict(t)
        out.append(d)
    return out


def describe(step_id: str) -> str:
    """Plain-language description of a step: what it does, how, and what it needs."""
    theme, s = get_step(step_id)
    lines = [f"{theme.title} — step {s.number}: {s.title}", "", s.summary, "", f"Method: {s.method}"]
    if s.requires:
        lines.append("Needs the results of: " + ", ".join(s.requires))
    if s.outputs:
        lines.append(f"Produces: {s.outputs}")
    if s.params:
        lines.append("Parameters:")
        lines += [f"  - {p.name} ({p.kind}, default {p.default!r}): {p.help or p.label}" for p in s.params]
    return "\n".join(lines)


__all__ = [
    "Param",
    "Step",
    "Theme",
    "register_theme",
    "list_themes",
    "get_theme",
    "get_step",
    "catalogue",
    "describe",
]
