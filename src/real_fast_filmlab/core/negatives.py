"""Recognise several scans of one and the same negative.

A negative that was scanned twice repeats its own picture. It confirms
nothing about the film, however often it is scanned. The roll therefore
counts negatives, not scans.
"""

from collections.abc import Sequence

import cv2
import numpy as np
import numpy.typing as npt

from real_fast_filmlab.core.analyzer import FrameAnalysis, reduced
from real_fast_filmlab.core.converter import FloatImage

# Measured on real scans: repeated scans of a negative correlate by 0.98 or
# more and differ by at most 0.018 density, two exposures of one scene by at
# most 0.943 and at least 0.04.
SAME_CORRELATION = 0.96
SAME_DENSITY = 0.03  # median difference above the film base
MIN_STRUCTURE = 0.02  # standard deviation in density: less shows no picture
MARGIN = 8  # the compared part leaves out 1/8 per side, for another crop
COARSE = 3  # first look at pictures reduced once more by this factor ...
COARSE_CORRELATION = 0.85  # ... where most different pictures end already


def same_negatives(analyses: Sequence[FrameAnalysis]) -> list[int]:
    """Per scan the index of the first scan of the same negative.

    Compares the pictures as densities above the film base, shifted against
    each other, turned by 180 degrees or mirrored. An exposure bracket of one
    scene has the same picture at other densities: those are different
    negatives. Independent of the order of the scans.
    """
    pictures = [_picture(a) for a in analyses]
    coarse = [None if p is None else reduced(p, COARSE) for p in pictures]
    first = list(range(len(analyses)))
    for i, own in enumerate(pictures):
        for j in range(i):
            other, small, large = pictures[j], coarse[i], coarse[j]
            if own is None or other is None or small is None or large is None:
                continue
            if first[i] == first[j]:
                continue  # joined through another scan
            # an estimated film base leaves the common level open
            level = analyses[i].base_measured and analyses[j].base_measured
            if _same_picture(
                small, large, level, COARSE_CORRELATION, 2 * SAME_DENSITY
            ) and _same_picture(own, other, level, SAME_CORRELATION, SAME_DENSITY):
                low, high = sorted((first[i], first[j]))
                first = [low if f == high else f for f in first]
    return first


def per_negative(
    values: npt.ArrayLike, negatives: Sequence[int]
) -> npt.NDArray[np.float64]:
    """One row per negative: the median over its scans, in order of first scan."""
    rows = np.asarray(values, np.float64)
    scans = np.asarray(negatives)
    return np.array(
        [np.median(rows[scans == n], axis=0) for n in dict.fromkeys(negatives)]
    )


def _picture(analysis: FrameAnalysis) -> FloatImage | None:
    """The scan's reduced picture, None without structure."""
    picture = analysis.picture
    if min(picture.shape) < MARGIN * COARSE or picture.std() < MIN_STRUCTURE:
        return None
    return picture


def _same_picture(
    one: FloatImage, two: FloatImage, level: bool, correlation: float, density: float
) -> bool:
    """True if the middle of the smaller picture lies in the larger one."""
    small, large = (one, two) if one.size <= two.size else (two, one)
    height, width = small.shape
    top, left = height // MARGIN, width // MARGIN
    part = np.ascontiguousarray(small[top : height - top, left : width - left])
    if part.std() < MIN_STRUCTURE or any(
        a > b for a, b in zip(part.shape, large.shape, strict=True)
    ):
        return False
    for turned in (large, large[::-1, ::-1], large[::-1], large[:, ::-1]):
        view = np.ascontiguousarray(turned)
        found = cv2.matchTemplate(view, part, cv2.TM_CCOEFF_NORMED)
        _, best, _, (x, y) = cv2.minMaxLoc(found)
        if best < correlation:
            continue
        difference = part - view[y : y + part.shape[0], x : x + part.shape[1]]
        if not level:
            difference -= np.median(difference)
        if float(np.median(np.abs(difference))) < density:
            return True
    return False
