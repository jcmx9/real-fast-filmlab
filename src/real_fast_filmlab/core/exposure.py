"""Bounded, colour-neutral exposure compensation and shadow lift."""

import math

import cv2
import numpy as np

from real_fast_filmlab.core.converter import FloatImage, Triple

LOG_TWO = math.log10(2.0)  # stops to optical density, before film gamma
GREY = 0.18
MAX_EV = 0.5
COMPENSATION = 0.4  # fraction of a small error, before limiting
SHADOW_JOIN = 0.02
LIFT_AMOUNT = 0.2  # height of the shadow curve in linear light
LIFT_SHOULDER = 0.012  # brightness at which the lift starts to level off
LIFT_TOE = 0.0005  # fade-in above black
CHUNK_ROWS = 256


def compensation_ev(mid: float | None, roll_mid: float | None) -> float:
    """Moderate, continuous reduction of a likely exposure error.

    A comparable roll sets the centre in stops, nudged at most 1/3 stop
    towards middle grey. With no reference, the more uncertain comparison
    to middle grey alone still cannot yield a change beyond half a stop.
    """
    if mid is None:
        return 0.0
    target = math.log2(GREY)
    if roll_mid is not None:
        reference = math.log2(max(roll_mid, 1e-6))
        target = reference + math.tanh(target - reference) / 3
    difference = target - math.log2(max(mid, 1e-6))
    return MAX_EV * math.tanh(COMPENSATION * difference / MAX_EV)


def smoothstep(value: float) -> float:
    x = max(0.0, min(1.0, value))
    return float(x * x * (3 - 2 * x))


def _light_area(luminance: FloatImage, mid: float) -> float:
    """Fraction of overlapping 2x2 patches bright throughout.

    An isolated bright sample cannot count. Fade in over both a relative
    and an absolute range so a dark texture alone cannot qualify as light.
    Require multiple patches even on a very small preview.
    """
    pairs = np.minimum(luminance[1:], luminance[:-1])
    patches = np.minimum(pairs[:, 1:], pairs[:, :-1])
    low, high = max(0.05, 8 * mid), max(0.14, 24 * mid)
    x = np.clip((patches - low) / (high - low), 0.0, 1.0)
    return float((x * x * (3 - 2 * x)).sum(dtype=np.float64)) / max(patches.size, 1000)


def shadow_recovery(
    luminance: FloatImage,
    density: FloatImage,
    base: Triple,
    gamma: float,
    *,
    mid: float,
    upper: float,
) -> float:
    """Backlight evidence from the inner preview grid, before encoding.

    The 95th percentile detects broad light. Smaller windows can also
    qualify when enough neighbouring samples agree. For both, require
    shadow detail above film base, measured in stops after averaging
    grain. Only the measurement uses neighbourhoods, never the rendering.
    """
    dark = smoothstep(1.5 - 4 * mid / GREY)
    if not dark or upper <= 0:
        return 0.0
    area = _light_area(luminance, mid)
    if area <= 0.001:
        return 0.0
    small = smoothstep((area - 0.001) / 0.009)
    stops = math.log2(upper / max(mid, 1e-6))
    broad = smoothstep((stops - 3) / 2) * smoothstep(upper / GREY - 0.5)
    support = smoothstep((area - 0.001) / 0.002)
    local = cv2.blur(density.mean(axis=2), (4, 4))
    low, centre, high = np.percentile(local, [10, 50, 65])
    step = gamma * LOG_TWO
    above_base = smoothstep(((centre - np.mean(base)) / step - 0.6) / 0.9)
    detail = smoothstep(((high - low) / step - 0.4) / 0.7)
    return dark * above_base * detail * max(small, broad * support)


def apply_exposure(
    linear: FloatImage,
    ev: float,
    *,
    shadow_lift: float = 0.0,
    cam_to_srgb: FloatImage | None = None,
) -> None:
    """Apply one colour-preserving gain per pixel, in place.

    The brightest channel alone sets the gain: fade in as it rises above
    black, fade out at its white. A weak or slightly negative channel in
    coloured shadows neither blocks the lift nor turns grain into blotches,
    and differently coloured shadows keep their order.
    When raising exposure or lifting shadows, respect the smaller of camera
    and output headroom. The linear sRGB to ProPhoto transform is a convex
    combination in each row, so the sRGB maximum also bounds ProPhoto.
    Preserve existing RAW reserves.
    """
    if ev == 0 and not shadow_lift:
        return
    change = np.float32(math.exp2(ev) - 1.0)
    for start in range(0, linear.shape[0], CHUNK_ROWS):
        pixels = linear[start : start + CHUNK_ROWS]
        hi = pixels.max(axis=2) if pixels.ndim == 3 else pixels
        limit = hi
        if cam_to_srgb is not None and pixels.ndim == 3 and (ev > 0 or shadow_lift):
            output_peak = (pixels @ cam_to_srgb.T).max(axis=2)
            limit = np.maximum(hi, output_peak)
        x = np.clip(limit / np.float32(SHADOW_JOIN), 0.0, 1.0)
        fade = x * x * (3.0 - 2.0 * x)
        room = 1.0 - np.clip(limit if ev > 0 else hi, 0.0, 1.0) ** 2
        gain = 1.0 + change * fade * room * room
        if shadow_lift:
            # Lift a shaded subject without scaling the white point. On
            # any ray of constant colour the extra term vanishes smoothly
            # at either limit. The bounded multiplier vanishes at black
            # as well, so DNG headroom on either side is untouched.
            peak = np.clip(limit, 0.0, 1.0)
            toe = peak / (peak + np.float32(LIFT_TOE))
            gain += (
                np.float32(LIFT_AMOUNT * shadow_lift)
                * toe
                * (1 - peak) ** 2
                / (peak + np.float32(LIFT_SHOULDER))
            )
        pixels *= gain[..., None] if pixels.ndim == 3 else gain
