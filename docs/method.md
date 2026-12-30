# Methods guide: the steps of each theme

Every theme is an ordered list of numbered steps. In QGIS they are the
buttons of the **Workflow** panel; in Python they are `savana.run_step(<id>, session)`;
the AI assistant uses the same steps. The defaults of every step are the
settings of the paper, so running the steps in order with the defaults
reproduces the paper's workflow on a new study area.

Earth Engine steps start **export tasks** and save their results as assets in
your asset folder (as the paper scripts did). Wait until a step's tasks have
finished (Workflow → *Earth Engine tasks*) before running the next one.

!!! note "Step 0 in every theme"
    **Study area and output folders**: the study area (Earth Engine asset or
    local GeoJSON/Shapefile/GeoPackage, optionally one feature by `NAME`), a short
    study name, the asset folder (`projects/<project>/assets/<study>`) and the
    Google Drive folder. Exports use the UTM zone of the study area.

## Theme 1 — Land systems (10 m) and their change (Paper 1)

| Step | What it does | Method (defaults) |
|---|---|---|
| 1 Tree and woody cover | Share of each 10 m pixel with trees ≥ 5 m and woody plants ≥ 2 m | Meta/WRI 1 m canopy height, aggregated to 10 m; exported once |
| 2 Automatic labels (preview) | Shows where the open datasets agree on a land system | Canopy cover + Dynamic World annual mean probabilities + MERIT Hydro riparian zone (HAND ≤ 3 m, ≤ 100 m from streams draining ≥ 1 km²); label kept only if equal to the 3×3 majority. Core Woodland tree cover ≥ 0.40, Open Woodland ≥ 0.20, Anthropogenic p ≥ 0.35 |
| 3 Classify the epochs | One random forest maps every epoch | 64 AlphaEarth embedding bands + 14 Sentinel-2 phenology bands (Cloud Score+ ≥ 0.60); points per land system × 20 embedding clusters (10 each, ≤ 200 per class and year) from 2017 and 2024; 300 trees; 3×3 majority. Epochs 2017, 2019, 2021, 2024 |
| 4 Areas, change, RUE | Class areas, conservative change, transitions; structural vs rainfall-driven change | Conservative change: first two epochs agree, last two agree, and they differ. Rainfall use efficiency = NDVI integral / CHIRPS rain; CV < 0.15 = structural |
| 5 Accuracy sample | Independent stratified random sample, shown on the map (without the map class) | 50 per mapped class, 2017 and 2024, ≥ 100 m from training points; 15 interpreters, every 4th point twice. FULL (with map class, private) and BLIND assets |
| 6 Blind labelling app | Earth Engine app for the interpreters | Labels from very-high-resolution imagery and Sentinel-2 of the point's year; the map class is never shown. Labels are saved to the study's asset folder or exported to Drive |
| 6b Or: your own reference points | Reads the map class at points you already have | Asset, CSV with lon/lat or vector file, with a class field (code or name) and the year |
| 7 Accuracy and areas | Overall/user's/producer's accuracy, error-adjusted areas, 95% CI | Stratified sample: Olofsson et al. (2014); the FULL sample and mapped pixels come from step 5. Own points: sample-count accuracy, no areas. Agreement on double-labelled points is reported |

## Theme 2 — Annual change (30 m) and Intensity Analysis (Paper 2)

| Step | What it does | Method (defaults) |
|---|---|---|
| 1 Training points | Points where the 10 m maps are pure in a 30 m cell and unchanged | Label years 2019, 2021, 2024; 200 per class; random group value for a grouped 70/30 check |
| 2 CCDC | Fits each pixel's history (every clear HLS image) as segments | HLS L30 + S30, Fmask; GREEN, RED, NIR, SWIR1, SWIR2, NDVI, NDMI, NBR; minObservations 8, chi² 0.99, minNumOfYearsScaler 1.33, lambda 20, tmask GREEN/SWIR2 |
| 3 Segment features | 43 features of the segment active in each season at the points | Seasons April–March; training seasons 2019–2024; Landsat-only CCDC added for 2019–2021 |
| 4 Annual maps | One map per season, 2013–2025 | Random forest 300 trees, 7 variables per split; held-out check on 30 % of point groups; 3×3 majority; pixels mapped in every season |
| 5 Transition matrices | Area from each class to each other class | Time points 2013, 2017, 2021, 2025 |
| 6 Intensity Analysis | Interval, category and transition levels | Aldwaik & Pontius (2012); minimum hypothetical errors (Aldwaik & Pontius, 2013); if the 16-day run exists, its verdicts are compared |
| 7 Accuracy sample | Independent stratified random sample, shown on the map | 30 per class in 2017 and 2025 (360 points) |
| 8 Blind labelling app | as in theme 1 | |
| 8b Or: your own reference points | as in theme 1, on the 30 m annual maps | |
| 9 Accuracy and areas | as in theme 1 | |
| 10 Hypothetical vs measured errors | Could map errors explain each category result? | Gains on the end-year map, losses on the start-year map; commission = 100 − UA, omission = 100 − PA |
| 11 Independent evidence: sample | Points in four strata: stable; changed in both runs; every-image only; 16-day only | Needs steps 2–4 run with *Images used* = 0 and = 16. Dynamic World woody and anthropogenic probability, Sentinel-1 VH (dry season), Hansen loss; 1 500 points per stratum |
| 12 Independent evidence: analysis | Share of mapped change supported by data the classifier never used | ≥ 2 of 4 indicators beyond the 5th/95th percentile of stable points (Hansen loss counts as one); single-run strata scaled between the stable and changed-in-both rates; 1 000 bootstrap draws. A separate woody-loss rule (≥ 2 of 3, 10th percentile) is reported too |

**Training labels for Kogyae.** Paper 2 took its training labels from the
earlier 10 m maps (Model D, `projects/ee-desmond/assets/Kogyae/land_system_{year}`),
not from the Paper 1 v5 maps. To reproduce Paper 2, give that pattern in step 1.

**Robustness run.** Steps 2–5 take *Images used*: `0` = every clear image
(main run), `16` = at most one clear image per 16 days. Outputs of the second
run end in `_thin16`.

## Theme 3 — Rainfall products

One step validates CHIRPS, ERA5-Land, GPM IMERG, MERRA-2, PERSIANN-CDR and
TerraClimate against gauges per ecological zone (bias, correlation, RMSE, KGE,
rain-day detection), scores them for applications and writes a decision workbook.

## What is checked automatically

The test suite recomputes, from Paper 2's result tables, the published
overall accuracies (87.3 ± 6.1 % in 2017 and 89.5 ± 5.1 % in 2025), the
Intensity Analysis intervals (0.098, 0.734 and 1.625 %/yr against a uniform
0.819 %/yr), the hypothetical errors of the 2021–2025 gains, the agreement of
the 16-day run (3 of 3 interval and 32 of 36 category verdicts) and the
corroborated change (4.72 km² in 2017–2021 and 14.50 km² in 2021–2025). The
study data are not distributed with the package (see `tests/paper/`).

## References

- Aldwaik, S. Z. & Pontius, R. G. (2012). Intensity analysis to unify measurements of size and stationarity of land changes by interval, category, and transition. *Landscape and Urban Planning*, 106, 103–114.
- Aldwaik, S. Z. & Pontius, R. G. (2013). Map errors that could account for deviations from a uniform intensity of land change. *IJGIS*, 27, 1717–1739.
- Olofsson, P. et al. (2014). Good practices for estimating area and assessing accuracy of land change. *Remote Sensing of Environment*, 148, 42–57.
- Zhu, Z. & Woodcock, C. E. (2014). Continuous change detection and classification of land cover using all available Landsat data. *Remote Sensing of Environment*, 144, 152–171.
- Paper 1: Lartey, D., Aplin, P. & Amoako, E. Monitoring land systems in savanna protected areas with plant phenology, satellite embeddings and automatically derived training labels from open datasets. In revision.
- Paper 2: Lartey, D., Aplin, P. & Amoako, E. Map errors and land change using quantitative methods and independent data verification in savanna protected areas. In revision.
