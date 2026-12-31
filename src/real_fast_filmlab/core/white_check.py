"""Check of the white point against the neutral surfaces below it.

The white point is the density of the brightest part, per channel. If that
part is reddish (skin in flash light), red gets too wide a range and every
neutral surface of the picture turns mint. Such surfaces then agree, at
many brightness levels, on a white point with less red.

Searched are the factors on the red and blue range that make the most
pixels neutral. Each brightness level has one vote, so one large coloured
surface wins only its own. Only a lack of red is corrected: a different
blue mostly comes from sky, water or shade, which would turn grey.
"""

import math
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from real_fast_filmlab.core.converter import MIN_SPREAD, Triple
from real_fast_filmlab.core.crossover import DensitySample

DARKEST = 0.25  # x_G below this is not looked at: base and noise dominate
LEVELS = 10  # brightness levels between DARKEST and white
MIN_LEVEL_SHARE = 0.01  # a level with fewer of the pixels has no vote
MIN_LEVELS = 3  # levels that must have a vote
MIN_PIXELS = 200  # pixels of the inner window the check needs
NEUTRAL_WIDTH = 0.02  # how far (one sigma) a near-neutral pixel may be off
SEARCH = np.arange(88, 109) / 100.0  # factors on the range of red and of blue
WHITE_CHECK = 0.75  # share of the deviation taken out; all of it reddens faces
# Where the correction sets in and where it is complete. Set on 45 scans.
RED_RAMP = (0.98, 0.95)
BLUE_HIGH_RAMP = (1.04, 1.02)
BLUE_LOW_RAMP = (0.94, 0.96)

type Factors = tuple[float, float]  # red and blue, relative to green


@dataclass(frozen=True)
class CheckedWhite:
    """A corrected white point and the factors that were applied to it."""

    d_white: Triple
    factors: Factors


def white_factors(
    sample: DensitySample, d_min: Triple, d_white: Triple
) -> Factors | None:
    """Factors on the red and blue range that make most surfaces neutral.

    None without enough pixels or brightness levels, and if the best factor
    lies at the end of the search: the true one may be anywhere beyond.
    """
    lo = np.asarray(d_min, np.float64)
    x = (sample.pixels - lo) / _spread(d_min, d_white)
    x = x[(x[:, 1] > DARKEST) & (x[:, 1] < 1.0)]
    if len(x) * sample.step < MIN_PIXELS:
        return None
    level = ((x[:, 1] - DARKEST) / (1.0 - DARKEST) * LEVELS).astype(np.intp)
    red = _closeness(x[:, 0], x[:, 1])
    blue = _closeness(x[:, 2], x[:, 1])
    votes = []
    for number in range(LEVELS):
        chosen = level == number
        count = int(chosen.sum())
        if count > MIN_LEVEL_SHARE * len(x):
            votes.append(np.sqrt(red[:, chosen] @ blue[:, chosen].T / count))
    if len(votes) < MIN_LEVELS:
        return None
    score = np.mean(votes, axis=0)
    r, b = np.unravel_index(int(score.argmax()), score.shape)
    last = len(SEARCH) - 1
    if r in (0, last) or b in (0, last):
        return None
    return float(SEARCH[r]), float(SEARCH[b])


def damped(factors: Factors, strength: float) -> Factors:
    """The part of the factors that is applied; (1, 1) without a lack of red."""
    red, blue = factors
    share = (
        strength
        * _ramp(red, RED_RAMP)
        * _ramp(blue, BLUE_HIGH_RAMP)
        * _ramp(blue, BLUE_LOW_RAMP)
    )
    return math.pow(red, share), math.pow(blue, share)


def check_white(
    sample: DensitySample, d_min: Triple, d_white: Triple, strength: float
) -> CheckedWhite | None:
    """The corrected white point, or None where the measured one stands.

    Only the ratio of the channels changes. The level, the mean range over
    the channels, is kept.
    """
    if strength <= 0.0:
        return None
    found = white_factors(sample, d_min, d_white)
    if found is None:
        return None
    factors = damped(found, strength)
    if factors == (1.0, 1.0):
        return None
    own = _spread(d_min, d_white)
    spread = own * np.array([factors[0], 1.0, factors[1]])
    spread *= own.mean() / spread.mean()
    r, g, b = np.asarray(d_min, np.float64) + spread
    return CheckedWhite((float(r), float(g), float(b)), factors)


def white_note(factors: Factors | None) -> str:
    """ASCII text for the description and log; empty without a correction."""
    if factors is None:
        return ""
    return f"R x{factors[0]:.3f} B x{factors[1]:.3f}"


def _spread(d_min: Triple, d_white: Triple) -> npt.NDArray[np.float64]:
    lo = np.asarray(d_min, np.float64)
    return np.maximum(np.asarray(d_white, np.float64) - lo, MIN_SPREAD)


def _closeness(
    channel: npt.NDArray[np.float64], green: npt.NDArray[np.float64]
) -> npt.NDArray[np.float64]:
    """Per factor and pixel: 1 where the channel equals green, falling to 0."""
    off = channel / SEARCH[:, None] - green
    return np.asarray(np.exp(-(off**2) / (2.0 * NEUTRAL_WIDTH**2)), np.float64)


def _ramp(value: float, ends: tuple[float, float]) -> float:
    """0 at the first end and before it, 1 at the second and beyond."""
    start, full = ends
    return min(max((value - start) / (full - start), 0.0), 1.0)
