# savana

<p align="center"><img src="assets/logo.png" alt="savana logo" width="160"></p>

<p align="center">
  <img src="https://visitor-badge.laobi.icu/badge?page_id=desmond-lartey.savana" alt="Visitors">
</p>

**Savanna land systems, their change, and what they mean for conservation —
as reproducible steps anyone can run on their own study area.**

savana turns the methods of a PhD project on savanna protected areas into
software. The same steps run in three places:

- **QGIS** — the *Savana* plugin: a Workflow panel with numbered steps per
  theme, the method of each step, its paper defaults, and the results added
  to the map; plus an **AI assistant** built on GeoAgent.
- **Jupyter / Python** — `savana.run_step(...)` with a study `Session`, or the
  assistant bound to a leafmap map.
- **Teaching** — the steps follow the papers one to one, so a workshop can
  walk through a paper by pressing the buttons in order.

## Themes

| Theme | What it answers | Reference |
|---|---|---|
| 1 · Land systems (10 m) | Where are Core Woodland, Open Woodland, Shrub-Transition, Grassland, Riparian/Wetland and Anthropogenic land systems, and how did they change? | Paper 1 (in revision) |
| 2 · Annual change (30 m) | How fast did land systems change each year, which changes are systematic, and would map errors explain them? | Paper 2 (in revision) |
| 3 · Rainfall products | Which rainfall product is reliable in this region? | savana.rainfall |
| *Add-ons* | e.g. wildfire mapping, climate assessment, management planning | see [Add-ons](addons.md) |

Start with [Installation](installation.md), then the [Quick start](quickstart.md)
or the [QGIS plugin](qgis.md). The [Methods guide](method.md) lists every step
with its method and defaults.

## Papers

- **Paper 1** — Lartey, D., Aplin, P. & Amoako, E. Monitoring land systems in savanna protected areas with plant phenology, satellite embeddings and automatically derived training labels from open datasets. In revision.
- **Paper 2** — Lartey, D., Aplin, P. & Amoako, E. Map errors and land change using quantitative methods and independent data verification in savanna protected areas. In revision.

Authors of the software: Desmond Lartey, Paul Aplin, Esther Amoako. Contact: larteydesmond3@gmail.com
