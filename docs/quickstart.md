# Quick start (Python / Jupyter)

```python
import savana

s = savana.Session.load("kogyae")            # a study folder; settings are saved in it
s.update(project="my-ee-project",
         aoi="projects/my-ee-project/assets/parks", name_filter="Kogyae",
         study_name="Kogyae", asset_root="projects/my-ee-project/assets/Kogyae",
         drive_folder="savana_kogyae")
s.save()

for theme in savana.list_themes():           # what can I do?
    print(theme.title)
    for step in theme.steps:
        print(f"  {step.number}. {step.title}  ({step.id})")

print(savana.describe("landchange.ccdc"))      # method, inputs, defaults

res = savana.run_step("landchange.study_area", s)
print(res.message)
res = savana.run_step("landchange.ccdc", s)                  # every clear image
res = savana.run_step("landchange.ccdc", s, thin_days=16)    # robustness run
print(res.tasks)                                             # Earth Engine export tasks
```

Each step returns a `StepResult` with a `message`, `tables` (CSV paths),
`files`, `layers` (Earth Engine tile URLs) and `tasks`. Values needed by later
steps (asset IDs, years) are stored in the session, so step 3 finds what step 2
made, even in another notebook or in QGIS.

Show layers on a map:

```python
import leafmap
m = leafmap.Map()
for layer in res.layers:
    m.add_tile_layer(layer["url"], name=layer["name"], attribution="Google Earth Engine")
m
```

## The command line

```bash
savana catalogue                                   # themes and steps (JSON)
savana describe landchange.intensity
savana session --workdir kogyae --set study_name=Kogyae
savana run landchange.intensity --workdir kogyae --params '{"transitions_csv": "t.csv"}'
savana tasks --workdir kogyae
```

## The AI assistant

```python
import leafmap
from geoagent import auto_approve_all
from savana.agent import for_savana

m = leafmap.Map()
agent = for_savana(m, workdir="kogyae", provider="anthropic", confirm=auto_approve_all)
agent.chat("Explain step 6 of the land-change theme, then run it.")
m
```

Without `confirm=auto_approve_all` the assistant may explain and read results
but not run steps (GeoAgent's default safety rule).
