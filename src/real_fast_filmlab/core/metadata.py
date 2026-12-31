"""Processing description embedded in every output file."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from real_fast_filmlab.core.converter import (
    FloatImage,
    ToneParams,
    Triple,
    mono_weights,
)
from real_fast_filmlab.core.geometry import FrameGeometry, Rect
from real_fast_filmlab.core.look import LookParams, ToneCorrection

_TRANSLITERATION = str.maketrans(
    {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "\N{DEGREE SIGN}": " deg"}
)
CROP_REASON_MARKER = " | crop: "  # the reason is always the last part


def describe(
    *,
    version: str,
    is_bw: bool,
    d_min_used: Triple,
    fallback_applied: bool,
    confident: bool,
    aspect: str,
    crossover: str = "",
    white: str = "",
    reason: str = "",
    details: tuple[str, ...] = (),
) -> str:
    """One ASCII line documenting how the frame was processed.

    `crossover` (crossover_note) is added as `crossover: <note>`
    when not empty, `white` (white_note) as `white: <note>`; `reason`
    (FrameGeometry.reason) is appended last as `crop: <reason>`.
    """
    d_min = (
        _numbers(d_min_used)
        if details
        else ",".join(f"{value:.3f}" for value in d_min_used)
    )
    parts = [
        f"rffilmlab {version}",
        "bw" if is_bw else "color",
        f"dmin={d_min}",
        f"fallback={'yes' if fallback_applied else 'no'}",
        f"crop={aspect if confident else 'uncertain'}",
    ]
    if crossover:
        parts.append(f"crossover: {crossover}")
    if white:
        parts.append(f"white: {white}")
    parts.extend(details)
    if reason:
        parts.append(f"crop: {reason}")
    text = " | ".join(parts).translate(_TRANSLITERATION)
    return text.encode("ascii", "replace").decode("ascii")


def _numbers(values: Iterable[float]) -> str:
    """Nine significant digits suffice to recover float32 measurements."""
    return ",".join(f"{value:.9g}" for value in values)


type OutputFormat = Literal["DNG", "TIFF", "JPEG"]


@dataclass(frozen=True, kw_only=True)
class DevelopmentRecord:
    """One calibrated frame, with effective adjustments for each output.

    No file names, group indices or other batch-dependent bookkeeping.
    Keep the console summary short and the crop reason at the end of both.
    """

    version: str
    tone: ToneParams
    base_source: Literal["edge", "estimate", "roll"]
    black: float
    crossover_note: str
    look: LookParams
    camera_to_srgb: FloatImage | None
    geometry: FrameGeometry
    source_shape: tuple[int, int]
    offset: tuple[int, int]
    rotate: int
    mirror: bool
    crop: Rect
    exposure_compensation: float
    compensation_ev: float
    dng_exposure_compensation: bool
    integer_dng: bool
    grain_reduction: float
    sharpening: float
    jpeg_quality: int
    shadow_lift: float = 0.0
    roll_contrast_ev: float = 0.0
    white_note: str = ""

    def strength(self, output: OutputFormat) -> float:
        if output == "DNG" and not self.dng_exposure_compensation:
            return 0.0
        return self.exposure_compensation

    def correction(self, output: OutputFormat) -> ToneCorrection:
        strength = self.strength(output)
        ev = self.compensation_ev * strength if strength else 0.0
        lift = self.shadow_lift * strength
        look = self.look.for_exposure(ev, lift, self.roll_contrast_ev * strength)
        return ToneCorrection(ev, lift, look)

    def description(self, output: OutputFormat | None = None) -> str:
        return describe(
            version=self.version,
            is_bw=self.look.is_bw,
            d_min_used=self.tone.d_min,
            fallback_applied=self.base_source == "roll",
            confident=not self.geometry.needs_review,
            aspect=self.geometry.aspect,
            crossover=self.crossover_note,
            white=self.white_note,
            reason=self.geometry.reason,
            details=self._details(output) if output else (),
        )

    def _details(self, output: OutputFormat) -> tuple[str, ...]:
        encodings = {
            "DNG": "LinearRaw-uint16" if self.integer_dng else "LinearRaw-float16",
            "TIFF": "ProPhoto-RGB-16",
            "JPEG": "sRGB-8",
        }
        region = self.crop
        correction = self.correction(output)
        matrix = self.geometry.alignment(self.source_shape)
        matrix[0] += self.offset[0] * matrix[2]
        matrix[1] += self.offset[1] * matrix[2]
        colour = (
            "mono_weights=" + _numbers(mono_weights(self.tone.d_min))
            if self.camera_to_srgb is None
            else "camera_to_srgb=" + _numbers(self.camera_to_srgb.ravel().tolist())
        )
        fields = (
            f"format={output}",
            f"encoding={encodings[output]}",
            f"base_source={self.base_source}",
            f"dwhite={_numbers(self.tone.d_white)}",
            f"gamma={self.tone.gamma:.9g}",
            f"k={_numbers(self.tone.crossover)}",
            f"black={self.black:.9g}",
            colour,
            f"contrast={self.look.contrast:.9g}",
            f"saturation={self.look.saturation:.9g}",
            f"angle_deg={self.geometry.angle_deg:.9g}",
            f"perspective={'yes' if self.geometry.perspective else 'no'}",
            f"alignment={_numbers(matrix.ravel().tolist())}",
            f"mirror={'yes' if self.mirror else 'no'}",
            f"rotate={self.rotate}",
            f"crop_xywh={region.left},{region.top},{region.width},{region.height}",
            f"exposure_compensation={self.strength(output):.9g}",
            f"ev={correction.ev:.9g}",
            f"shadow_lift={correction.shadow_lift:.9g}",
            f"shadow_protection={correction.look.shadow_protection:.9g}",
            f"highlight_protection={correction.look.highlight_protection:.9g}",
            f"grain_reduction={0.0 if output == 'DNG' else self.grain_reduction:.9g}",
            f"sharpening={0.0 if output == 'DNG' else self.sharpening:.9g}",
        )
        return fields + (
            (f"jpeg_quality={self.jpeg_quality}",) if output == "JPEG" else ()
        )
