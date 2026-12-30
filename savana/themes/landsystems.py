"""Theme 1 — land-system classification and change (Paper 1)."""

from __future__ import annotations

from . import Param, Step, Theme, register_theme
from ._common import study_area_step

M = "savana.landsystems.steps"
YEARS = "years"

THEME = Theme(
    id="landsystems",
    order=10,
    title="1 · Land systems (10 m) and their change",
    description=("Six savanna land systems mapped at 10 m from Google satellite embeddings and Sentinel-2 "
                 "phenology, trained on automatic (weak) labels, for several epochs; then class areas, change, "
                 "transitions and a rainfall-use-efficiency test of whether change is structural."),
    reference=("Paper 1 — Lartey, D., Aplin, P. & Amoako, E. Satellite Embeddings and Phenological Indices improve "
               "Land System Classification and Change Detection in Savanna Protected Areas. In revision."),
    steps=[
        study_area_step("landsystems"),
        Step(
            id="landsystems.canopy_cover", number="1", title="Tree and woody cover from canopy height",
            summary="Share of each 10 m pixel covered by trees (≥ 5 m) and woody plants (≥ 2 m).",
            method=("Meta/WRI 1 m global canopy height is thresholded at 5 m and 2 m and averaged to 10 m. "
                    "Exported once as an asset because it is slow to compute."),
            run=f"{M}:step_canopy_cover", params=[Param("scale", "Pixel size (m)", "int", 10)],
            outputs="Asset canopy_cover_10m (bands tree, woody).", long_running=True),
        Step(
            id="landsystems.weak_labels", number="2", title="Automatic training labels (preview)",
            summary="Where the open datasets agree, a pixel gets a land-system label; elsewhere none.",
            method=("Rules combine tree/woody cover, Dynamic World annual mean probabilities (trees, shrub, "
                    "grass, crops, built, bare, flooded) and the MERIT Hydro riparian zone (HAND ≤ 3 m within "
                    "100 m of a stream draining ≥ 1 km²). A label is kept only if it equals the 3×3 majority."),
            run=f"{M}:step_weak_labels",
            params=[Param("train_years", "Training years", YEARS, [2017, 2024]),
                    Param("tree_core", "Tree cover for Core Woodland", "float", 0.40),
                    Param("tree_open_min", "Minimum tree cover for Open Woodland", "float", 0.20),
                    Param("anthro_p", "Dynamic World crops+built+bare for Anthropogenic", "float", 0.35)],
            outputs="Map layers of the labels, tree cover and riparian zone.", requires=["landsystems.canopy_cover"]),
        Step(
            id="landsystems.classify", number="3", title="Classify the epochs",
            summary="One random forest, trained on labelled pixels of the training years, maps every epoch.",
            method=("Inputs: 64 AlphaEarth embedding bands + 14 Sentinel-2 phenology bands (Cloud Score+ ≥ 0.60). "
                    "Training points are drawn per land system × embedding cluster (20 k-means clusters, "
                    "10 per stratum, ≤ 200 per class and year). Random forest 300 trees; 3×3 majority filter."),
            run=f"{M}:step_classify",
            params=[Param("epochs", "Epochs to map", YEARS, [2017, 2019, 2021, 2024]),
                    Param("train_years", "Training years", YEARS, [2017, 2024]),
                    Param("n_clusters", "Embedding clusters", "int", 20),
                    Param("n_per_stratum", "Points per class × cluster", "int", 10),
                    Param("max_per_class", "Max points per class and year", "int", 200),
                    Param("use_phenology", "Add phenology bands", "bool", True),
                    Param("trees", "Random forest trees", "int", 300),
                    Param("tag", "Version tag", "str", "v5"),
                    Param("export_to_drive", "Also export GeoTIFFs to Drive", "bool", False)],
            outputs="Assets ls_<tag>_<year> and training_points_<tag>.",
            requires=["landsystems.weak_labels"], long_running=True),
        Step(
            id="landsystems.change", number="4", title="Areas, change and rainfall use efficiency",
            summary="Class areas per epoch, conservative change, transitions, and structural vs rainfall-driven change.",
            method=("Conservative change: the two first epochs agree, the two last agree, and they differ. "
                    "Rainfall use efficiency (annual NDVI integral / CHIRPS rain): a coefficient of variation "
                    "below the threshold marks change as structural rather than driven by rainfall."),
            run=f"{M}:step_change",
            params=[Param("epochs", "Epochs (exactly 4)", YEARS, [2017, 2019, 2021, 2024]),
                    Param("tag", "Version tag", "str", "v5"),
                    Param("rue_cv_threshold", "RUE CV threshold", "float", 0.15)],
            outputs="Tables (class areas, change summary, transitions, RUE by year) and change layers.",
            requires=["landsystems.classify"]),
        Step(
            id="landsystems.accuracy_sample", number="5", title="Accuracy sample",
            summary="Independent stratified random points for accuracy assessment, away from training points.",
            method=("Strata = mapped classes; n points per class and year; ≥ 100 m from any training point. "
                    "Points are spread over interpreters and every 4th point is labelled twice."),
            run=f"{M}:step_accuracy_sample",
            params=[Param("sample_years", "Years", YEARS, [2017, 2024]),
                    Param("tag", "Version tag", "str", "v5"),
                    Param("n_per_class", "Points per class and year", "int", 50),
                    Param("exclude_m", "Distance to training points (m)", "int", 100),
                    Param("n_labellers", "Interpreters", "int", 15),
                    Param("double_every", "Double-label every n-th point", "int", 4),
                    Param("seed", "Random seed", "int", 2026)],
            outputs="Assets accuracy_sample_<tag>_FULL / _BLIND and mapped pixels per class (CSV).",
            requires=["landsystems.classify"]),
        Step(
            id="landsystems.labelling_app", number="6", title="Blind labelling app",
            summary="An Earth Engine app in which interpreters label the points without seeing the map.",
            method=("Each interpreter picks their number and labels their points from very-high-resolution "
                    "imagery of the point's year, Sentinel-2 dry/wet season images and the NDVI curve."),
            run=f"{M}:step_labelling_app", earth_engine=False,
            params=[Param("points_asset", "BLIND sample asset", "asset", "", "Empty = from step 5"),
                    Param("n_labellers", "Interpreters", "int", 15)],
            outputs="JavaScript file to paste in the Earth Engine Code Editor.",
            requires=["landsystems.accuracy_sample"]),
        Step(
            id="landsystems.accuracy", number="7", title="Accuracy and area estimates",
            summary="Overall, user's and producer's accuracy and error-adjusted areas with 95% intervals.",
            method="Stratified estimators of Olofsson et al. (2014), per year.",
            run=f"{M}:step_accuracy", earth_engine=False,
            params=[Param("labels_csv", "Interpreters' CSVs (file or folder)", "file", ""),
                    Param("full_csv", "FULL sample CSV (with map class)", "file", ""),
                    Param("strata_csv", "Mapped pixels per class (CSV)", "file", "", "Empty = from step 5")],
            outputs="Accuracy workbook (error matrices, class accuracies, areas).",
            requires=["landsystems.labelling_app"]),
    ],
)

register_theme(THEME)
