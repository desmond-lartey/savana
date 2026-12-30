"""One random forest on embeddings + phenology, trained on weak labels, maps every epoch (Paper 1).

Training samples are spread across the embedding space: k-means clusters of
the AlphaEarth embeddings (20 by default) are crossed with the weak-label
classes, and each class × cluster stratum is sampled, so rare parts of the
landscape are represented. Samples are capped per class and year.
"""

from __future__ import annotations

from .. import config
from .features import embedding, features
from .labels import LabelRules, weak_labels


def embedding_clusterer(region, train_years: list[int], n_clusters: int = 20, seed: int = 42):
    """k-means clusterer trained on embedding samples of the training years."""
    import ee

    samples = ee.FeatureCollection([
        embedding(y, region).sample(region=region, scale=30, numPixels=3000, seed=seed + y, tileScale=8)
        for y in train_years
    ]).flatten()
    bands = embedding(train_years[-1], region).bandNames()
    return ee.Clusterer.wekaKMeans(nClusters=n_clusters, seed=seed).train(samples, bands)


def training_samples(region, cover, train_years: list[int], clusterer, n_per_stratum: int = 10,
                     max_per_class: int = 200, n_classes: int = 6, seed: int = 42, scale: float = 10,
                     use_phenology: bool = True, rules: LabelRules | None = None):
    """Weak-label training samples (class × cluster strata) with their classifier inputs."""
    import ee

    prop = config.CLASS_PROPERTY
    parts = []
    for y in train_years:
        lab = weak_labels(y, region, cover, rules)
        cl = embedding(y, region).cluster(clusterer)
        strata = lab.multiply(100).add(cl).rename("stratum").updateMask(lab.mask())
        pts = strata.addBands(lab).stratifiedSample(
            numPoints=n_per_stratum, classBand="stratum", region=region, scale=scale,
            seed=seed + y, geometries=True, dropNulls=True, tileScale=16)
        capped = ee.FeatureCollection([
            pts.filter(ee.Filter.eq(prop, c)).randomColumn("r", seed).sort("r").limit(max_per_class)
            for c in range(1, n_classes + 1)
        ]).flatten()
        parts.append(features(y, region, use_phenology).sampleRegions(
            collection=capped, properties=[prop], scale=scale, geometries=True, tileScale=8)
            .map(lambda f, y=y: f.set("year", y)))
    bands = features(train_years[-1], region, use_phenology).bandNames()
    return ee.FeatureCollection(parts).flatten().filter(ee.Filter.notNull(bands)), bands


def train(samples, bands, trees: int = 300, use_phenology: bool = True, seed: int = 42):
    """Random forest of Paper 1 (300 trees; 9 variables per split with phenology, 8 without)."""
    import ee

    return ee.Classifier.smileRandomForest(
        numberOfTrees=trees, variablesPerSplit=9 if use_phenology else 8,
        minLeafPopulation=1, bagFraction=0.632, seed=seed,
    ).train(features=samples, classProperty=config.CLASS_PROPERTY, inputProperties=bands)


def map_year(classifier, year: int, region, use_phenology: bool = True, tag: str = "v5"):
    """Land-system map of ``year``: classification and 3×3 majority filter."""
    return (features(year, region, use_phenology).classify(classifier).rename(config.CLASS_PROPERTY)
            .focal_mode(radius=1, units="pixels", kernelType="square").rename(config.CLASS_PROPERTY)
            .clip(region).toByte().set({"year": year, "version": tag, "phenology": use_phenology}))
