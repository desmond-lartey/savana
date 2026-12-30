# Changelog

## 0.2.1

- Accuracy samples are shown on the QGIS map (points without the map class).
- New optional step "your own reference points" in both themes: the map class is read at your points;
  the accuracy step then reports sample-count accuracy (no area estimates).
- The accuracy step reads the FULL sample and the mapped pixels automatically; labels can be CSVs, a
  folder, or Earth Engine assets (the labelling app can now save labels to the study's asset folder).
- With one interpreter, no point is assigned twice to the same person.
- QGIS: "add to project", "open" and "show in folder" links work on Windows paths.

## 0.2.0

A rebuild around the methods of the two papers.

- **Themes and numbered steps** (`savana.themes`): land systems at 10 m (Paper 1),
  annual HLS-CCDC change with Intensity Analysis, accuracy, hypothetical errors,
  16-day robustness and independent corroboration (Paper 2), rainfall products.
- **Session** (`savana.session`): one study folder holds the settings and what
  each step produced, shared by notebooks, the command line, QGIS and the assistant.
- **AI assistant** built on GeoAgent (`savana.agent`): `for_savana(map)`,
  `for_savana_qgis(iface)`, and per-turn use from the QGIS plugin.
- **QGIS plugin 0.2.0**: Setup, Workflow (generated from the registry) and AI assistant panels.
- **Add-ons** register themes through the `savana.themes` entry point.
- Command line `savana` (`python -m savana`).
- Tests reproduce Paper 2's published accuracy, Intensity Analysis and
  corroboration numbers from its result tables.
- Removed: the 0.1 circular threshold/4-model classification pipeline
  (`classify_landscape`, `SavanaClassifier`, `thresholds`, `masks`, `classifiers`,
  `pipeline`, …), `SavanaGeoAgent` (replaced by GeoAgent tools) and the geolibre viewer.

## 0.1.x

- Land-system classification pipeline (v2) and `savana.rainfall`.
