"""Land-system mapping of savanna protected areas (Paper 1).

Automatic training labels from the agreement of independent open datasets
(canopy height, Dynamic World, MERIT Hydro), sampled across the AlphaEarth
embedding space, and one random forest on embeddings + phenology that maps
every epoch. Then areas, change and rain-use efficiency, and an independent
stratified accuracy assessment.

Modules: :mod:`.features` (inputs), :mod:`.labels` (weak labels),
:mod:`.classify` (classifier and maps), :mod:`.change` (areas, change, RUE),
:mod:`.steps` (the step functions used by the QGIS plugin and the assistant).
"""
