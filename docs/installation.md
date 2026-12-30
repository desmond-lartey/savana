# Installation

## QGIS plugin

1. QGIS → *Plugins → Manage and Install Plugins* → search **Savana** → Install
   (while the plugin is experimental, tick *Show also experimental plugins* in Settings).
2. Open *Savana → Setup* and click **Install / Repair environment**. savana and
   its dependencies are installed into a separate Python environment in
   `~/.qgis_savana` (QGIS's own Python is not changed). This takes a few minutes once.
3. Enter your **Earth Engine project**, click *Save*, then *Sign in (browser)*
   once, then *Test connection*.
4. Choose a **study folder**.

You need a Google Earth Engine account with a registered Cloud project
(<https://code.earthengine.google.com/register>).

## Python

```bash
pip install savana                 # core (Earth Engine workflows)
pip install "savana[agent]"        # + AI assistant (GeoAgent; Python ≥ 3.11)
pip install "savana[notebook]"     # + leafmap/geemap for maps in Jupyter
pip install "savana[rainfall]"     # + rainfall product assessment
pip install "savana[all]"
```

Sign in to Earth Engine once per computer:

```bash
savana auth --authenticate --project my-ee-project
```

## API keys for the assistant

The assistant reads keys from the environment, as GeoAgent does:
`ANTHROPIC_API_KEY`, `OPENAI_API_KEY` or `GEMINI_API_KEY`. In QGIS it also
finds keys saved by the OpenGeoAgent plugin. Never put keys in notebooks or
in the study folder.
