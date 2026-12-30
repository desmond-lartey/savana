"""Step functions of the land-systems theme (Paper 1).

Each takes the :class:`~savana.session.Session` and keyword parameters and
returns a :class:`~savana.session.StepResult`. Heavy results are exported as
Earth Engine assets (as in the paper's scripts); later steps read them.
"""

from __future__ import annotations

from .. import config, ee_utils
from ..session import Session, StepResult
from . import change as change_mod
from . import classify as classify_mod
from .labels import LabelRules, canopy_cover, riparian_zone, weak_labels


def _map_assets(session: Session, epochs, tag) -> dict[int, str]:
    found = session.output("map_assets") or {}
    return {int(y): found.get(str(y)) or found.get(y) or session.asset(f"ls_{tag}_{y}") for y in epochs}


def step_canopy_cover(session: Session, scale: int = 10) -> StepResult:
    """Export tree and woody cover (10 m) from the 1 m canopy height map as an asset."""
    region = session.region()
    crs = session.projection()
    from ..ee_init import ensure_asset_folder

    ensure_asset_folder(session.asset_root)
    asset = session.asset("canopy_cover_10m")
    if ee_utils.asset_exists(asset):
        return StepResult(message=f"Canopy cover already exists: {asset}", outputs={"canopy_cover_asset": asset})
    task = ee_utils.export_image_to_asset(canopy_cover(region, crs, scale), asset, region, crs, scale=scale,
                                          pyramiding="mean")
    return StepResult(
        message=("Started the export of tree (>= 5 m) and woody (>= 2 m) cover per 10 m pixel. "
                 "Wait until the task has finished before running step 3."),
        tasks=[task], outputs={"canopy_cover_asset": asset})


def step_weak_labels(session: Session, train_years: list[int] = (2017, 2024), tree_core: float = 0.40,
                     tree_open_min: float = 0.20, anthro_p: float = 0.35) -> StepResult:
    """Show the automatic training labels of the training years, the riparian zone and tree cover."""
    import ee

    region = session.region()
    cover = ee.Image(session.output("canopy_cover_asset") or session.asset("canopy_cover_10m"))
    rules = LabelRules(tree_core=tree_core, tree_open_min=tree_open_min, anthro_p=anthro_p)
    layers = [ee_utils.tile_layer(cover.select("tree").clip(region), {"min": 0, "max": 0.8,
                                  "palette": ["ffffcc", "006837"]}, "Tree cover >= 5 m (canopy height)"),
              ee_utils.tile_layer(riparian_zone(rules).selfMask().clip(region), {"palette": ["00ffff"]},
                                  "Riparian zone (HAND <= 3 m, <= 100 m from a stream)")]
    for y in train_years:
        layers.append(ee_utils.land_system_layer(weak_labels(int(y), region, cover, rules),
                                                 f"Automatic labels {y} (training pool)"))
    return StepResult(message=("Labels are only given where canopy height, Dynamic World and MERIT Hydro agree "
                               "and the pixel matches its 3×3 neighbourhood; empty areas get no label."),
                      layers=layers, outputs={"label_rules": rules.as_dict()})


def step_classify(session: Session, epochs: list[int] = (2017, 2019, 2021, 2024),
                  train_years: list[int] = (2017, 2024), n_clusters: int = 20, n_per_stratum: int = 10,
                  max_per_class: int = 200, use_phenology: bool = True, trees: int = 300, tag: str = "v5",
                  export_to_drive: bool = False, seed: int = 42) -> StepResult:
    """Train one random forest on weak labels and export a land-system map for every epoch."""
    import ee

    region = session.region()
    crs = session.projection()
    cover = ee.Image(session.output("canopy_cover_asset") or session.asset("canopy_cover_10m"))
    rules = LabelRules(**(session.output("label_rules") or {}))
    train_years = [int(y) for y in train_years]
    clusterer = classify_mod.embedding_clusterer(region, train_years, n_clusters, seed)
    samples, bands = classify_mod.training_samples(region, cover, train_years, clusterer, n_per_stratum,
                                                   max_per_class, seed=seed, use_phenology=use_phenology,
                                                   rules=rules)
    rf = classify_mod.train(samples, bands, trees, use_phenology, seed)
    tasks, assets, layers = [], {}, []
    for y in epochs:
        y = int(y)
        img = classify_mod.map_year(rf, y, region, use_phenology, tag)
        asset = session.asset(f"ls_{tag}_{y}")
        assets[y] = asset
        tasks.append(ee_utils.export_image_to_asset(img, asset, region, crs, scale=10))
        if export_to_drive:
            tasks.append(ee_utils.export_image_to_drive(img, f"{session.study_name}_ls_{tag}_{y}",
                                                        session.drive_folder, region, crs, scale=10))
        if y == max(int(e) for e in epochs):
            layers.append(ee_utils.land_system_layer(img, f"Land systems {y} (preview)"))
    points_asset = session.asset(f"training_points_{tag}")
    tasks.append(ee_utils.export_table_to_asset(samples.select([config.CLASS_PROPERTY, "year"]), points_asset))
    tasks.append(ee_utils.export_table_to_drive(samples, f"{session.study_name}_training_points_{tag}",
                                                session.drive_folder, ["year", config.CLASS_PROPERTY]))
    return StepResult(
        message=(f"Started {len(epochs)} map exports and the training points. One classifier trained on "
                 f"{', '.join(map(str, train_years))} maps every epoch. The preview is computed on the fly."),
        tasks=tasks, layers=layers,
        outputs={"map_assets": {str(k): v for k, v in assets.items()}, "map_tag": tag, "epochs": list(epochs),
                 "training_points_asset": points_asset})


def step_change(session: Session, epochs: list[int] = (2017, 2019, 2021, 2024), tag: str = "v5",
                rue_cv_threshold: float = 0.15) -> StepResult:
    """Class areas, conservative change, transitions and RUE from the saved maps."""
    import ee

    region = session.region()
    crs = session.projection()
    epochs = [int(y) for y in epochs]
    maps = {y: ee.Image(a).rename("cls") for y, a in _map_assets(session, epochs, tag).items()}
    layers_img = change_mod.change_layers(maps, region, rue_cv_threshold)
    name = session.study_name
    tables, tasks = {}, []
    for key, fc, cols in (
        ("class_areas", change_mod.class_areas(maps, region), ["year", "class_code", "class_name", "mapped_km2"]),
        ("change_summary", change_mod.change_summary(layers_img, region), None),
        ("transitions", change_mod.transition_areas(layers_img, region),
         ["transition", "from_class", "to_class", "area_km2"]),
        ("rue_by_year", change_mod.rue_by_year(epochs, region), ["year", "rue_mean", "rain_mm"]),
    ):
        path, task = ee_utils.table_or_export(fc, session.file(f"{name}_{key}_{tag}.csv"), session.drive_folder, cols)
        if path:
            tables[key] = path
        if task:
            tasks.append(task)
    tasks.append(ee_utils.export_image_to_drive(
        ee.Image.cat([layers_img["conservative"], layers_img["transition"].unmask(0), layers_img["structural"],
                      layers_img["rainfall"]]).toByte(), f"{name}_change_layers_{tag}", session.drive_folder,
        region, crs, scale=10))
    layers = [
        ee_utils.tile_layer(layers_img["conservative"].selfMask(), {"palette": ["8b0000"]}, "Conservative change"),
        ee_utils.tile_layer(layers_img["structural"].selfMask(), {"palette": ["d73027"]}, "Structural change (RUE CV < threshold)"),
        ee_utils.tile_layer(layers_img["rue_cv"].clip(region), {"min": 0, "max": 0.3,
                            "palette": ["1a9641", "ffffbf", "d73027"]}, "RUE coefficient of variation"),
    ] + [ee_utils.land_system_layer(maps[y], f"Land systems {y}") for y in epochs]
    msg = "Tables saved in the outputs folder." if tables else ""
    if tasks:
        msg += " Large tables or images were sent to Google Drive (see tasks)."
    return StepResult(message=msg.strip(), tables=tables, tasks=tasks, layers=layers)


def step_accuracy_sample(session: Session, sample_years: list[int] = (2017, 2024), tag: str = "v5",
                         n_per_class: int = 50, exclude_m: int = 100, n_labellers: int = 15,
                         double_every: int = 4, seed: int = 2026) -> StepResult:
    """Draw the independent stratified random accuracy sample (FULL and BLIND copies)."""
    import ee

    from ..accuracy import sampling

    region = session.region()
    years = [int(y) for y in sample_years]
    maps = {y: ee.Image(a) for y, a in _map_assets(session, years, tag).items()}
    train = session.output("training_points_asset") or session.asset(f"training_points_{tag}")
    full, blind = sampling.stratified_sample(maps, region, 10, n_per_class, seed, ee.FeatureCollection(train),
                                             exclude_m, n_labellers, double_every)
    full_id, blind_id = session.asset(f"accuracy_sample_{tag}_FULL"), session.asset(f"accuracy_sample_{tag}_BLIND")
    tasks = [ee_utils.export_table_to_asset(full, full_id), ee_utils.export_table_to_asset(blind, blind_id),
             ee_utils.export_table_to_drive(full, f"{session.study_name}_accuracy_sample_{tag}_FULL",
                                            session.drive_folder)]
    strata_path, task = ee_utils.table_or_export(sampling.strata_counts(maps, region, 10),
                                                 session.file(f"{session.study_name}_strata_pixels_{tag}.csv"),
                                                 session.drive_folder, ["year", "class_code", "pixels"])
    if task:
        tasks.append(task)
    from ..accuracy.steps import sample_points_layer

    vectors = sample_points_layer(session, blind, "Accuracy sample (blind, to label)",
                                  f"{session.study_name}_accuracy_sample_{tag}_points.geojson")
    return StepResult(
        message=(f"{n_per_class} points per mapped class and year, away from the training points"
                 + (f", spread over {n_labellers} interpreter(s)" if n_labellers else "") + ". The points are on "
                 "the map (without the map class). Share only the BLIND asset with the interpreters; keep FULL "
                 "private."),
        tasks=tasks, tables={"strata_pixels": strata_path} if strata_path else {}, vectors=vectors,
        outputs={"accuracy_full_asset": full_id, "accuracy_blind_asset": blind_id, "strata_csv": strata_path,
                 "pixel_km2": 0.0001})


def step_labelling_app(session: Session, points_asset: str = "", n_labellers: int = 15) -> StepResult:
    """Write the blind reference-labelling app (Earth Engine Code Editor) for the sample."""
    from ..accuracy.steps import step_labelling_app as _app

    return _app(session, points_asset, n_labellers, theme="landsystems")


def step_own_points(session: Session, points: str = "", class_field: str = "", year_field: str = "",
                    year: int = 0, id_field: str = "", tag: str = "v5") -> StepResult:
    """Use your own reference points (field data, another project): read the map class at each point."""
    import ee

    from ..accuracy.steps import step_own_points as _own

    if not points:
        raise ValueError("Give the points: an Earth Engine asset, a CSV with lon/lat, or a vector file.")
    return _own(session, lambda y: ee.Image(_map_assets(session, [y], tag)[y]), 10, "landsystems",
                points, class_field, year_field, year, id_field)


def step_accuracy(session: Session, sample: str = "stratified", labels: str = "", full: str = "",
                  strata_csv: str = "") -> StepResult:
    """Accuracy of the maps: Olofsson et al. (2014) for the stratified sample, sample counts for own points."""
    from ..accuracy.steps import step_estimates

    return step_estimates(session, labels, full, strata_csv, sample=sample, theme="landsystems")
