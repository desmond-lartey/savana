"""Accuracy steps shared by the themes: the blind labelling app and the estimates."""

from __future__ import annotations

from importlib import resources
from pathlib import Path

import pandas as pd

from .. import config
from ..session import Session, StepResult
from .estimators import accuracy_tables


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
          .replace("{{STUDY}}", session.study_name))
    path = session.file(f"{session.study_name}_{theme or 'study'}_reference_labelling_app.js")
    path.write_text(js, encoding="utf-8")
    return StepResult(
        message=("Open https://code.earthengine.google.com, paste this script into a new file and share it with "
                 "the interpreters. Share the BLIND asset ('Anyone can read'); keep the FULL asset private. Each "
                 "interpreter exports a CSV of labels; combine them into one CSV with point_id and ref_class."),
        files={"labelling_app": str(path)})


def read_labels(labels: str) -> tuple[pd.DataFrame, str]:
    """Read the interpreters' CSVs (a file, a folder of CSVs or comma-separated files).

    Points labelled twice keep the first label; the agreement between the two
    interpreters is reported.
    """
    paths: list[Path] = []
    for part in [x.strip() for x in str(labels).split(",") if x.strip()]:
        p = Path(part)
        paths += sorted(p.glob("*.csv")) if p.is_dir() else [p]
    missing = [str(p) for p in paths if not p.exists()]
    if not paths or missing:
        raise ValueError(f"Label CSV not found: {', '.join(missing) or labels}")
    df = pd.concat([pd.read_csv(p) for p in paths], ignore_index=True)
    if "ref_code" in df.columns and "ref_class" in df.columns and not pd.api.types.is_numeric_dtype(df["ref_class"]):
        df = df.rename(columns={"ref_class": "ref_class_name"}).rename(columns={"ref_code": "ref_class"})
    elif "ref_code" in df.columns and "ref_class" not in df.columns:
        df = df.rename(columns={"ref_code": "ref_class"})
    note = ""
    if "point_id" in df.columns and df["point_id"].duplicated().any():
        if "timestamp" in df.columns:
            df = df.sort_values("timestamp")
        dup = df[df["point_id"].duplicated(keep=False)]
        pairs = dup.groupby("point_id")["ref_class"].agg(lambda s: s.iloc[0] == s.iloc[1] if len(s) > 1 else True)
        note = f" Interpreter agreement on {len(pairs)} double-labelled points: {100 * pairs.mean():.0f}%."
        df = df.drop_duplicates("point_id", keep="first")
    return df, note


def step_estimates(session: Session, labels_csv: str = "", strata_csv: str = "", full_csv: str = "",
                   pixel_km2: float = 0.0, theme: str = "") -> StepResult:
    """Overall, user's and producer's accuracy and area estimates with 95% CI (Olofsson et al., 2014).

    Args:
        labels_csv: The interpreters' CSVs: one file, a folder or comma-separated files
            (``point_id``, ``year`` and ``ref_code``/``ref_class``).
        strata_csv: Mapped pixels per class and year (``year, class_code, pixels``).
        full_csv: FULL sample export (point_id, map_class). Needed because the
            interpreters never saw the map class.
        pixel_km2: Pixel area; 0 = from the session (0.0001 for 10 m maps, 0.0009 for 30 m).
    """
    strata_csv = strata_csv or session.output("strata_csv", theme=theme) or ""
    if not labels_csv:
        raise ValueError("Give the interpreters' label CSVs ('labels_csv').")
    if not strata_csv or not Path(strata_csv).exists():
        raise ValueError("Give the CSV of mapped pixels per class ('strata_csv', from the accuracy-sample step).")
    lab, note = read_labels(labels_csv)
    if full_csv:
        full = pd.read_csv(full_csv)[["point_id", "year", "map_class"]]
        lab = lab.drop(columns=[c for c in ("year", "map_class") if c in lab.columns]).merge(full, on="point_id")
    for c in ("map_class", "ref_class", "year"):
        if c not in lab.columns:
            raise ValueError(f"Column {c!r} missing: give 'full_csv' (the FULL sample with the map class).")
    strata = pd.read_csv(strata_csv)
    codes, names = config.class_codes(), config.class_names(short=True)
    px = pixel_km2 or session.output("pixel_km2", theme=theme) or 0.0009
    res = accuracy_tables(lab, strata, codes, names, px)
    tag = f"{session.study_name}_{theme}" if theme else session.study_name
    out = session.file(f"{tag}_accuracy.xlsx")
    overall = pd.DataFrame([{"year": y, "overall_accuracy_pct": r.overall, "ci95_pct": r.overall_ci95,
                             "n": int(r.n.sum())} for y, r in res.items()])
    with pd.ExcelWriter(out, engine="openpyxl") as xw:
        overall.round(2).to_excel(xw, sheet_name="overall", index=False)
        for y, r in res.items():
            pd.DataFrame(r.n, index=[f"map {n}" for n in names], columns=[f"ref {n}" for n in names]).to_excel(
                xw, sheet_name=f"error_matrix_{y}")
            r.classes.round(2).to_excel(xw, sheet_name=f"class_accuracy_{y}", index=False)
    csv = session.file(f"{tag}_accuracy_by_class.csv")
    pd.concat([r.classes.assign(year=y) for y, r in res.items()]).round(2).to_csv(csv, index=False)
    msg = "; ".join(f"{y}: {r.summary()}" for y, r in res.items()) + "." + note
    return StepResult(message=msg, tables={"accuracy_by_class": str(csv)}, files={"accuracy_workbook": str(out)},
                      outputs={"accuracy_workbook": str(out), "accuracy_by_class_csv": str(csv),
                               "overall_accuracy": {str(y): [round(r.overall, 2), round(r.overall_ci95, 2)]
                                                    for y, r in res.items()}})
