"""Theme 2 — annual land-system maps (30 m, HLS + CCDC) and Intensity Analysis (Paper 2)."""

from __future__ import annotations

from . import Param, Step, Theme, register_theme
from ._common import study_area_step

M = "savana.landchange.steps"
THIN = Param("thin_days", "Images used", "choice", 0,
             "0 = every clear image (main run); 16 = at most one clear image per 16 days (robustness run)",
             choices=[0, 16])

THEME = Theme(
    id="landchange",
    order=20,
    title="2 · Annual land-system change (30 m) and Intensity Analysis",
    description=("Every clear Harmonized Landsat–Sentinel-2 observation is summarised by CCDC into segments; "
                 "43 segment features classify each season (April–March) into the six land systems. "
                 "Intensity Analysis then tests where change is fast, active or targeted, and whether map "
                 "errors could explain it. A 16-day run and independent evidence check the result."),
    reference=("Paper 2 — Lartey, D., Aplin, P. & Amoako, E. Annual land-system change in a West African savanna "
               "protected area: HLS-CCDC mapping and Intensity Analysis, 2013–2025 (working title). In revision."),
    steps=[
        study_area_step("landchange"),
        Step(
            id="landchange.training_points", number="1", title="Training points from the 10 m maps",
            summary="Points where the earlier 10 m land-system maps are pure within a 30 m cell and unchanged.",
            method=("Each 10 m map is aggregated to the 30 m HLS grid; a cell is kept when all its 10 m pixels "
                    "have one class and that class is the same in every label year. 200 points per class, "
                    "each with a random group value for a grouped 70/30 check."),
            run=f"{M}:step_training_points",
            params=[Param("label_maps", "10 m label maps", "str", "",
                          "Asset pattern with {year}; empty = maps of theme 1 in this session. "
                          "Paper 2 (Kogyae) used projects/ee-desmond/assets/Kogyae/land_system_{year}"),
                    Param("label_years", "Label years", "years", [2019, 2021, 2024]),
                    Param("points_per_class", "Points per class", "int", 200),
                    Param("exclude_assets", "Keep away from (assets)", "str", "",
                          "Comma-separated point assets, e.g. accuracy samples"),
                    Param("exclude_m", "Distance (m)", "int", 100)],
            outputs="Asset hls_reference_points."),
        Step(
            id="landchange.ccdc", number="2", title="CCDC on every clear HLS image",
            summary="Continuous Change Detection and Classification fits each pixel's history as segments.",
            method=("HLS L30 + S30, Fmask (cloud, shadow, snow, water adjacent; high aerosol) removed. Bands "
                    "GREEN, RED, NIR, SWIR1, SWIR2, NDVI, NDMI, NBR. CCDC: minObservations 8, chi² 0.99, "
                    "minNumOfYearsScaler 1.33, lambda 20 (scaled ×10 000), tmask GREEN/SWIR2."),
            run=f"{M}:step_ccdc",
            params=[Param("start", "Start date", "str", "2013-04-01"),
                    Param("end", "End date", "str", "", "Empty = today"), THIN],
            outputs="Asset hls_ccdc (or hls_ccdc_thin16).", long_running=True),
        Step(
            id="landchange.training_table", number="3", title="Segment features at the training points",
            summary="The 43 CCDC features of each training season at each point.",
            method=("Features of the segment active mid-season: harmonic means in wet and dry season, "
                    "amplitudes, slopes and RMSE (seasons April–March). Landsat-only CCDC is added for "
                    "2019–2021 so the classifier also learns the pre-Sentinel-2 look."),
            run=f"{M}:step_training_table",
            params=[Param("train_years", "Training seasons", "years", [2019, 2020, 2021, 2022, 2023, 2024]),
                    Param("landsat_only_years", "Landsat-only seasons", "years", [2019, 2020, 2021]), THIN],
            outputs="Asset hls_ccdc_training.", requires=["landchange.training_points", "landchange.ccdc"],
            long_running=True),
        Step(
            id="landchange.annual_maps", number="4", title="Annual maps",
            summary="Classify every season and export one stack (band ls_<year>).",
            method=("Random forest 300 trees, 7 variables per split; held-out 30% of point groups checks it. "
                    "3×3 majority filter; only pixels mapped in every season are kept."),
            run=f"{M}:step_annual_maps",
            params=[Param("first_year", "First season", "int", 2013), Param("last_year", "Last season", "int", 2025),
                    Param("trees", "Trees", "int", 300), Param("vars_split", "Variables per split", "int", 7),
                    Param("majority", "3×3 majority filter", "bool", True), THIN,
                    Param("export_to_drive", "Also export GeoTIFF to Drive", "bool", True)],
            outputs="Asset hls_land_system_stack (+ GeoTIFF).", requires=["landchange.training_table"],
            long_running=True),
        Step(
            id="landchange.transitions", number="5", title="Transition matrices",
            summary="Area changing from each class to each other class between the time points.",
            method="Pixel counts of every from→to pair, per interval, on the 30 m grid.",
            run=f"{M}:step_transitions",
            params=[Param("time_points", "Time points", "years", [2013, 2017, 2021, 2025]), THIN],
            outputs="Transition table (CSV), maps of the time points.", requires=["landchange.annual_maps"]),
        Step(
            id="landchange.intensity", number="6", title="Intensity Analysis",
            summary="Is change fast or slow, which classes are active, which transitions are targeted?",
            method=("Aldwaik & Pontius (2012) interval, category and transition levels, with the minimum "
                    "hypothetical error that would overturn each result (Aldwaik & Pontius, 2013). If the "
                    "16-day transitions exist, the verdicts of both runs are compared."),
            run=f"{M}:step_intensity", earth_engine=False,
            params=[Param("transitions_csv", "Transition table", "file", "", "Empty = from step 5"),
                    Param("thin16_csv", "16-day transition table", "file", "", "Empty = from step 5 (16-day run)")],
            outputs="Intensity workbook, CSV per level, figures.", requires=["landchange.transitions"]),
        Step(
            id="landchange.accuracy_sample", number="7", title="Accuracy sample",
            summary="Stratified random pixels of two years for an independent accuracy assessment.",
            method="Strata = mapped classes; 30 per class in 2017 and 2025 (360 points).",
            run=f"{M}:step_accuracy_sample",
            params=[Param("years", "Years", "years", [2017, 2025]), Param("n_per_class", "Per class", "int", 30),
                    Param("exclude_m", "Distance to training points (m, 0 = none)", "int", 0),
                    Param("n_labellers", "Interpreters", "int", 1), Param("seed", "Random seed", "int", 42)],
            outputs="Assets hls_accuracy_sample_FULL / _BLIND, mapped pixels per class.",
            requires=["landchange.annual_maps"]),
        Step(
            id="landchange.labelling_app", number="8", title="Blind labelling app",
            summary="Earth Engine app to label the sample without seeing the map class.",
            method="Interpreters label from very-high-resolution imagery and Sentinel-2 of the point's year.",
            run=f"{M}:step_labelling_app", earth_engine=False,
            params=[Param("points_asset", "BLIND sample asset", "asset", "", "Empty = from step 7"),
                    Param("n_labellers", "Interpreters", "int", 1)],
            outputs="JavaScript file for the Earth Engine Code Editor.", requires=["landchange.accuracy_sample"]),
        Step(
            id="landchange.own_points", number="8b", title="Or: your own reference points",
            summary="Use reference points you already have (field data, another project) instead of, or besides, the sample.",
            method=("The map class is read at each point (30 m annual maps). Points can be an Earth Engine asset, a CSV with "
                    "lon/lat, or a vector file, with a field holding the reference class (code 1–6 or class name) "
                    "and the year. If the points are not a stratified random sample of the map, the accuracy step "
                    "reports sample-count accuracy and no area estimates."),
            run=f"{M}:step_own_points",
            params=[Param("points", "Reference points", "file", "", "Asset ID, CSV with lon/lat, or GeoJSON/Shapefile/GeoPackage"),
                    Param("class_field", "Class field", "str", "", "Empty = ref_class, ref_code, class or landSystem"),
                    Param("year_field", "Year field", "str", "", "Field with the year of each point"),
                    Param("year", "…or one year for all points", "int", 0),
                    Param("id_field", "Point ID field", "str", "", "Empty = numbered R0001 …"), THIN],
            outputs="Map layer of the points; labels and map class (CSV) for the accuracy step.",
            requires=["landchange.annual_maps"]),
        Step(
            id="landchange.accuracy", number="9", title="Accuracy and area estimates",
            summary="Overall, user's and producer's accuracy, and error-adjusted areas with 95% intervals.",
            method=("Stratified sample (steps 7–8): estimators of Olofsson et al. (2014), per year, with areas. "
                    "Own points (step 8b): accuracy from the sample counts, without areas. The FULL sample and "
                    "the mapped pixels are taken from step 7 automatically."),
            run=f"{M}:step_accuracy", earth_engine=False,
            params=[Param("sample", "Reference data", "choice", "stratified", choices=["stratified", "own points"]),
                    Param("labels", "Labels: CSV, folder or asset", "file", "",
                          "Interpreters' CSVs (file or folder) or an asset/asset folder with the saved labels; "
                          "empty for own points"),
                    Param("full", "FULL sample (CSV or asset)", "file", "", "Empty = the asset of step 7"),
                    Param("strata_csv", "Mapped pixels per class (CSV)", "file", "", "Empty = from step 7")],
            outputs="Accuracy workbook.", requires=["landchange.accuracy_sample"]),
        Step(
            id="landchange.hypothetical_errors", number="10", title="Could map errors explain the results?",
            summary="Compares each category result's minimum hypothetical error with the measured map error.",
            method=("Gains are judged on the end-year map, losses on the start-year map; commission = 100 − "
                    "user's accuracy, omission = 100 − producer's accuracy. A result holds when the measured "
                    "error is smaller than the hypothetical error."),
            run=f"{M}:step_hypothetical_errors", earth_engine=False,
            params=[Param("transitions_csv", "Transition table", "file", "", "Empty = from step 5"),
                    Param("accuracy_by_class_csv", "Accuracy by class", "file", "", "Empty = from step 9")],
            outputs="Table of hypothetical vs measured errors.",
            requires=["landchange.intensity", "landchange.accuracy"]),
        Step(
            id="landchange.corroboration_sample", number="11", title="Independent evidence: sample",
            summary="Points in four strata (stable; changed in both runs; every-image only; 16-day only).",
            method=("Needs the stacks of both runs (steps 2–4 with 0 and 16). At each point: Dynamic World "
                    "woody and anthropogenic probability, Sentinel-1 VH (dry season), Hansen forest loss."),
            run=f"{M}:step_corroboration_sample",
            params=[Param("intervals", "Intervals", "str", "2017-2021, 2021-2025"),
                    Param("points_per_stratum", "Points per stratum", "int", 1500)],
            outputs="Sample CSVs (Drive) and stratum areas.", requires=["landchange.annual_maps"]),
        Step(
            id="landchange.corroboration", number="12", title="Independent evidence: analysis",
            summary="How much of the mapped change is supported by data the classifier never used?",
            method=("A point is corroborated when ≥ 2 of 4 indicators change beyond the 5th/95th percentile of "
                    "stable points (Hansen loss counts as one). Rates of single-run strata are scaled between "
                    "the stable and changed-in-both rates and applied to their areas; 1 000 bootstrap draws."),
            run=f"{M}:step_corroboration", earth_engine=False,
            params=[Param("samples_folder", "Folder with the sample CSVs", "file", "", "Empty = outputs folder"),
                    Param("n_boot", "Bootstrap draws", "int", 1000)],
            outputs="Corroboration table (rates, corroborated area with 95% CI).",
            requires=["landchange.corroboration_sample"]),
    ],
)

register_theme(THEME)
