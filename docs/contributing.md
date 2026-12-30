# Contributing

Issues and pull requests are welcome at
[github.com/desmond-lartey/savana](https://github.com/desmond-lartey/savana).

## Reporting bugs

Please give your OS, Python and savana version (`savana version`), the step ID
(e.g. `landchange.ccdc`), the parameters, and the full error (QGIS: Workflow →
Log tab). Do not attach private study data or keys.

## Development

```bash
git clone https://github.com/desmond-lartey/savana.git
cd savana
pip install -e ".[dev,agent,rainfall]"
pytest                         # core tests, no Earth Engine needed
SAVANA_PAPER_DATA=/path/to/paper/tables pytest tests/paper   # reproduce Paper 2 numbers
ruff check savana qgis_plugin
```

QGIS plugin: link or copy `qgis_plugin/savana_qgis` into your QGIS plugins folder;
the Setup panel detects the repository and installs it in editable mode.
`python scripts/package_plugin.py` builds the zip for plugins.qgis.org.

## Where things go

- A new **step** of an existing method: a function in that theme's `steps.py`
  and a `Step` in `savana/themes/<theme>.py` (number, plain summary, method,
  paper defaults).
- A new **line of work** (wildfire, climate, management planning): an add-on
  package with its own theme (see [Add-ons](addons.md)), or a new built-in theme
  once its paper is published.
- Earth Engine code lives in plain functions that return `ee` objects; steps
  only orchestrate exports and results, so the same code serves notebooks,
  QGIS and the assistant.
