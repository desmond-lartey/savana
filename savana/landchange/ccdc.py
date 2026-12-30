"""CCDC on the HLS record, and the 43 segment features that describe each season.

For each pixel CCDC fits value(t) = a + b·t + three harmonics to every clear
observation; when 8 consecutive observations fall outside the expected range
(chi-square, p = 0.99) it ends the segment at a break. A season Y runs from
1 April Y to 31 March Y+1. It is described by the segment active on ~1 Oct Y,
ignoring segments shorter than one year (burn scars), read at the segment's
mid-point, so every season of a segment gets the same features and a class can
only change at a break. The 43 features are, for GREEN RED NIR SWIR1 SWIR2
NDVI NDMI NBR: mean level, annual and semi-annual amplitude, mid-wet (~15 Sep)
and mid-dry (~15 Feb) value; plus the fit RMSE of NDVI, NBR and SWIR1.
"""

from __future__ import annotations

import math

from . import hls

PARAMS = {
    "breakpointBands": ["GREEN", "RED", "NIR", "SWIR1", "SWIR2"],
    "tmaskBands": ["GREEN", "SWIR2"],
    "minObservations": 8,
    "chiSquareProbability": 0.99,
    "minNumOfYearsScaler": 1.33,
    "dateFormat": 1,
    "lambda": 20,
    "maxIterations": 25000,
}
COEF_NAMES = ["INTP", "SLP", "COS", "SIN", "COS2", "SIN2", "COS3", "SIN3"]
T_MID, T_WET, T_DRY = 0.75, 0.70, 1.12
RMSE_BANDS = ["NDVI", "NBR", "SWIR1"]
FEATURE_NAMES = [f"{b}_{s}" for b in hls.CCDC_BANDS for s in ("mean", "amp1", "amp2", "wet", "dry")] + \
                [f"{b}_rmse" for b in RMSE_BANDS]


def input_collection(region, start: str, end: str, mode: str = "ALL", thin_days: int = 0):
    """HLS observations for CCDC, reflectance scaled ×10 000 (lambda = 20 assumes this)."""
    base = (hls.thinned(region, start, end, thin_days, mode) if thin_days
            else hls.collection(region, start, end, mode))
    return base.select(hls.CCDC_BANDS).map(
        lambda img: img.multiply(10000).toFloat().copyProperties(img, ["system:time_start"]))


def fit(region, start: str, end: str, mode: str = "ALL", thin_days: int = 0):
    """Run CCDC (Earth Engine ``TemporalSegmentation.Ccdc``)."""
    import ee

    return ee.Algorithms.TemporalSegmentation.Ccdc(
        collection=input_collection(region, start, end, mode, thin_days), **PARAMS)


def _harmonics(t: float) -> list[float]:
    w = 2 * math.pi
    return [1, t, math.cos(w * t), math.sin(w * t), math.cos(2 * w * t), math.sin(2 * w * t),
            math.cos(3 * w * t), math.sin(3 * w * t)]


def features(ccdc, year: int, min_seg_years: float = 1.0):
    """The 43 features of season ``year`` from a CCDC result image."""
    import ee

    t_mid, t_wet, t_dry = year + T_MID, year + T_WET, year + T_DRY
    c = ccdc.updateMask(ccdc.select("tStart").arrayLength(0).gt(0))
    n_started = c.select("tStart").lte(t_mid).arrayReduce(ee.Reducer.sum(), [0]).arrayGet([0])
    idx = n_started.subtract(1).max(0).toInt()
    if min_seg_years > 0:
        t_start, t_end = c.select("tStart"), c.select("tEnd")
        is_long = t_end.subtract(t_start).gte(min_seg_years)
        ids = t_start.multiply(0).add(1).arrayAccum(0, ee.Reducer.sum()).subtract(1)
        ok_now = is_long.multiply(t_start.lte(t_mid))
        last_long = ids.multiply(ok_now).add(ok_now.subtract(1)).arrayReduce(ee.Reducer.max(), [0]).arrayGet([0])
        first_long = (ids.multiply(is_long).add(is_long.multiply(-1).add(1).multiply(999))
                      .arrayReduce(ee.Reducer.min(), [0]).arrayGet([0]))
        idx = idx.where(first_long.lt(999), first_long).where(last_long.gte(0), last_long).toInt()
    t_ref = c.select("tStart").arrayGet(idx).add(c.select("tEnd").arrayGet(idx)).divide(2)
    bands = []
    for b in hls.CCDC_BANDS:
        arr = c.select(f"{b}_coefs")
        coef = [arr.arrayGet(ee.Image.cat(idx, ee.Image.constant(k).toInt())) for k in range(len(COEF_NAMES))]
        level = coef[0].add(coef[1].multiply(t_ref))

        def seasonal(t, level=level, coef=coef):
            h = _harmonics(t)
            v = level
            for k in range(2, 8):
                v = v.add(coef[k].multiply(h[k]))
            return v

        bands += [level.rename(f"{b}_mean"), coef[2].hypot(coef[3]).rename(f"{b}_amp1"),
                  coef[4].hypot(coef[5]).rename(f"{b}_amp2"), seasonal(t_wet).rename(f"{b}_wet"),
                  seasonal(t_dry).rename(f"{b}_dry")]
    bands += [c.select(f"{b}_rmse").arrayGet(idx).rename(f"{b}_rmse") for b in RMSE_BANDS]
    return ee.Image.cat(bands).select(FEATURE_NAMES).toFloat()


def break_in_season(ccdc, year: int):
    """1 where CCDC recorded a break during season ``year``."""
    import ee

    tb = ccdc.select("tBreak")
    return (tb.gte(year + 0.25).And(tb.lt(year + 1.25)).arrayReduce(ee.Reducer.max(), [0]).arrayGet([0])
            .unmask(0).rename(f"break_{year}").toByte())
