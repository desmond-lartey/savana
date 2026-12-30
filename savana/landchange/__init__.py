"""Land-system change from HLS time series and Intensity Analysis (Paper 2, "Change or data?").

Every clear Harmonized Landsat Sentinel-2 (HLS v2.0) image from 2013 onwards
is kept as a dated observation. CCDC (Zhu & Woodcock, 2014) fits a seasonal
curve to each pixel and splits it at breaks; each season is described by 43
numbers read from the curve of the segment active in that season, and one
random forest labels every season. Classes can therefore change only at a
real break. Intensity Analysis (Aldwaik & Pontius, 2012) then measures how
fast change was, which land systems gained and lost, and which transitions
were targeted; the minimum hypothetical errors (Aldwaik & Pontius, 2013) are
compared with the measured map errors. Two robustness tests ask whether the
change is in the landscape or in the data: the whole chain repeated with one
clear image per 16 days, and corroboration with independent sensors.

Modules: :mod:`.hls`, :mod:`.ccdc`, :mod:`.training`, :mod:`.mapping`
(Earth Engine); :mod:`.intensity`, :mod:`.corroboration` (analysis, pure
pandas); :mod:`.steps` (the step functions).
"""
