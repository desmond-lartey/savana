"""Automatic (weak) training labels from independent open datasets (Paper 1).

No field points and no manual labelling. A pixel gets a label only where three
independent datasets agree with the land-system definitions of Table 1:

* canopy structure: Meta/WRI 1 m canopy height (Tolan et al., 2024) aggregated
  to tree cover (>= 5 m) and woody cover (>= 2 m) per 10 m pixel;
* land use, year-specific: Dynamic World mean class probabilities
  (Brown et al., 2022) flag human use and flooding;
* drainage position: MERIT Hydro HAND <= 3 m within 100 m of a stream line
  with >= 1 km² upstream area (Yamazaki et al., 2019).

Labelled pixels must also match the majority of their 3×3 neighbourhood.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from .. import config


@dataclass
class LabelRules:
    """Thresholds of the label rules (cover fractions 0–1, Table 1 of Paper 1)."""

    tree_core: float = 0.40
    tree_open_min: float = 0.20
    tree_low: float = 0.10
    shrub_min: float = 0.10
    hand_riparian: float = 3.0
    stream_upa_km2: float = 1.0
    stream_dist_m: float = 100.0
    anthro_p: float = 0.35
    anthro_p_natural: float = 0.20
    flood_p: float = 0.20

    def as_dict(self) -> dict:
        return asdict(self)


def canopy_cover(region, crs: str, scale: float = 10):
    """Tree (>= 5 m) and woody (>= 2 m) cover fractions per 10 m pixel from the 1 m canopy height map.

    Heavy: export it once as an asset (step 1) and reuse it.
    """
    import ee

    col = ee.ImageCollection(config.META_CANOPY_HEIGHT).filterBounds(region)
    native = ee.Image(col.first()).projection()
    chm = col.mosaic().select(0).setDefaultProjection(native)
    target = ee.Projection(crs).atScale(scale)

    def frac(mask):
        return (mask.unmask(0).setDefaultProjection(native)
                .reduceResolution(reducer=ee.Reducer.mean(), maxPixels=1024).reproject(target))

    return frac(chm.gte(5)).rename("tree").addBands(frac(chm.gte(2)).rename("woody")).toFloat()


def riparian_zone(rules: LabelRules | None = None):
    """Low-lying land near streams: HAND <= 3 m and <= 100 m from a stream line."""
    import ee

    r = rules or LabelRules()
    merit = ee.Image(config.MERIT_HYDRO)
    near = (merit.select("upa").gte(r.stream_upa_km2).selfMask()
            .focal_max(radius=r.stream_dist_m, units="meters").unmask(0).gt(0))
    return merit.select("hnd").lte(r.hand_riparian).And(near)


def dynamic_world(year: int, region):
    """Mean Dynamic World class probabilities of a calendar year."""
    import ee

    return (ee.ImageCollection(config.DYNAMIC_WORLD).filterBounds(region)
            .filterDate(ee.Date.fromYMD(year, 1, 1), ee.Date.fromYMD(year + 1, 1, 1))
            .select(["water", "trees", "grass", "flooded_vegetation", "crops", "shrub_and_scrub", "built", "bare"])
            .mean())


def weak_labels(year: int, region, cover, rules: LabelRules | None = None):
    """Weak land-system labels of ``year`` (1–6), masked where the datasets do not agree.

    Args:
        cover: Image with bands ``tree`` and ``woody`` (see :func:`canopy_cover`).
    """
    import ee

    r = rules or LabelRules()
    p = dynamic_world(year, region)
    anthro_p = p.select("crops").add(p.select("built")).add(p.select("bare"))
    flood_p = p.select("flooded_vegetation").add(p.select("water"))
    tree = cover.select("tree")
    shrub = cover.select("woody").subtract(tree)
    t = tree.focal_mean(radius=1, units="pixels", kernelType="square")
    s = shrub.focal_mean(radius=1, units="pixels", kernelType="square")
    natural = anthro_p.lt(r.anthro_p_natural)
    zone = riparian_zone(r)

    anthro = anthro_p.gte(r.anthro_p).And(t.lt(r.tree_open_min))
    riparian = zone.And(t.gte(r.tree_core).Or(flood_p.gte(r.flood_p))).And(natural)
    core = t.gte(r.tree_core).And(zone.Not()).And(natural)
    open_ = t.gte(r.tree_open_min).And(t.lt(r.tree_core)).And(natural)
    shrubs = t.lt(r.tree_open_min).And(s.gte(r.shrub_min)).And(s.gt(t)).And(natural)
    grass = t.lt(r.tree_low).And(s.lt(r.shrub_min)).And(natural).And(p.select("trees").lt(0.5))

    lab = (ee.Image(0).where(grass, 4).where(shrubs, 3).where(open_, 2).where(core, 1)
           .where(riparian, 5).where(anthro, 6).rename(config.CLASS_PROPERTY).toByte().clip(region))
    majority = lab.eq(lab.focal_mode(radius=1, units="pixels", kernelType="square"))
    return lab.updateMask(lab.gt(0)).updateMask(majority)
