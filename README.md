# savana

<p align="center">
<a href="https://desmond-lartey.github.io/savana/"><img src="https://raw.githubusercontent.com/desmond-lartey/savana/Fires/docs/assets/logo-readme.png" alt="savana logo" width="160"></a>
</p>

<p align="center">
  <a href="https://pypi.org/project/savana/" target="_blank" rel="noopener noreferrer"><img src="https://img.shields.io/pypi/v/savana?color=blue" alt="PyPI"></a>
  <a href="https://pypistats.org/packages/savana" target="_blank" rel="noopener noreferrer"><img src="https://img.shields.io/pypi/dm/savana" alt="Downloads"></a>
  <a href="https://github.com/desmond-lartey/savana/blob/Fires/LICENSE" target="_blank" rel="noopener noreferrer"><img src="https://img.shields.io/github/license/desmond-lartey/savana" alt="License"></a>
  <a href="https://github.com/desmond-lartey/savana/stargazers" target="_blank" rel="noopener noreferrer"><img src="https://img.shields.io/github/stars/desmond-lartey/savana?style=social" alt="Stars"></a>
  <a href="https://github.com/desmond-lartey/savana/network/members" target="_blank" rel="noopener noreferrer"><img src="https://img.shields.io/github/forks/desmond-lartey/savana?style=social" alt="Forks"></a>
  <a href="https://www.youtube.com/@desmondlartey31" target="_blank" rel="noopener noreferrer"><img src="https://img.shields.io/badge/YouTube-Tutorials-red" alt="YouTube"></a>
  <img src="https://visitor-badge.laobi.icu/badge?page_id=desmond-lartey.savana" alt="Visitors">
</p>

**Savanna land systems, their change, and what they mean for conservation —
as reproducible steps anyone can run on their own study area.**

![](https://github.com/desmond-lartey/savana/blob/Fires/West-Africa-Climate-Zones.jpg?raw=true)

savana is research software on intelligent methods for savanna landscapes. It runs
in **QGIS** (plugin *Savana*), in **Jupyter/Python** and through an **AI assistant**.
Work is organised in *themes*; each theme is a numbered list of steps with the
method's settings as defaults. These themes are currently covered:

| Theme | Steps | Reference |
|---|---|---|
| **1 · Land systems (10 m)** | study area → tree/woody cover → automatic labels → classify epochs → areas, change and rainfall use efficiency → accuracy sample → blind labelling app → accuracy and areas | Paper 1 |
| **2 · Annual change (30 m)** | study area → training points → CCDC on every clear HLS image → segment features → annual maps → transitions → Intensity Analysis → accuracy sample → labelling app → accuracy → hypothetical vs measured errors → independent evidence (sample, analysis) | Paper 2 |
| **3 · Rainfall products** | validate and rank global rainfall products against gauges | savana.rainfall |
| **Add-ons** | wildfire, climate, management planning … registered by separate packages | [Add-ons](https://desmond-lartey.github.io/savana/addons/) |

## Install

```bash
pip install savana               # Earth Engine workflows
pip install "savana[agent]"      # + AI assistant (Python ≥ 3.11)
pip install "savana[all]"        # + notebook maps and rainfall assessment
savana auth --authenticate --project <your-ee-project>
```

QGIS: *Plugins → Manage and Install Plugins → Savana*, then *Savana → Setup*.

## Use

```python
import savana

s = savana.Session.load("my_study")
s.update(project="my-ee-project", aoi="projects/my-ee-project/assets/park",
         study_name="park", asset_root="projects/my-ee-project/assets/park")
s.save()

print(savana.describe("landchange.intensity"))   # method, inputs, defaults
res = savana.run_step("landchange.ccdc", s)      # starts Earth Engine export tasks
print(res.message, res.tasks)
```

With the assistant (Anthropic, OpenAI or Gemini; keys from the environment):

```python
import leafmap
from savana.agent import for_savana

m = leafmap.Map()
agent = for_savana(m, workdir="my_study", provider="anthropic")
agent.chat("Which steps do I need for annual land-system maps, and why?")
```

See the [documentation](https://desmond-lartey.github.io/savana/): installation,
quick start, QGIS plugin, **methods guide** (every step with its method and
defaults) and how to write an add-on.

## Reproducibility

`pytest` checks the estimators; `tests/paper/` recomputes Paper 2's published
accuracies, Intensity Analysis, hypothetical errors, 16-day agreement and
corroborated change from its result tables (data not distributed; set
`SAVANA_PAPER_DATA`).

## Roadmap

New themes are added as add-ons without breaking the existing steps. Planned:

- Wildfire mapping and fire frequency
- Climate assessment: a temperature product assessment following `savana.rainfall`, and climate risk indices
  (drought, heat stress, compound hazards) from validated precipitation and temperature products
- Management plans for biodiversity conservation built on the land-system and change results
- Configurable class schemes for other savanna biomes
- Alternative embedding backbones as drop-in options for classification
- Local (non-Earth Engine) processing of pre-exported imagery

See [Add-ons](https://desmond-lartey.github.io/savana/addons/) and
[Contributing](https://desmond-lartey.github.io/savana/contributing/).

## Cite

- **Paper 1** — Lartey, D., Aplin, P. & Amoako, E. Monitoring land systems in savanna protected areas with plant phenology, satellite embeddings and automatically derived training labels from open datasets. In revision.
- **Paper 2** — Lartey, D., Aplin, P. & Amoako, E. Map errors and land change using quantitative methods and independent data verification in savanna protected areas. In revision.

Contact: Desmond Lartey (larteydesmond3@gmail.com)

## Acknowledgments

We gratefully acknowledge the support of the following organizations:

-   [Irish Research Council](https://research.ie/funding/goipg/): This research is supported by the Government of Ireland Postgraduate Scholarship through Grant No. GOIPG/2025/8306, awarded under the [Research Ireland Programme](https://www.researchireland.ie/funding/government-ireland-postgraduate/).
-   [Department of Geography](https://www.mic.ul.ie/faculty-of-arts/department/geography?index=0): This work is also partially supported by the department of Geography, Mary Immaculate College.

The AI assistant uses the open-source [GeoAgent](https://github.com/opengeos/GeoAgent) framework.

## License

Savana is free and open source software, licensed under the MIT License.
