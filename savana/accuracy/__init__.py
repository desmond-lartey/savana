"""Independent accuracy assessment and area estimation shared by all themes.

:mod:`.sampling` draws the stratified random reference sample on Earth Engine
(mapped classes as strata, points near training data excluded); a blind copy
without the map class goes to the interpreters. :mod:`.estimators` turns the
interpreted labels into accuracy and area estimates with 95% confidence
intervals (Olofsson et al., 2014; Stehman, 2014).
"""

from .estimators import AccuracyResult, olofsson, stehman

__all__ = ["AccuracyResult", "olofsson", "stehman"]
