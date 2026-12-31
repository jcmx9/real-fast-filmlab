"""Look (contrast, saturation) for TIFF, JPEG and DNG.

Three steps: `measure_sampled` reads statistics from a neutral image,
`look_params` turns statistics into parameters, `apply_look_params` applies
them to an sRGB-encoded image. `apply_look_linear` transfers this correction
to the linear data for all formats, after any exposure compensation.
The look has two parts: a base part that every picture gets (the neutral
picture is scene-linear and looks flat without a rendering curve) and a
top-up for flat or pale rolls from the roll group's median statistics. All
statistics are taken on the neutral image (crossover applied).
"""

from dataclasses import dataclass, field, replace

import numpy as np
import numpy.typing as npt

from real_fast_filmlab.core.color import srgb_decode, srgb_encode
from real_fast_filmlab.core.converter import FloatImage
from real_fast_filmlab.core.exposure import MAX_EV, apply_exposure

CHUNK_ROWS = 256

LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)

# Correction strength per image kind (scales the contrast).
COLOR_STRENGTH = 1.0
BW_STRENGTH = 0.5

# Base look of every picture (config: contrast, saturation).
BASE_CONTRAST = 0.30
BASE_SATURATION = 1.0  # none: a colourful film needs no more, a pale one is topped up
MAX_TOTAL_CONTRAST = 0.8  # base + top-up never exceeds this
MAX_TOTAL_SATURATION = 1.6
BLEND_WIDTH = 0.125  # sRGB interval beyond the contrast pivot

# Top-up contrast: clip(SPREAD_TARGET - spread, 0, MAX_CONTRAST) * strength.
SPREAD_TARGET = 0.70
MAX_CONTRAST = 0.35

# Saturation: 1 + SAT_GAIN * (CHROMA_TARGET - mean chroma), limited to [1, MAX].
CHROMA_TARGET = 0.10
SAT_GAIN = 1.5
MAX_SATURATION = 1.15
CHROMA_FULL = 0.5  # chroma at which the saturation boost fades out completely

SAMPLE_STEP = 4


@dataclass(frozen=True)
class LookStats:
    """Look statistics of a neutral sRGB image or of a roll group's median."""

    spread: float  # p95 - p5 of the luminance
    chroma: float  # mean of max - min over the channels; 0 for BW
    # Linear mid-tone for exposure metering only, before encoding.
    mid: float | None = field(default=None, compare=False)
    upper: float | None = field(default=None, compare=False)
    shadow_lift: float = field(default=0.0, compare=False)


@dataclass(frozen=True)
class LookParams:
    """Parameters of the look; contrast 0 and saturation 1 = identity."""

    contrast: float  # nominal mix of the S-curve
    saturation: float
    is_bw: bool
    shadow_protection: float = 0.0
    highlight_protection: float = 0.0

    def for_exposure(
        self, ev: float, lift: float, roll_ev: float = 0.0
    ) -> "LookParams":
        """Protect corrected tones in proportion to this output's adjustments.

        A roll whose centre is itself dark or bright needs a common floor
        on that side. Otherwise neighbours in a bracket can trade places
        as their individual corrections cross zero. The roll term only
        affects the curve and never adds another exposure adjustment.
        """
        return replace(
            self,
            shadow_protection=max(0.0, ev / MAX_EV, roll_ev / MAX_EV, lift),
            highlight_protection=max(0.0, -ev / MAX_EV, -roll_ev / MAX_EV),
        )


@dataclass(frozen=True)
class ToneCorrection:
    """Effective exposure and contrast for a given output."""

    ev: float
    shadow_lift: float
    look: LookParams

    def apply(self, linear: FloatImage, cam_to_srgb: FloatImage | None) -> None:
        apply_exposure(
            linear, self.ev, shadow_lift=self.shadow_lift, cam_to_srgb=cam_to_srgb
        )
        apply_look_linear(linear, self.look, cam_to_srgb)


def measure_sampled(sample: FloatImage) -> LookStats:
    """Spread and mean chroma of pixels taken with `inner_sample`."""
    img = np.clip(sample, 0.0, 1.0)
    lum = _luminance(img)
    chroma = 0.0
    if img.ndim == 3:
        chroma = float((img.max(axis=2) - img.min(axis=2)).mean())
    return LookStats(
        spread=float(np.percentile(lum, 95) - np.percentile(lum, 5)),
        chroma=chroma,
    )


def look_params(
    stats: LookStats,
    is_bw: bool,
    roll_tone: LookStats | None = None,
    *,
    base_contrast: float = 0.0,
    base_saturation: float = 1.0,
) -> LookParams:
    """Contrast and saturation: the base look plus the top-up.

    The top-up comes from `roll_tone` (the roll group's median spread and
    chroma) or, if None, from the frame's own statistics. contrast =
    base_contrast + top-up (at most MAX_TOTAL_CONTRAST); saturation =
    base_saturation x top-up (at most MAX_TOTAL_SATURATION; BW: 1).
    Exposure protection is set separately for each output.
    """
    strength = BW_STRENGTH if is_bw else COLOR_STRENGTH
    tone = stats if roll_tone is None else roll_tone
    top_up = strength * float(np.clip(SPREAD_TARGET - tone.spread, 0.0, MAX_CONTRAST))
    contrast = min(MAX_TOTAL_CONTRAST, max(0.0, base_contrast) + top_up)
    saturation = 1.0
    if not is_bw:
        boost = float(
            np.clip(1.0 + SAT_GAIN * (CHROMA_TARGET - tone.chroma), 1.0, MAX_SATURATION)
        )
        saturation = min(MAX_TOTAL_SATURATION, max(1.0, base_saturation) * boost)
    return LookParams(contrast, saturation, is_bw)


def apply_look_params(srgb: FloatImage, params: LookParams) -> FloatImage:
    """Apply S-curve and saturation; no statistics are taken.

    Memory: one working copy of `srgb` plus at most one full-size temporary;
    every step uses explicit in-place operations instead of relying on
    NumPy's temporary elision (not available on every platform).
    """
    out = np.clip(srgb, 0.0, 1.0).astype(np.float32, copy=False)
    is_color = out.ndim == 3
    if params.contrast > 0.0:
        for start in range(0, len(out), CHUNK_ROWS):
            block = out[start : start + CHUNK_ROWS]
            if is_color:
                linear = srgb_decode(block, inplace=True)
                _colour_contrast(linear, params)
                srgb_encode(linear, inplace=True)
            else:
                _contrast(block, params)
    if is_color and params.saturation > 1.0:
        _saturate_inplace(out, params.saturation)
    np.clip(out, 0.0, 1.0, out=out)
    return out


def _contrast(out: FloatImage, params: LookParams) -> None:
    strength = params.contrast
    # mix (1 - s) * x + s * x^2 / (x^2 + (1 - x)^2), built in one
    # temporary; the denominator is 2x^2 - 2x + 1 >= 0.5
    curve = np.multiply(out, np.float32(2.0))
    curve -= np.float32(2.0)
    curve *= out
    curve += np.float32(1.0)
    np.divide(out, curve, out=curve)
    curve *= out
    if params.shadow_protection or params.highlight_protection:
        # Reduce only the displacement from identity. Blend back into
        # the other half with zero slope at the pivot and at the join.
        curve -= out
        for protection, direction in (
            (params.shadow_protection, 1),
            (params.highlight_protection, -1),
        ):
            if protection:
                blend = out - np.float32(0.5)
                blend *= np.float32(direction / BLEND_WIDTH)
                np.clip(blend, 0.0, 1.0, out=blend)
                slope = blend * np.float32(-2.0)
                slope += np.float32(3.0)
                blend *= blend
                blend *= slope
                del slope
                blend *= np.float32(protection)
                blend += np.float32(1 - protection)
                curve *= blend
        curve *= np.float32(strength)
        out += curve
        return
    curve *= np.float32(strength)
    out *= np.float32(1.0 - strength)
    out += curve
    del curve


def _colour_contrast(rgb: FloatImage, params: LookParams) -> None:
    """Apply the grey curve to luminance without changing colour ratios.

    The same gain is applied to all three linear channels. As the brightest
    channel approaches white, fade the change by the remaining headroom
    relative to a grey of the same luminance. Greys keep the full curve.
    """
    y = rgb @ LUMA
    encoded = srgb_encode(y)
    _contrast(encoded, params)
    target = srgb_decode(encoded, inplace=True)
    gain = (target - y) / np.maximum(y, 1e-8)
    peak = rgb.max(axis=2)
    gain *= (1 - peak) / np.maximum(1 - y, 1e-8)
    rgb *= (1 + gain)[..., None]


def is_identity(params: LookParams) -> bool:
    """True if the look changes nothing (no contrast, no saturation boost)."""
    return params.contrast <= 0.0 and (params.is_bw or params.saturation <= 1.0)


def apply_look_linear(
    linear: FloatImage,
    params: LookParams,
    cam_to_srgb: npt.NDArray[np.floating] | None = None,
) -> None:
    """Apply the TIFF/JPEG correction to scene-linear data, in place.

    Per pixel (in row chunks): x = cam_to_srgb @ camera (colour; BW: the
    mono value), c = x limited to [0, 1], then
    x' = decode(apply_look_params(encode(c))) + (x - c) and back to camera
    space with the inverse matrix. Inside [0, 1] the result, converted to sRGB
    and encoded for the JPEG, gives the corrected sRGB values. Values
    outside [0, 1] keep their distance to the end of the range (slope 1), so
    highlights above the white point and shadows below the black point stay
    as recoverable as before. The curve is continuous at 0 and 1.
    """
    if is_identity(params):
        return
    is_colour = linear.ndim == 3
    matrix = inverse = None
    if cam_to_srgb is not None and linear.ndim == 3:
        matrix = np.asarray(cam_to_srgb, np.float32)
        try:
            inverse = np.linalg.inv(matrix.astype(np.float64)).astype(np.float32)
        except np.linalg.LinAlgError:
            matrix = None
    for start in range(0, linear.shape[0], CHUNK_ROWS):
        rows = slice(start, start + CHUNK_ROWS)
        x = linear[rows] @ matrix.T if matrix is not None else linear[rows].copy()
        clipped = np.clip(x, 0.0, 1.0)
        x -= clipped  # the part outside [0, 1]
        if is_colour and params.contrast > 0.0:
            _colour_contrast(clipped, params)  # works on linear light
            np.clip(clipped, 0.0, 1.0, out=clipped)
        if not is_colour or params.saturation > 1.0:
            left = replace(params, contrast=0.0) if is_colour else params
            clipped = srgb_encode(clipped, inplace=True)
            clipped = srgb_decode(apply_look_params(clipped, left), inplace=True)
        x += clipped
        if matrix is not None and inverse is not None:
            linear[rows] = x @ inverse.T
        else:
            linear[rows] = x


def _saturate_inplace(out: FloatImage, saturation: float) -> None:
    """Chroma-weighted boost: pale pixels gain most, vivid ones keep theirs."""
    factor = out.max(axis=2)
    factor -= out.min(axis=2)  # chroma
    factor *= np.float32(1.0 / CHROMA_FULL)
    np.clip(factor, 0.0, 1.0, out=factor)
    # 1 + (saturation - 1) * (1 - clipped chroma)
    factor *= np.float32(1.0 - saturation)
    factor += np.float32(saturation)
    lum = _luminance(out)[..., None]
    out -= lum
    out *= factor[..., None]
    out += lum


def inner_sample(plane: FloatImage, inset: float) -> FloatImage:
    """Inner measurement window, every SAMPLE_STEP-th pixel (a view)."""
    height, width = plane.shape[:2]
    dh, dw = int(height * inset), int(width * inset)
    inner = plane[dh : height - dh, dw : width - dw]
    return inner[::SAMPLE_STEP, ::SAMPLE_STEP]


def _luminance(img: FloatImage) -> FloatImage:
    if img.ndim == 2:
        return img
    return (img @ LUMA).astype(np.float32, copy=False)
