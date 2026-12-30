# Add-ons: new themes

A theme is a list of steps; a step is a Python function
`(session, **params) -> StepResult` plus a description. Add-ons are separate
packages that register themes through the `savana.themes` entry point, so the
QGIS plugin, the command line and the AI assistant show them without changes
to savana.

```python
# savana_wildfire/__init__.py
from savana.themes import Param, Step, Theme

THEME = Theme(
    id="wildfire", order=40, title="4 · Wildfire mapping",
    description="Burned area and fire frequency from MODIS and Sentinel-2.",
    reference="Your paper (in preparation)",
    steps=[
        Step(id="wildfire.burned_area", number="1", title="Burned area per season",
             summary="Monthly burned area summed per fire season.",
             method="MODIS MCD64A1, seasons October–March.",
             run="savana_wildfire.steps:burned_area",
             params=[Param("first_year", "First season", "int", 2013),
                     Param("last_year", "Last season", "int", 2025)]),
    ],
)
```

```python
# savana_wildfire/steps.py
from savana import ee_utils
from savana.session import StepResult

def burned_area(session, first_year=2013, last_year=2025):
    region = session.region()
    ...
    return StepResult(message="…", layers=[ee_utils.tile_layer(img, vis, "Fire frequency")])
```

```toml
# pyproject.toml of the add-on
[project.entry-points."savana.themes"]
wildfire = "savana_wildfire:THEME"
```

Guidelines: number the steps in the order of the method; give every
parameter the default of your paper; write `summary` for a student and
`method` for a reviewer; export heavy results as assets and store their IDs in
`StepResult.outputs` so later steps can find them; never let a step print
secrets.
