"""A study session: the study area, where results go, and what each step produced.

Steps are run one at a time (in a notebook, from QGIS or by the AI assistant),
often in different processes. The session keeps everything they share in one
JSON file in the working folder, so step 3 knows the assets made by step 2.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

SESSION_FILE = "savana_session.json"


@dataclass
class StepResult:
    """What a step returns.

    Attributes:
        message: Plain-language summary of what was done.
        tables: Name → local CSV path of result tables.
        layers: Map layers ``{"name", "url", "legend"|"vis", "kind"}`` (XYZ tiles).
        tasks: Earth Engine export tasks started ``{"id", "description", "target"}``.
        files: Name → path of other files (figures, scripts, workbooks).
        vectors: Name → local GeoJSON of points or polygons to add as vector layers.
        outputs: Values later steps need (asset IDs, years …), stored in the session.
    """

    message: str = ""
    tables: dict[str, str] = field(default_factory=dict)
    layers: list[dict[str, Any]] = field(default_factory=list)
    tasks: list[dict[str, Any]] = field(default_factory=list)
    files: dict[str, str] = field(default_factory=dict)
    vectors: dict[str, str] = field(default_factory=dict)
    outputs: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Session:
    """Shared settings and results of one study.

    Attributes:
        workdir: Local folder for tables, figures and the session file.
        project: Google Cloud project registered for Earth Engine.
        aoi: Study area: Earth Engine asset ID or local vector file.
        name_filter: Value of the ``NAME`` property to select one feature of ``aoi``.
        study_name: Short name used in file and asset names.
        asset_root: Earth Engine folder for exported assets
            (e.g. ``projects/my-project/assets/Kogyae``).
        drive_folder: Google Drive folder for exported files.
        crs: Projection of exports; empty means the UTM zone of the study area.
    """

    workdir: str = "."
    project: str = ""
    aoi: str = ""
    name_filter: str = ""
    study_name: str = "study"
    asset_root: str = ""
    drive_folder: str = "savana"
    crs: str = ""
    results: dict[str, dict[str, Any]] = field(default_factory=dict)

    # ------------------------------------------------------------- persistence
    @property
    def path(self) -> Path:
        return Path(self.workdir) / SESSION_FILE

    def save(self) -> Path:
        Path(self.workdir).mkdir(parents=True, exist_ok=True)
        data = {k: v for k, v in asdict(self).items()}
        self.path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
        return self.path

    @classmethod
    def load(cls, workdir: str | os.PathLike = ".") -> "Session":
        """Load the session of a working folder (a new one if none exists)."""
        path = Path(workdir) / SESSION_FILE
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            data["workdir"] = str(workdir)
            known = {f for f in cls.__dataclass_fields__}
            return cls(**{k: v for k, v in data.items() if k in known})
        return cls(workdir=str(workdir))

    def update(self, **settings: Any) -> "Session":
        for k, v in settings.items():
            if v is not None and k in self.__dataclass_fields__ and k != "results":
                setattr(self, k, v)
        return self

    # ----------------------------------------------------------- Earth Engine
    def ee(self) -> None:
        """Initialise Earth Engine with the session's project."""
        from . import ee_init

        ee_init.initialize(project=self.project or None)

    def region(self):
        """The study area as an ``ee.Geometry``."""
        from . import ee_init

        self.ee()
        if not self.aoi:
            raise ValueError("No study area set. Give an Earth Engine asset ID or a vector file as 'aoi'.")
        return ee_init.load_aoi(self.aoi, name_filter=self.name_filter or None)

    def projection(self) -> str:
        """Export CRS: the one set, or the UTM zone of the study area."""
        if not self.crs:
            from . import ee_init

            self.crs = ee_init.utm_epsg(self.region())
        return self.crs

    def asset(self, name: str) -> str:
        """Full Earth Engine asset ID of ``name`` inside ``asset_root``."""
        if not self.asset_root:
            raise ValueError("No asset folder set ('asset_root', e.g. projects/<project>/assets/<study>).")
        return f"{self.asset_root.rstrip('/')}/{name}"

    def file(self, name: str) -> Path:
        """Path of a local output file inside the working folder."""
        out = Path(self.workdir) / "outputs"
        out.mkdir(parents=True, exist_ok=True)
        return out / name

    # ---------------------------------------------------------------- results
    def record(self, step_id: str, result: StepResult) -> None:
        self.results.pop(step_id, None)  # re-insert so the order is the order of the last runs
        self.results[step_id] = result.to_dict()
        self.save()

    def output(self, key: str, default: Any = None, theme: str = "") -> Any:
        """Latest value of ``key`` produced by any step (of ``theme`` only, if given)."""
        for sid, res in reversed(list(self.results.items())):
            if theme and not sid.startswith(theme + "."):
                continue
            if key in res.get("outputs", {}):
                return res["outputs"][key]
        return default


def run_step(step_id: str, session: Session, **params: Any) -> StepResult:
    """Run one step with its defaults overridden by ``params`` and record the result."""
    from .themes import get_step

    _, step = get_step(step_id)
    kwargs = step.defaults()
    kwargs.update({k: v for k, v in params.items() if k in kwargs})
    if step.earth_engine:
        session.ee()
    result = step.load()(session, **kwargs)
    session.record(step_id, result)
    return result
