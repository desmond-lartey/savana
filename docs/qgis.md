# QGIS plugin

The plugin adds a **Savana** menu and toolbar with three panels.

**Setup** — install the environment, set the Earth Engine project and sign in,
choose the study folder.

**Workflow** — choose a theme; its numbered steps are listed (✓ = already run
in this study folder). Selecting a step shows what it does, the method of the
paper, what it needs and what it produces, and a form with the paper's
defaults (*Paper defaults* restores them). **Run step** runs it in the savana
environment. Results:

- map layers are added to the *Savana* group as Earth Engine previews
  (rendered by Earth Engine; they expire after some hours — run the step again
  to refresh; export to Drive for real rasters);
- tables can be added to the project or opened;
- Earth Engine export tasks are listed; *Earth Engine tasks* shows their state.

**AI assistant** — GeoAgent with the savana tools. It answers questions about
the methods and your results, and runs steps when *Allow it to run steps* is
ticked. Choose the provider and model in the *Model* tab. Questions and tool
results are sent to the model provider: do not paste personal, confidential or
unpublished data.

New themes from add-on packages appear in the Workflow panel after *Reload*.
