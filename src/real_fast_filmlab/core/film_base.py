"""Measure the film touching the detected frame, before the final crop."""

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from real_fast_filmlab.core.converter import FloatImage, Triple
from real_fast_filmlab.core.geometry import Rect

# The small overlap accounts for the uncertainty of the first frame pass.
EDGE_DEPTH = 0.012
MIN_RAYS = 12
FLAT_TOLERANCE = 0.02  # density across a short plateau
SHARP_STEP = 0.36  # transition as fraction of the local maximum transmission


@dataclass(frozen=True)
class FilmBase:
    density: Triple
    measured: bool
    blurred: bool = False


def _percentile(samples: FloatImage, percentile: float) -> Triple:
    values = np.percentile(samples, percentile, axis=0)
    return float(values[0]), float(values[1]), float(values[2])


def _bounded(estimate: Triple, clearest: Triple) -> Triple:
    """No film is clearer than its base, so an estimate cannot be denser
    than the clearest film in the picture. One shift for all channels
    keeps the hue found at the rim.
    """
    shift = min(0.0, *(c - e for c, e in zip(clearest, estimate, strict=True)))
    return estimate[0] + shift, estimate[1] + shift, estimate[2] + shift


def _consensus(samples: FloatImage, tolerance: float) -> FloatImage:
    """Keep actual triples from the common cluster, never three unrelated minima."""
    if len(samples) < MIN_RAYS:
        return samples[:0]
    centre = np.median(samples, axis=0)
    support = np.max(np.abs(samples - centre), axis=1) <= tolerance
    return np.asarray(samples[support], dtype=np.float32)


def _rays(
    data: FloatImage,
    valid: npt.NDArray[np.bool_],
    edge: int,
    start: int,
    end: int,
    depth: int,
    threshold: float,
) -> tuple[FloatImage, npt.NDArray[np.bool_]]:
    """One local minimum per normal with a density step into the picture.

    The first index runs into the image from the given side. Skip corners
    where the next edge or a rounded holder may also enter the sample.
    """
    skip = (end - start) // 20
    along = slice(start + skip, end - skip)
    # The first crop can lie inside the picture by about one band
    # (aspect fitting, a fine line or a soft edge). Allow a second band
    # outward to reach clear film directly against that physical edge.
    rows = slice(max(0, edge - 2 * depth), edge + depth)
    strip = data[rows, along]
    inside = data[edge + depth : edge + 2 * depth, along]
    if not strip.size or not inside.size:
        return np.empty((0, 3), np.float32), np.empty(0, bool)
    light = np.where(valid[rows, along], strip.mean(axis=2), np.inf)
    ray = np.arange(strip.shape[1])
    closest = np.argmin(light, axis=0)
    lower = light[closest, ray]
    picture = np.median(inside.mean(axis=2), axis=0)
    support = picture > lower + threshold
    # A thin rebate between two blurred edges can have a very consistent
    # minimum without ever reaching unexposed film. Require a plateau, or
    # two adjacent near-minimum samples beside a well-resolved transition.
    candidates = np.asarray(strip[closest[support], ray[support]], dtype=np.float32)
    raw = strip[:, support].mean(axis=2)
    flat = light[:, support] <= lower[support] + FLAT_TOLERANCE
    pair = flat[1:] & flat[:-1]
    plateau = (pair[1:] & pair[:-1]).any(axis=0)
    transmission = np.power(10.0, np.minimum(lower[support] - raw, 0.0))
    sharp = (np.abs(np.diff(transmission, axis=0)) > SHARP_STEP).any(axis=0)
    return candidates, plateau | (pair.any(axis=0) & sharp)


def measure_base(
    density: FloatImage,
    film: npt.NDArray[np.bool_],
    rect: Rect,
    *,
    percentile: float,
    tolerance: float,
    threshold: float,
    adjacent: npt.NDArray[np.bool_] | None = None,
) -> FilmBase:
    """Find a recurring density at the first crop boundary.

    With a user crop, the physical picture can extend past its limits.
    In that case the caller follows it to its first adjacent clear pixels.
    If no clear border is visible, the result is explicitly an estimate.
    """
    depth = max(3, round(EDGE_DEPTH * min(rect.height, rect.width)))
    if adjacent is not None:
        candidates = density[adjacent]
        resolved = candidates
    else:
        height, width = film.shape
        across = np.swapaxes(density, 0, 1)
        sides = (
            (density, film, rect.top, rect.left, rect.right),
            (density[::-1], film[::-1], height - rect.bottom, rect.left, rect.right),
            (across, film.T, rect.left, rect.top, rect.bottom),
            (across[::-1], film.T[::-1], width - rect.right, rect.top, rect.bottom),
        )
        rays = [
            _rays(data, valid, edge, start, end, depth, threshold)
            for data, valid, edge, start, end in sides
        ]
        candidates = np.concatenate([pixels for pixels, _ in rays])
        resolved = np.concatenate([pixels[ok] for pixels, ok in rays])
    common = _consensus(resolved, tolerance)
    # A local highlight on one edge is insufficient even if it supplies
    # most of the candidates. Require at least one eighth of the perimeter.
    required = max(MIN_RAYS, (rect.width + rect.height) / 4, len(candidates) / 2)
    if len(common) >= required:
        return FilmBase(_percentile(common, percentile), True)
    own = density[rect.slices()]
    clearest = _percentile(own[film[rect.slices()]], percentile)
    if len(resolved) < len(candidates):
        estimate = _consensus(candidates, tolerance)
        if len(estimate) >= required:
            limited = _bounded(_percentile(estimate, percentile), clearest)
            return FilmBase(limited, False, blurred=True)
    # No reliable reference: use only the inside rim. Do not silently
    # substitute another frame, an isolated highlight, or the whole strip.
    rim = film[rect.slices()].copy()
    rim[depth:-depth, depth:-depth] = False
    pixels = own[rim] if rim.any() else own.reshape(-1, 3)
    return FilmBase(_bounded(_percentile(pixels, percentile), clearest), False)
