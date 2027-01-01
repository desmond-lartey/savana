# savana

<p align="center">
<a href="https://desmond-lartey.github.io/savana/"><img src="https://raw.githubusercontent.com/desmond-lartey/savana/Fires/docs/assets/logo-readme.png" alt="savana logo" width="160"></a>
</p>

<p align="center">
  <a href="https://pypi.org/project/savana/"><img src="https://img.shields.io/pypi/v/savana?color=blue" alt="PyPI"></a>
  <a href="https://github.com/desmond-lartey/savana/blob/Fires/LICENSE"><img src="https://img.shields.io/github/license/desmond-lartey/savana" alt="License"></a>
  <a href="https://www.youtube.com/@desmondlartey31"><img src="https://img.shields.io/badge/YouTube-Tutorials-red" alt="YouTube"></a>
  <img src="https://visitor-badge.laobi.icu/badge?page_id=desmond-lartey.savana" alt="Visitors">
</p>

**Savanna land systems, their change, and what they mean for conservation —
as reproducible steps anyone can run on their own study area.**

savana turns the methods of a PhD project on savanna protected areas into
software that runs in **QGIS** (plugin *Savana*), in **Jupyter/Python** and
through an **AI assistant**.
Work is organised in *themes*; each theme is a numbered list of steps that
follows one paper, with the paper's settings as defaults.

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

## Cite

- **Paper 1** — Lartey, D., Aplin, P. & Amoako, E. Monitoring land systems in savanna protected areas with plant phenology, satellite embeddings and automatically derived training labels from open datasets. In revision.
- **Paper 2** — Lartey, D., Aplin, P. & Amoako, E. Map errors and land change using quantitative methods and independent data verification in savanna protected areas. In revision.

Contact: Desmond Lartey (larteydesmond3@gmail.com)

## Acknowledgements

The AI assistant uses the open-source [GeoAgent](https://github.com/opengeos/GeoAgent) framework.

## License

MIT
