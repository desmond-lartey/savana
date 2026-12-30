"""Step functions of the land-change theme (Paper 2).

The Earth Engine stages follow the paper's staged workflow: each exports an
asset that the next stage reads. Every Earth Engine step takes ``thin_days``:
0 is the main run (every clear image), 16 the robustness run with at most one
clear image per 16 days; its outputs get the suffix ``_thin16``.
"""

from __future__ import annotations

import datetime as _dt
from pathlib import Path

import pandas as pd

from .. import config, ee_utils
from ..session import Session, StepResult
from . import ccdc as ccdc_mod
from . import corroboration as corr
from . import intensity as ia
from . import mapping, training
from .hls import grid


def _suffix(thin_days: int) -> str:
    return f"_thin{int(thin_days)}" if int(thin_days) else ""


def _complete_season(last_year: int) -> None:
    end = _dt.date(int(last_year) + 1, 4, 1)
    if _dt.date.today() < end:
        raise ValueError(f"Season {last_year} (April {last_year} – March {last_year + 1}) is not complete until "
                         f"{end}. Use {int(last_year) - 1} as the last year.")


def step_training_points(session: Session, label_maps: str = "", label_years: list[int] = (2019, 2021, 2024),
                         points_per_class: int = 200, exclude_assets: str = "", exclude_m: int = 100,
                         seed: int = 42) -> StepResult:
    """Training points: 30 m cells that are pure and stable in the 10 m land-system maps.

    Args:
        label_maps: Asset ID pattern with ``{year}``, e.g. ``projects/p/assets/study/ls_v5_{year}``.
            Empty = the maps of the land-systems theme in this session.
        exclude_assets: Comma-separated feature collections (e.g. accuracy samples) to keep away from.
    """
    import ee

    region = session.region()
    crs = session.projection()
    years = [int(y) for y in label_years]
    if label_maps:
        assets = {y: label_maps.format(year=y) for y in years}
    else:
        found = session.output("map_assets") or {}
        tag = session.output("map_tag") or "v5"
        assets = {y: found.get(str(y)) or session.asset(f"ls_{tag}_{y}") for y in years}
    labels = training.stable_labels({y: ee.Image(a) for y, a in assets.items()}, region, crs)
    exclude = None
    if exclude_assets.strip():
        exclude = ee.FeatureCollection([ee.FeatureCollection(a.strip()) for a in exclude_assets.split(",")
                                        if a.strip()]).flatten()
    pts = training.reference_points(labels, region, crs, points_per_class, seed, exclude, exclude_m)
    asset = session.asset("hls_reference_points")
    tasks = [ee_utils.export_table_to_asset(pts, asset),
             ee_utils.export_table_to_drive(pts, f"{session.study_name}_hls_reference_points", session.drive_folder)]
    return StepResult(
        message=(f"Candidates must be pure (all 10 m cells alike) and stable in {', '.join(map(str, years))}; "
                 f"{points_per_class} points per class are drawn."),
        tasks=tasks, layers=[ee_utils.land_system_layer(labels, "Stable, pure 30 m labels")],
        outputs={"hls_reference_points_asset": asset, "label_map_assets": {str(k): v for k, v in assets.items()}})


def step_ccdc(session: Session, start: str = "2013-04-01", end: str = "", thin_days: int = 0) -> StepResult:
    """Fit CCDC to every clear HLS observation (or one per ``thin_days``) and export the result."""
    region = session.region()
    crs = session.projection()
    end = end or _dt.date.today().isoformat()
    img = ccdc_mod.fit(region, start, end, "ALL", int(thin_days)).clip(region).set(
        {"start": start, "end": end, "thin_days": int(thin_days)})
    asset = session.asset(f"hls_ccdc{_suffix(thin_days)}")
    task = ee_utils.export_image_to_asset(img, asset, region, crs, crs_transform=[30, 0, 0, 0, -30, 0],
                                          pyramiding="sample")
    return StepResult(message=f"CCDC export started ({start} to {end}). This is the longest task (hours).",
                      tasks=[task], outputs={f"ccdc_asset{_suffix(thin_days)}": asset, "ccdc_start": start,
                                             "ccdc_end": end})


def step_training_table(session: Session, train_years: list[int] = (2019, 2020, 2021, 2022, 2023, 2024),
                        landsat_only_years: list[int] = (2019, 2020, 2021), thin_days: int = 0) -> StepResult:
    """Read the 43 CCDC features of the training seasons at the training points."""
    import ee

    region = session.region()
    crs = session.projection()
    sfx = _suffix(thin_days)
    points = ee.FeatureCollection(session.output("hls_reference_points_asset") or session.asset("hls_reference_points"))
    ccdc_img = ee.Image(session.output(f"ccdc_asset{sfx}") or session.asset(f"hls_ccdc{sfx}"))
    l30 = None
    if landsat_only_years:
        start = session.output("ccdc_start") or "2013-04-01"
        end = session.output("ccdc_end") or _dt.date.today().isoformat()
        l30 = ccdc_mod.fit(region, start, end, "L30", int(thin_days))
    table = training.training_table(points, ccdc_img, region, crs, [int(y) for y in train_years], l30,
                                    [int(y) for y in landsat_only_years])
    asset = session.asset(f"hls_ccdc_training{sfx}")
    return StepResult(message="Training table export started (all seasons of a point stay on the same side of "
                              "the 70/30 split).", tasks=[ee_utils.export_table_to_asset(table, asset)],
                      outputs={f"ccdc_training_asset{sfx}": asset})


def step_annual_maps(session: Session, first_year: int = 2013, last_year: int = 2025, trees: int = 300,
                     vars_split: int = 7, majority: bool = True, thin_days: int = 0,
                     export_to_drive: bool = True) -> StepResult:
    """Check the classifier on held-out points, then map every season and export the stack."""
    import ee

    _complete_season(last_year)
    region = session.region()
    crs = session.projection()
    sfx = _suffix(thin_days)
    table = ee.FeatureCollection(session.output(f"ccdc_training_asset{sfx}") or
                                 session.asset(f"hls_ccdc_training{sfx}")).filter(
        ee.Filter.notNull(ccdc_mod.FEATURE_NAMES))
    ccdc_img = ee.Image(session.output(f"ccdc_asset{sfx}") or session.asset(f"hls_ccdc{sfx}"))
    years = list(range(int(first_year), int(last_year) + 1))
    stack = mapping.annual_stack(table, ccdc_img, region, crs, years, trees, vars_split, majority=majority)
    stack = stack.set({"first_year": years[0], "last_year": years[-1], "season": "Apr Y - Mar Y+1",
                       "thin_days": int(thin_days)})
    asset = session.asset(f"hls_land_system_stack{sfx}")
    tr = [30, 0, 0, 0, -30, 0]
    tasks = [ee_utils.export_image_to_asset(stack, asset, region, crs, crs_transform=tr)]
    if export_to_drive:
        tasks.append(ee_utils.export_image_to_drive(stack, f"{session.study_name}_hls_land_system_stack"
                                                    f"_{years[0]}_{years[-1]}{sfx}", session.drive_folder, region,
                                                    crs, crs_transform=tr))
    check = {}
    try:
        cms = mapping.held_out_check(table, trees, vars_split)
        check = {k: round(float(cm.accuracy().getInfo()) * 100, 1) for k, cm in cms.items()}
    except Exception:
        pass
    msg = "Stack export started. "
    if check:
        msg += ("Held-out training points classified correctly: "
                + ", ".join(f"{k.replace('_', ' ')} {v}%" for k, v in check.items())
                + " (a check of the classifier, not the map accuracy).")
    layers = [ee_utils.land_system_layer(stack.select(f"ls_{y}"), f"Land systems {y}{sfx}")
              for y in (years[0], years[-1])]
    return StepResult(message=msg, tasks=tasks, layers=layers,
                      outputs={f"stack_asset{sfx}": asset, "years": years, f"held_out_check{sfx}": check})


def step_transitions(session: Session, time_points: list[int] = (2013, 2017, 2021, 2025),
                     thin_days: int = 0) -> StepResult:
    """Transition matrices between the time points and class areas, from the saved stack."""
    import ee

    region = session.region()
    crs = session.projection()
    sfx = _suffix(thin_days)
    stack = ee.Image(session.output(f"stack_asset{sfx}") or session.asset(f"hls_land_system_stack{sfx}"))
    tp = [int(y) for y in time_points]
    pairs = list(zip(tp[:-1], tp[1:]))
    fc = mapping.transition_counts(stack, region, crs, pairs)
    path, task = ee_utils.table_or_export(fc, session.file(f"{session.study_name}_transitions{sfx}.csv"),
                                          session.drive_folder,
                                          ["interval", "year_start", "year_end", "from_class", "to_class",
                                           "pixels", "area_km2"])
    layers = [ee_utils.land_system_layer(stack.select(f"ls_{y}"), f"Land systems {y}{sfx}") for y in tp]
    layers.append(ee_utils.tile_layer(stack.select(f"ls_{tp[-2]}").neq(stack.select(f"ls_{tp[-1]}")).selfMask(),
                                      {"palette": ["000000"]}, f"Changed {tp[-2]}→{tp[-1]}{sfx}"))
    return StepResult(message="Transition matrices ready." if path else "Transition table sent to Drive.",
                      tables={f"transitions{sfx}": path} if path else {}, tasks=[task] if task else [],
                      layers=layers, outputs={f"transitions_csv{sfx}": path, "time_points": tp})


def _ia_from_csv(path: str) -> ia.IntensityResult:
    df = pd.read_csv(path)
    return ia.intensity_analysis(ia.matrices_from_table(df, config.class_codes()), config.class_names(short=True))


def step_intensity(session: Session, transitions_csv: str = "", thin16_csv: str = "") -> StepResult:
    """Intensity Analysis at interval, category and transition level, with hypothetical errors."""
    path = transitions_csv or session.output("transitions_csv")
    if not path or not Path(path).exists():
        raise ValueError("No transition table: run the transitions step or give 'transitions_csv'.")
    res = _ia_from_csv(path)
    name = session.study_name
    xlsx = session.file(f"{name}_intensity_analysis.xlsx")
    res.to_excel(xlsx)
    files = {"intensity_workbook": str(xlsx)}
    tables = {}
    for lvl in ("interval", "category", "transition"):
        p = session.file(f"{name}_ia_{lvl}.csv")
        getattr(res, lvl).round(4).to_csv(p, index=False)
        tables[f"ia_{lvl}"] = str(p)
    try:
        fig = session.file(f"{name}_ia_interval.png")
        ia.plot_interval(res, fig)
        files["interval_figure"] = str(fig)
        for label in res.interval["interval"]:
            f = session.file(f"{name}_ia_category_{label.replace('–', '_')}.png")
            ia.plot_category(res, label, f)
            files[f"category_figure_{label}"] = str(f)
    except Exception:
        pass
    message = ia.summary_text(res)
    thin = thin16_csv or session.output("transitions_csv_thin16")
    if thin and Path(thin).exists():
        cmp = ia.compare_runs(res, _ia_from_csv(thin))
        p = session.file(f"{name}_ia_main_vs_thin16.csv")
        cmp.to_csv(p, index=False)
        tables["robustness_comparison"] = str(p)
        s = cmp.groupby("level")["agree"].agg(["sum", "count"])
        message += "\nOne image per 16 days gives the same verdict for " + ", ".join(
            f"{int(r['sum'])} of {int(r['count'])} {lvl} results" for lvl, r in s.iterrows()) + "."
    return StepResult(message=message, tables=tables, files=files,
                      outputs={"intensity_workbook": str(xlsx), "ia_category_csv": tables["ia_category"]})


def step_accuracy_sample(session: Session, years: list[int] = (2017, 2025), n_per_class: int = 30,
                         exclude_m: int = 0, n_labellers: int = 1, seed: int = 42, thin_days: int = 0) -> StepResult:
    """Stratified random accuracy sample of the annual maps (FULL and BLIND copies)."""
    import ee

    from ..accuracy import sampling

    region = session.region()
    crs = session.projection()
    sfx = _suffix(thin_days)
    stack = ee.Image(session.output(f"stack_asset{sfx}") or session.asset(f"hls_land_system_stack{sfx}"))
    yrs = [int(y) for y in years]
    maps = {y: stack.select(f"ls_{y}") for y in yrs}
    exclude = None
    if exclude_m:
        exclude = ee.FeatureCollection(session.output("hls_reference_points_asset") or
                                       session.asset("hls_reference_points"))
    full, blind = sampling.stratified_sample(maps, region, 30, n_per_class, seed, exclude, exclude_m or 100,
                                             n_labellers, projection=grid(crs))
    full_id, blind_id = session.asset(f"hls_accuracy_sample{sfx}_FULL"), session.asset(f"hls_accuracy_sample{sfx}_BLIND")
    tasks = [ee_utils.export_table_to_asset(full, full_id), ee_utils.export_table_to_asset(blind, blind_id),
             ee_utils.export_table_to_drive(full, f"{session.study_name}_hls_accuracy_sample{sfx}_FULL",
                                            session.drive_folder)]
    strata_path, task = ee_utils.table_or_export(sampling.strata_counts(maps, region, 30),
                                                 session.file(f"{session.study_name}_hls_strata_pixels{sfx}.csv"),
                                                 session.drive_folder, ["year", "class_code", "pixels"])
    if task:
        tasks.append(task)
    from ..accuracy.steps import sample_points_layer

    vectors = sample_points_layer(session, blind, f"Accuracy sample{sfx} (blind, to label)",
                                  f"{session.study_name}_hls_accuracy_sample{sfx}_points.geojson")
    return StepResult(message=(f"{n_per_class} random pixels per mapped class in {', '.join(map(str, yrs))}. "
                               "The points are on the map (without the map class). Interpreters label the BLIND "
                               "copy without seeing the map class."),
                      tasks=tasks, tables={"strata_pixels": strata_path} if strata_path else {}, vectors=vectors,
                      outputs={"accuracy_full_asset": full_id, "accuracy_blind_asset": blind_id,
                               "strata_csv": strata_path, "pixel_km2": 0.0009})


def step_hypothetical_errors(session: Session, transitions_csv: str = "", accuracy_by_class_csv: str = ""
                             ) -> StepResult:
    """Could map errors have produced the category results? Hypothetical vs measured errors."""
    from ..accuracy.estimators import AccuracyResult

    path = transitions_csv or session.output("transitions_csv")
    acc = accuracy_by_class_csv or session.output("accuracy_by_class_csv", theme="landchange")
    if not path or not acc:
        raise ValueError("Needs the transition table and the accuracy-by-class table (run the accuracy steps).")
    res = _ia_from_csv(path)
    cls = pd.read_csv(acc)
    accuracy = {int(y): AccuracyResult(0, 0, None, None, g.sort_values("class_code").reset_index(drop=True))
                for y, g in cls.groupby("year")}
    cmp = ia.compare_with_accuracy(res.category, accuracy, config.class_names(short=True))
    out = session.file(f"{session.study_name}_hypothetical_vs_measured_errors.csv")
    cmp.round(2).to_csv(out, index=False)
    held = int(cmp["result_holds"].sum())
    return StepResult(message=(f"{held} of {len(cmp)} category results hold: the measured map error is smaller "
                               "than the error that would be needed to create them."),
                      tables={"hypothetical_vs_measured": str(out)})


def step_corroboration_sample(session: Session, intervals: str = "2017-2021, 2021-2025",
                              points_per_stratum: int = 1500, seed: int = 42) -> StepResult:
    """Sample the four change strata with independent evidence (needs both runs' stacks)."""
    import ee

    region = session.region()
    crs = session.projection()
    every = ee.Image(session.output("stack_asset") or session.asset("hls_land_system_stack"))
    thin = ee.Image(session.output("stack_asset_thin16") or session.asset("hls_land_system_stack_thin16"))
    proj = grid(crs)
    tasks, tables = [], {}
    for iv in [x.strip() for x in intervals.split(",") if x.strip()]:
        a, b = (int(v) for v in iv.split("-"))
        pts = corr.sample(every, thin, a, b, region, proj, points_per_stratum, seed)
        tasks.append(ee_utils.export_table_to_drive(pts, f"{session.study_name}_corroboration_{a}_{b}",
                                                    session.drive_folder))
        path, task = ee_utils.table_or_export(corr.strata_areas(every, thin, a, b, region, crs),
                                              session.file(f"{session.study_name}_corroboration_strata_area_{a}_{b}.csv"),
                                              session.drive_folder, ["stratum", "area_km2"])
        if path:
            tables[f"strata_area_{a}_{b}"] = path
        if task:
            tasks.append(task)
    return StepResult(message=("Sample exports started (Google Drive). Download the CSVs into the outputs folder, "
                               "then run the corroboration analysis."), tasks=tasks, tables=tables,
                      outputs={"corroboration_intervals": intervals})


def step_corroboration(session: Session, samples_folder: str = "", n_boot: int = 1000) -> StepResult:
    """Corroboration rates per stratum and the corroborated change area with 95% CI."""
    folder = Path(samples_folder or session.file("x").parent)
    name = session.study_name
    intervals = [x.strip() for x in (session.output("corroboration_intervals") or "2017-2021, 2021-2025").split(",")]
    samples, areas = {}, {}
    for iv in intervals:
        a, b = iv.split("-")
        s = folder / f"{name}_corroboration_{a}_{b}.csv"
        ar = folder / f"{name}_corroboration_strata_area_{a}_{b}.csv"
        if not s.exists() or not ar.exists():
            raise ValueError(f"Missing {s.name} or {ar.name} in {folder}.")
        samples[iv] = pd.read_csv(s)
        areas[iv] = pd.read_csv(ar).set_index("stratum")["area_km2"]
    res = corr.analyse(samples, areas, n_boot=int(n_boot))
    out = session.file(f"{name}_corroboration.csv")
    res.table.round(3).to_csv(out, index=False)
    main = res.table[res.table["rule"].str.startswith("change")]
    msg = "; ".join(f"{r['interval']}: stable {r['stable_rate_pct']:.1f}% vs changed-in-both {r['both_rate_pct']:.1f}% "
                    f"confirmed; {r['corroborated_km2']:.1f} km² corroborated ({r['ci95_low_km2']:.1f}–"
                    f"{r['ci95_high_km2']:.1f}) of {r['mapped_every_km2']:.1f} km² mapped"
                    for _, r in main.iterrows())
    return StepResult(message=msg, tables={"corroboration": str(out)})


def step_labelling_app(session: Session, points_asset: str = "", n_labellers: int = 1) -> StepResult:
    """Write the blind reference-labelling app (Earth Engine Code Editor) for the sample."""
    from ..accuracy.steps import step_labelling_app as _app

    return _app(session, points_asset, n_labellers, theme="landchange")


def step_own_points(session: Session, points: str = "", class_field: str = "", year_field: str = "",
                    year: int = 0, id_field: str = "", thin_days: int = 0) -> StepResult:
    """Use your own reference points: read the class of the annual maps at each point."""
    import ee

    from ..accuracy.steps import step_own_points as _own

    if not points:
        raise ValueError("Give the points: an Earth Engine asset, a CSV with lon/lat, or a vector file.")
    sfx = _suffix(thin_days)
    stack = ee.Image(session.output(f"stack_asset{sfx}") or session.asset(f"hls_land_system_stack{sfx}"))
    return _own(session, lambda y: stack.select(f"ls_{y}"), 30, "landchange", points, class_field, year_field,
                year, id_field)


def step_accuracy(session: Session, sample: str = "stratified", labels: str = "", full: str = "",
                  strata_csv: str = "") -> StepResult:
    """Accuracy of the maps: Olofsson et al. (2014) for the stratified sample, sample counts for own points."""
    from ..accuracy.steps import step_estimates

    return step_estimates(session, labels, full, strata_csv, sample=sample, theme="landchange")
