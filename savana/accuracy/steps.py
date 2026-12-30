"""Accuracy steps shared by the themes.

* the sample points as a layer (savana's stratified sample or your own points);
* your own reference points: the map class is read at each point;
* the blind labelling app (Earth Engine Code Editor);
* the estimates: Olofsson et al. (2014) for savana's stratified random sample,
  sample-count accuracy (no area estimates) for other reference points.

Labels and samples can be local files or Earth Engine assets.
"""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from typing import Callable

import pandas as pd

from .. import config
from ..session import Session, StepResult
from .estimators import accuracy_tables, sample_counts_accuracy

KEEP_BLIND = ["point_id", "year", "lon", "lat", "labeller_1", "labeller_2"]


# ---------------------------------------------------------------- helpers
def _is_asset(value: str) -> bool:
    return str(value).strip().startswith(("projects/", "users/"))


def fc_to_frame(fc) -> pd.DataFrame:
    """A (small) Earth Engine feature collection as a table, with lon/lat of point geometries."""
    feats = fc.getInfo()["features"]
    rows = []
    for f in feats:
        row = dict(f.get("properties") or {})
        g = f.get("geometry") or {}
        if g.get("type") == "Point" and "lon" not in row:
            row["lon"], row["lat"] = g["coordinates"][:2]
        rows.append(row)
    return pd.DataFrame(rows)


def points_geojson(df: pd.DataFrame, path: Path, keep: list[str] | None = None) -> str:
    """Write points (columns lon, lat) as GeoJSON for QGIS."""
    cols = [c for c in (keep or df.columns) if c in df.columns and c not in ("lon", "lat", "geo", ".geo")]
    feats = []
    for _, r in df.iterrows():
        props = {c: (None if pd.isna(r[c]) else (r[c].item() if hasattr(r[c], "item") else r[c])) for c in cols}
        feats.append({"type": "Feature", "properties": props,
                      "geometry": {"type": "Point", "coordinates": [float(r["lon"]), float(r["lat"])]}})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"type": "FeatureCollection", "features": feats}), encoding="utf-8")
    return str(path)


def sample_points_layer(session: Session, fc, name: str, filename: str, keep=KEEP_BLIND) -> dict[str, str]:
    """The sample as a local point layer (without the map class), or {} if it cannot be fetched."""
    try:
        df = fc_to_frame(fc)
    except Exception:
        return {}
    return {name: points_geojson(df, session.file(filename), keep)} if len(df) else {}


def _asset_tables(asset: str) -> list[str]:
    """Table assets of an asset ID: itself, or the label tables inside a folder."""
    import ee

    info = ee.data.getAsset(asset)
    if info.get("type") == "FOLDER":
        kids = ee.data.listAssets({"parent": asset}).get("assets", [])
        return [k["name"] for k in kids if k.get("type") == "TABLE" and "labels" in k["name"].rsplit("/", 1)[-1]]
    return [asset]


def read_labels(labels: str) -> tuple[pd.DataFrame, str]:
    """Read interpreters' labels: CSV file(s), a folder of CSVs, or Earth Engine table asset(s)/folder.

    Several sources can be given, separated by commas. Points labelled twice
    keep the first label; the agreement between the two interpreters is reported.
    """
    frames = []
    missing = []
    for part in [x.strip() for x in str(labels).split(",") if x.strip()]:
        if _is_asset(part):
            import ee

            for a in _asset_tables(part):
                frames.append(fc_to_frame(ee.FeatureCollection(a)))
            continue
        p = Path(part)
        files = sorted(p.glob("*.csv")) if p.is_dir() else [p]
        for f in files:
            if f.exists():
                frames.append(pd.read_csv(f))
            else:
                missing.append(str(f))
    if missing or not frames:
        raise ValueError(f"Labels not found: {', '.join(missing) or labels}")
    df = pd.concat(frames, ignore_index=True)


    if "ref_code" in df.columns and "ref_class" in df.columns and not pd.api.types.is_numeric_dtype(df["ref_class"]):
        df = df.rename(columns={"ref_class": "ref_class_name"}).rename(columns={"ref_code": "ref_class"})
    elif "ref_code" in df.columns and "ref_class" not in df.columns:
        df = df.rename(columns={"ref_code": "ref_class"})
    note = ""
    if "timestamp" in df.columns:
        df = df.sort_values("timestamp")
    if "student" in df.columns and "point_id" in df.columns:  # re-exports of one interpreter: keep the latest
        df = df.drop_duplicates(["point_id", "student"], keep="last")
    if "point_id" in df.columns and df["point_id"].duplicated().any():
        dup = df[df["point_id"].duplicated(keep=False)]
        pairs = dup.groupby("point_id")["ref_class"].agg(lambda s: s.iloc[0] == s.iloc[1] if len(s) > 1 else True)
        note = f" Interpreter agreement on {len(pairs)} double-labelled points: {100 * pairs.mean():.0f}%."
        df = df.drop_duplicates("point_id", keep="first")
    return df, note


def step_labelling_app(session: Session, points_asset: str = "", n_labellers: int = 15, theme: str = "") -> StepResult:
    """Write the Earth Engine reference-labelling app for the BLIND sample.

    The app never sees the map class: interpreters label each point from
    very-high-resolution imagery of the point's year, Sentinel-2 dry and wet
    season images and the NDVI curve.
    """
    asset = points_asset or session.output("accuracy_blind_asset", theme=theme) or ""
    if not asset:
        raise ValueError("No BLIND sample asset yet: run the accuracy-sample step first or give 'points_asset'.")
    js = resources.files("savana.resources.gee").joinpath("reference_labelling_app.js").read_text(encoding="utf-8")
    js = (js.replace("{{POINTS_ASSET}}", asset).replace("{{N_LABELLERS}}", str(int(n_labellers)))
          .replace("{{STUDY}}", session.study_name).replace("{{LABELS_FOLDER}}", session.asset_root or ""))
    path = session.file(f"{session.study_name}_{theme or 'study'}_reference_labelling_app.js")
    path.write_text(js, encoding="utf-8")
    return StepResult(
        message=("Open https://code.earthengine.google.com, paste this script into a new file and share it with "
                 "the interpreters. Share the BLIND asset ('Anyone can read'); keep the FULL asset private. "
                 "Interpreters save their labels either to the study's asset folder (they need write access to "
                 f"{session.asset_root}) or to their Google Drive as CSV. The accuracy step reads both: give it "
                 "the asset folder, or the downloaded CSVs."),
        files={"labelling_app": str(path)})


def read_full(session: Session, full: str, theme: str) -> pd.DataFrame:
    """The FULL sample (point_id, year, map_class): a CSV, an asset, or the asset made by the sample step."""
    src = full or session.output("accuracy_full_asset", theme=theme) or ""
    if not src:
        raise ValueError("No FULL sample: run the accuracy-sample step, or give the FULL CSV or asset.")
    if _is_asset(src):
        import ee

        session.ee()
        df = fc_to_frame(ee.FeatureCollection(src))
    else:
        df = pd.read_csv(src)
    missing = {"point_id", "year", "map_class"} - set(df.columns)
    if missing:
        raise ValueError(f"The FULL sample lacks {', '.join(sorted(missing))}.")
    return df[["point_id", "year", "map_class"]]


def read_points(points: str, id_field: str = "", class_field: str = "", year_field: str = "",
                year: int = 0) -> pd.DataFrame:
    """Reference points from an asset, a CSV with lon/lat, or a vector file, as point_id, year, ref_class, lon, lat."""
    src = str(points).strip()
    if _is_asset(src):
        import ee

        df = fc_to_frame(ee.FeatureCollection(src))
    elif src.lower().endswith((".csv", ".txt")):
        df = pd.read_csv(src)
        ren = {c: k for c in df.columns for k, opts in
               {"lon": ("lon", "longitude", "x", "long"), "lat": ("lat", "latitude", "y")}.items()
               if c.lower() in opts}
        df = df.rename(columns=ren)
    else:
        import geopandas as gpd

        g = gpd.read_file(src).to_crs(4326)
        g = g[g.geometry.notna()]
        g["geometry"] = g.geometry.representative_point()
        df = pd.DataFrame(g.drop(columns="geometry"))
        df["lon"], df["lat"] = g.geometry.x.values, g.geometry.y.values
    if not {"lon", "lat"} <= set(df.columns):
        raise ValueError("Could not find point coordinates (columns lon/lat or longitude/latitude).")
    cf = class_field or next((c for c in ("ref_class", "ref_code", "class", "landSystem", "label") if c in df), "")
    if not cf or cf not in df:
        raise ValueError("Give the field with the reference class ('class_field').")
    out = pd.DataFrame({"lon": df["lon"].astype(float), "lat": df["lat"].astype(float)})
    cls = df[cf]
    if not pd.api.types.is_numeric_dtype(cls):  # class names → codes
        lookup = {}
        for code, info in config.DEFAULT_CLASS_INFO.items():
            lookup[info["name"].lower()] = code
            lookup[info["short"].lower()] = code
        cls = cls.astype(str).str.strip().str.lower().map(lookup)
    out["ref_class"] = pd.to_numeric(cls, errors="coerce")
    if year_field:
        out["year"] = pd.to_numeric(df[year_field], errors="coerce")
    elif year:
        out["year"] = int(year)
    elif "year" in df:
        out["year"] = pd.to_numeric(df["year"], errors="coerce")
    else:
        raise ValueError("Give the year of the points ('year') or the field that holds it ('year_field').")
    idf = id_field or ("point_id" if "point_id" in df else "")
    out["point_id"] = df[idf].astype(str).values if idf else [f"R{i + 1:04d}" for i in range(len(df))]
    bad = out["ref_class"].isna() | out["year"].isna()
    return out[~bad].astype({"year": int, "ref_class": int}).reset_index(drop=True)


def step_own_points(session: Session, map_for_year: Callable[[int], object], scale: float, theme: str,
                    points: str, class_field: str = "", year_field: str = "", year: int = 0,
                    id_field: str = "") -> StepResult:
    """Use your own reference points: read the map class at each point; show them on the map."""
    import ee

    session.ee()
    df = read_points(points, id_field, class_field, year_field, year)
    codes = config.class_codes()
    rows = []
    for y, g in df.groupby("year"):
        fc = ee.FeatureCollection([ee.Feature(ee.Geometry.Point([float(r.lon), float(r.lat)]),
                                              {"point_id": r.point_id}) for r in g.itertuples()])
        img = ee.Image(map_for_year(int(y))).rename("map_class")
        got = img.sampleRegions(collection=fc, properties=["point_id"], scale=scale, geometries=False).getInfo()
        m = {f["properties"]["point_id"]: f["properties"].get("map_class") for f in got["features"]}
        g = g.assign(map_class=g["point_id"].map(m))
        rows.append(g)
    out = pd.concat(rows, ignore_index=True)
    outside = int(out["map_class"].isna().sum())
    out = out.dropna(subset=["map_class"]).astype({"map_class": int})
    name = f"{session.study_name}_{theme}_own_points"
    labels = session.file(f"{name}_labels.csv")
    full = session.file(f"{name}_FULL.csv")
    out[["point_id", "year", "ref_class", "lon", "lat"]].to_csv(labels, index=False)
    out[["point_id", "year", "map_class", "lon", "lat"]].to_csv(full, index=False)
    vec = points_geojson(out, session.file(f"{name}.geojson"), ["point_id", "year", "ref_class", "map_class"])
    per = out.groupby("year").size().to_dict()
    unknown = int((~out["ref_class"].isin(codes)).sum())
    msg = (f"{len(out)} reference points with a map class ({', '.join(f'{k}: {v}' for k, v in per.items())}). "
           + (f"{outside} points fall outside the maps and were left out. " if outside else "")
           + (f"{unknown} points have a class outside 1–6 and will be ignored. " if unknown else "")
           + "Next: the accuracy step uses them (choose 'own points').")
    return StepResult(message=msg, tables={"own_points": str(labels)}, vectors={"Own reference points": vec},
                      outputs={"own_labels_csv": str(labels), "own_full_csv": str(full)})


def step_estimates(session: Session, labels: str = "", full: str = "", strata_csv: str = "",
                   pixel_km2: float = 0.0, sample: str = "stratified", theme: str = "") -> StepResult:
    """Accuracy of the maps from reference labels.

    Args:
        labels: Interpreters' labels: CSV file(s), a folder of CSVs, or Earth Engine
            asset(s)/folder. Empty with ``sample='own points'`` = the own-points step.
        full: FULL sample (CSV or asset). Empty = the asset of the accuracy-sample step.
        strata_csv: Mapped pixels per class and year. Empty = from the accuracy-sample step.
        sample: ``stratified`` (savana's stratified random sample → Olofsson et al., 2014,
            with area estimates) or ``own points`` (sample-count accuracy, no area estimates).
    """
    own = str(sample).startswith("own")
    if own:
        labels = labels or session.output("own_labels_csv", theme=theme) or ""
        full = full or session.output("own_full_csv", theme=theme) or ""
    if not labels:
        raise ValueError("Give the reference labels ('labels'): a CSV, a folder of CSVs or an asset.")
    if any(_is_asset(x) for x in str(labels).split(",")):
        session.ee()
    lab, note = read_labels(labels)
    if "map_class" not in lab.columns or "year" not in lab.columns:
        f = read_full(session, full, theme)
        lab = lab.drop(columns=[c for c in ("year", "map_class") if c in lab.columns]).merge(f, on="point_id")
    if lab.empty:
        raise ValueError("No label matches a point of the sample (point_id): are the labels from this sample?")
    codes, names = config.class_codes(), config.class_names(short=True)
    tag = f"{session.study_name}_{theme}" if theme else session.study_name
    if own:
        lab = lab[lab["ref_class"].isin(codes)]
        res = {int(y): sample_counts_accuracy(g["map_class"], g["ref_class"], codes, names)
               for y, g in lab.groupby("year")}
        method = "sample counts (own points; no area estimates)"
    else:
        strata_csv = strata_csv or session.output("strata_csv", theme=theme) or ""
        if not strata_csv or not Path(strata_csv).exists():
            raise ValueError("Mapped pixels per class are missing: run the accuracy-sample step or give 'strata_csv'.")
        px = pixel_km2 or session.output("pixel_km2", theme=theme) or 0.0009
        res = accuracy_tables(lab, pd.read_csv(strata_csv), codes, names, px)
        method = "Olofsson et al. (2014), stratified random sample"
    out = session.file(f"{tag}_accuracy.xlsx")
    overall = pd.DataFrame([{"year": y, "overall_accuracy_pct": r.overall, "ci95_pct": r.overall_ci95,
                             "n": int(r.n.sum()), "method": method} for y, r in res.items()])
    with pd.ExcelWriter(out, engine="openpyxl") as xw:
        overall.round(2).to_excel(xw, sheet_name="overall", index=False)
        for y, r in res.items():
            pd.DataFrame(r.n, index=[f"map {n}" for n in names], columns=[f"ref {n}" for n in names]).to_excel(
                xw, sheet_name=f"error_matrix_{y}")
            r.classes.round(2).to_excel(xw, sheet_name=f"class_accuracy_{y}", index=False)
    csv = session.file(f"{tag}_accuracy_by_class.csv")
    pd.concat([r.classes.assign(year=y) for y, r in res.items()]).round(2).to_csv(csv, index=False)
    msg = f"{method}. " + "; ".join(f"{y}: {r.summary()}" for y, r in res.items()) + "." + note
    return StepResult(message=msg, tables={"accuracy_by_class": str(csv)}, files={"accuracy_workbook": str(out)},
                      outputs={"accuracy_workbook": str(out), "accuracy_by_class_csv": str(csv),
                               "overall_accuracy": {str(y): [round(r.overall, 2), round(r.overall_ci95, 2)]
                                                    for y, r in res.items()}})
