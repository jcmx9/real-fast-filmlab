"""Frame detection (OpenCV + projection profiles) and per-frame density statistics."""

import itertools
import math
import warnings
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from functools import partial
from typing import Literal, NamedTuple

import cv2
import numpy as np
import numpy.typing as npt

from real_fast_filmlab.core.boundaries import clear_corners, refine
from real_fast_filmlab.core.color import (
    D65_WHITE,
    apply_matrix,
    camera_to_srgb_matrix,
    srgb_encode,
)
from real_fast_filmlab.core.converter import (
    MIN_SPREAD,
    NO_CROSSOVER,
    FloatImage,
    ToneParams,
    Triple,
    apply_black_point,
    black_point,
    density_to_linear,
    mono_weights,
    normalize_density,
    to_density,
    to_mono,
)
from real_fast_filmlab.core.crossover import (
    EMPTY_SAMPLE,
    DensitySample,
    sample_window,
)
from real_fast_filmlab.core.exposure import shadow_recovery
from real_fast_filmlab.core.film_base import measure_base
from real_fast_filmlab.core.geometry import (
    CROP_INSET,
    EDGE_INSET,
    MEASURE_INSET,
    EdgeProfiles,
    FrameGeometry,
    Rect,
    deskew,
    same_proportions,
)
from real_fast_filmlab.core.look import LUMA, LookStats, inner_sample, measure_sampled

ASPECTS: dict[str, float] = {"1:1": 1.0, "6x7": 1.24, "6x4.5": 1.35, "3:2": 1.5}
PREVIEW_EDGE = 1000
EDGE_BAND_FRACTION = 0.6
RIM_LINES = 2  # preview lines cut behind the clear rim of a frame (see _clear_rim)
RIM_SHADOW = 2  # x crop_inset: clear film this far inside is picture, not rim
GAP_FRACTION = 0.9
OUTSIDE_FRACTION = 0.5  # a line of the film box with more than this outside the film
EDGE_FACTOR = 2.5  # border: edge score >= this x the segment's typical score
EDGE_WINDOW = 0.06  # search window around a segment end, fraction of the axis
# Narrow bar between two frames (thinner than the window of the local std)
# Measured on the strip generator of the tests (synth.make_strip: five formats,
# bars of 0.5-6 % of the picture length, a neighbour on one or both sides,
# colour and BW, blur 0-3 pixels, turned 0-3 degrees; 2800 cases): without
# the bars 1019 frames were confident in a wrong format and 701 uncertain,
# with these values 30 and 62. 29 of the 30 have a bar of 0.5 % under 2-3
# pixels of blur, which no longer shows.
# A clear line in the picture near its border looks like such a bar. On 512
# frames with one (synth.make_framed(line=...): four formats, both ways up,
# the line 1-3.5 % from one of the four sides, 3 or 6 pixels wide, sharp and
# blurred) 320 were cut at the line and confident as long as every bar near
# an end ended the frame; with BAR_EXACT and BAR_FIT deciding none is, and
# the numbers of the strip generator stay 30 and 62.
BAR_SPAN = 0.04  # a bar is at most this x the longer side of the film box wide
BAR_MIN = 2  # lines: a single line near an end of the frame does not end it
BAR_FLOOR = 0.30  # density above the base at the bottom of a bar (blur fills it)
BAR_SHARE = 0.3  # the bar shows as a valley on this share of the lines across
BAR_FAINT_DEPTH = 2.0  # x gap_delta: a faint bar is a valley this deep, any bottom
BAR_FIT = 0.5  # x aspect_tol: a frame between bars that fits a format this well
BAR_EXACT = 0.01  # a frame this near to its format is one, whatever a line says
# Picture before a bar near an end: the share of a line that is film. On
# real scans the lines between the edge of the film box and the rebate were
# film to 65-92 % (a holder's clips and the rim of its window reach into
# them), in a picture every line is film to 100 %.
BAR_SOLID = 0.95
BAR_NOTE = "narrow bar to the neighbouring frame"
BAR_LINE_NOTE = "line across the frame taken for picture, not for a bar"
BAR_OPEN_NOTE = "bar inside the frame, undecided between one frame and two"
BAR_FAINT_NOTE = "faint line across the frame, a bar lost in blur or picture"
# along the film / across it: a bar tells which way the film runs
FILM_ASPECTS: dict[str, float] = {
    "1:1": 1.0,
    "6x7": 1.24,
    "6x4.5": 1.0 / 1.35,
    "3:2": 1.5,
}
# Deskew from the outer frame edges
EDGE_BAND = 0.04  # band per side of each edge, x longer side of the rough frame
COARSE_STEP = 0.25  # degrees between angles of the coarse search
FINE_STEP = 0.02  # degrees between angles of the fine search around the coarse best
MIN_GAIN = 0.01  # below this score gain over 0 deg: no edge, minAreaRect fallback
# Translucent holder strips
HOLDER_P10 = 0.8  # holder line: 10th percentile >= this x holder_min above base
HOLDER_STEP = 0.005  # base-like line within this fraction of the long edge
STRIP_FRAME_SHARE = 0.005  # holder strip inside a frame: this share of its area
STRIP_AREA_SLACK = 0.03  # a frame freed of strips may be this much smaller still
# Bare-light strips along the image border
BORDER_MARGIN = 0.02  # border ignored for the first base estimate, x long edge
BARE_GAP = 0.2  # density below the first base estimate: bare light, not film
RIM_COVERAGE = 0.8  # clear along this share of all four sides: a film edge, not light
# Bare light beside the film, wider than the border margin (see _lit_beside_film).
# Measured on real scans: 4 of 5 BW negatives in a holder whose window the
# film did not fill (a wedge beside the film end, a strip behind it; 0.5-2.5 %
# of the image, 0.31 clearer than the film) had the light taken for the film
# base; with these values all 4 have the film's. 35 of 36 other real scans
# (colour and BW, five cameras) keep frame and film base to the last digit,
# one has a film base 0.01 denser in one channel (clear specks left out).
BOX_PERCENTILE = 0.05  # the clearest pixels: the first guess for the film box
LINE_FLAT = 0.05  # pixels of a clear line lie this close to the line's median
LINE_RANGE = 1.0  # a line this far above the clearest pixels is no film base
LINE_SURE = 2  # votes of a line with picture on both sides (others have one)
# Does the picture show colour? Small coloured details count, so a very high
# percentile. Only a hint: the film (colour or black and white) is given, not
# measured. Sensor noise in dense picture parts differs from channel to
# channel and reads as colour in small blocks; "coloured" is therefore said
# only of a clear deviation of large blocks, where noise has averaged out.
BW_PERCENTILE = 99.9
BW_BLOCK = 4  # pixels of the preview per block: no colour even in details
COLOUR_BLOCK = 16  # ... per block for a colour nobody can take for noise
TONE_GROUPS = 10  # groups of equal tone within which colours are compared
COLOUR_CLEAR = 2.0  # x bw_threshold: this much deviation is colour for certain

BARE_NOTE = "bare light (no film) ignored for the film base"
# Bare light in patches inside the film (perforation): seen, not corrected
PATCH_DECILE = 10.0  # the clearest pixels that are searched for a second cluster
PATCH_BIN = 0.02  # density bin of that search
PATCH_VALLEY = 0.1  # valley: bins with at most this x the highest bin below
PATCH_SPAN = 0.25  # a patch is at most this x the long edge in either direction
PATCH_MIN_PIXELS = 9  # smaller specks are noise, not patches
PATCH_MIN_COUNT = 4  # perforation repeats; a single clear spot is a deep shadow
PATCH_AREA_RATIO = 4.0  # ... and its holes are alike: largest / smallest area
PATCH_NOTE = (
    "patches of bare light inside the film (perforation?): "
    "the film base may be measured on them"
)

# Slide or negative (see _slide_check). Measured: the red range of 27 real
# colour negatives lies between 0.47 and 1.13, one more scan whose film base
# was measured on bare light has 1.32; the synthetic slides of the tests
# all reach `slide_range` (1.7). The doubt begins at 1.4, above every real
# negative at hand. With the straight line of a negative (gradation 0.6 in
# red) 1.7 is reached about three stops above a normal exposure of a white
# subject: a negative overexposed that far is taken for a slide.
SLIDE_DOUBT = 0.3  # red range this far below slide_range: doubtful without a mask

type BoolMask = npt.NDArray[np.bool_]
type SlideVerdict = Literal["negative", "doubt", "slide"]
type Film = Literal["color", "bw"]  # what the scans are: given, never guessed
type Tint = Literal["none", "unsure", "colour"]  # what the picture looks like
type Span = tuple[int, int]


@dataclass(frozen=True)
class AnalyzerSettings:
    """Thresholds for frame detection and statistics."""

    holder_delta: float = 1.8
    holder_min: float = 1.0
    gap_delta: float = 0.10
    gap_std: float = 0.03
    loose_delta: float = 0.15
    loose_std: float = 0.08
    aspect_tol: float = 0.08
    dmin_percentile: float = 0.2
    white_percentile: float = 99.5
    edge_white: float = 0.10
    bw_threshold: float = 0.03
    crop_inset: float = CROP_INSET
    measure_inset: float = MEASURE_INSET
    min_skew_deg: float = 0.2
    max_skew_deg: float = 5.0
    gamma_color: float = 0.6
    gamma_bw: float = 0.65
    slide_range: float = 1.7
    slide_mask: float = 0.25
    film: Film = "color"
    perspective: bool = False


@dataclass(frozen=True, eq=False)
class LookSample:
    """Preview density on the look grid of the inner window.

    The pixels the look statistics and the black point read (every SAMPLE_STEP-th
    pixel), with the gamma and camera matrix of the neutral preview: enough to
    measure the look statistics again with a crossover exponent.
    """

    density: FloatImage  # (rows, cols, 3)
    gamma: float
    xyz_to_cam: npt.NDArray[np.floating]


PICTURE_STEP = 8  # preview pixels per pixel of the picture kept for comparison
EMPTY_PICTURE = np.empty((0, 0), np.float32)
EMPTY_LOOK_SAMPLE = LookSample(np.empty((0, 0, 3), np.float32), 1.0, np.eye(3))


@dataclass(frozen=True)
class SlideCheck:
    """Whether the scan is a negative, a slide or in doubt, and the evidence.

    `red_range`: density range of the picture above the film base in the red
    channel. `mask`: how much denser the film base is in blue than in red,
    against what the camera sees as neutral (None without a usable camera
    matrix). See _slide_check.
    """

    verdict: SlideVerdict = "negative"
    red_range: float = 0.0
    mask: float | None = None


NO_SLIDE = SlideCheck()


@dataclass(frozen=True)
class FrameAnalysis:
    """Everything pass 2 needs to convert one frame.

    `exposure` is the scan exposure (RawImage.exposure): the roll context
    needs it to compare film bases of scans taken with different exposures.
    `density_sample` (inner window, at most 1 MiB) lets the roll context
    measure the crossover with the film base it finally uses, `look_sample`
    (1/16 of the inner window) re-measures the look statistics with the
    crossover. `picture` is the crop as a small image of the mean density above
    the film base: it tells scans of one negative (core.negatives).
    `slide`: whether the scan looks like a slide rather than a negative (see
    _slide_check). `is_bw` is the film the scan was given as
    (AnalyzerSettings.film); `tint` what the picture itself looks like (see
    _tint), for a note when the two contradict each other.
    """

    geometry: FrameGeometry
    d_min: Triple
    d_white: Triple
    is_bw: bool
    look_stats: LookStats
    slide: SlideCheck = field(default=NO_SLIDE, compare=False)
    tint: Tint = field(default="unsure", compare=False)
    exposure: float | None = field(default=None, compare=False)
    density_sample: DensitySample = field(
        default=EMPTY_SAMPLE, compare=False, repr=False
    )
    look_sample: LookSample = field(
        default=EMPTY_LOOK_SAMPLE, compare=False, repr=False
    )
    picture: FloatImage = field(
        default_factory=lambda: EMPTY_PICTURE, compare=False, repr=False
    )

    base_measured: bool = field(default=False, compare=False)
    base_blurred: bool = field(default=False, compare=False)

    @property
    def positive(self) -> bool:
        """The scan is taken for a slide (a positive)."""
        return self.slide.verdict == "slide"

    @property
    def signature(self) -> tuple[float, float]:
        """Hue of the film base: (R - G, B - G) in density."""
        r, g, b = self.d_min
        return (r - g, b - g)


def analyze(
    rgb: FloatImage,
    settings: AnalyzerSettings,
    xyz_to_cam: npt.NDArray[np.floating] | None = None,
    exposure: float | None = None,
    frame: FrameGeometry | None = None,
) -> FrameAnalysis:
    """Detect the frame and measure film base, white point, colour/BW and look.

    `xyz_to_cam` is the camera matrix of the RAW (identity when omitted); it
    affects the look statistics and tells what the camera sees as neutral
    (see _slide_check). `exposure` is passed on unchanged.
    The white point and the samples for crossover and look are measured in
    the inner window (measure_inset); bright picture parts near the border
    of a confident crop may raise the white point a little (see _edge_white).

    `frame` replaces the detected frame (the roll's frame size, fitted to
    this picture's preview): everything measured in the crop or its inner
    window then belongs to that frame, including the boundary reference.

    A `frame` that came with the file (FrameGeometry.given) replaces the
    detection altogether: nothing is searched, and the crop is all the film
    there is. Only the film base is looked for outside it as well (see
    _base_around): a crop set to the picture holds no unexposed film.
    """
    stride = max(1, max(rgb.shape[:2]) // PREVIEW_EDGE)
    density = to_density(rgb[::stride, ::stride])
    original = density
    detected = None
    if frame is not None and frame.given:
        geometry = frame
        shape = (density.shape[0], density.shape[1])
        density = deskew(density, geometry.angle_deg, center=geometry.pivot(shape))
        film = np.zeros(shape, bool)
        film[geometry.crop_rect(shape, settings.crop_inset).slices()] = True
        adjacent = _base_around(
            density.mean(axis=2),
            geometry.crop_rect(shape, settings.crop_inset),
            settings,
        )
    else:
        detected, film = detect_frame(density.mean(axis=2), settings)
        geometry = frame or detected
        density = deskew(density, geometry.angle_deg)
        adjacent = None
    base = measure_base(
        density,
        film,
        geometry.crop_rect(film.shape, inset=0, trimmed=False),
        percentile=settings.dmin_percentile,
        tolerance=settings.gap_std,
        threshold=settings.gap_delta,
        adjacent=adjacent,
    )
    # A roll may supply a smaller frame deep inside a picture. Preserve a
    # supported physical boundary when the new dimensions expose no base.
    measured = base.measured and geometry.confident
    if (
        not measured
        and frame is not None
        and detected is not None
        and detected.confident
    ):
        physical = measure_base(
            density,
            film,
            detected.crop_rect(film.shape, inset=0),
            percentile=settings.dmin_percentile,
            tolerance=settings.gap_std,
            threshold=settings.gap_delta,
        )
        if physical.measured:
            base = physical
            measured = True
    d_min = base.density
    geometry = refine(
        density.mean(axis=2),
        film,
        geometry,
        float(np.mean(d_min)),
        correct=settings.perspective,
    )
    if geometry.perspective:
        h, w = film.shape
        density = cv2.warpPerspective(
            original,
            geometry.alignment((h, w)),
            (w, h),
            borderMode=cv2.BORDER_REPLICATE,
        )
        film = cv2.warpPerspective(
            film.astype(np.uint8),
            geometry.alignment((h, w), upright=True),
            (w, h),
            flags=cv2.INTER_NEAREST,
        ).astype(bool)
    # A slide has no negative-film border. For classification alone, measure
    # its density range over the film when the edge is inconclusive.
    slide_min = d_min
    if (
        not measured
        and not geometry.given
        and settings.slide_range
        and settings.film == "color"
    ):
        slide_min = _triple(
            np.percentile(density[film], settings.dmin_percentile, axis=0)
        )
    if geometry.confident and not geometry.given and geometry.boundary is None:
        geometry = replace(
            geometry, trim=_clear_rim(density.mean(axis=2), geometry, d_min, settings)
        )
    if geometry.boundary is not None:
        geometry = clear_corners(
            density.mean(axis=2), geometry, float(np.mean(d_min)), settings.holder_delta
        )
    # The inner window follows the final, verified crop in both passes.
    crop_rect = geometry.crop_rect(film.shape, settings.crop_inset)
    crop = density[crop_rect.slices()]
    inner = density[crop_rect.inner(settings.measure_inset).slices()]
    white = np.percentile(inner.reshape(-1, 3), settings.white_percentile, axis=0)
    if geometry.confident and settings.edge_white > 0.0:
        white = _edge_white(
            density,
            film,
            crop_rect,
            white,
            settings,
            verified=geometry.boundary is not None and not geometry.needs_review,
        )
    d_white = _triple(white)
    is_bw = settings.film == "bw"
    look_sample = LookSample(
        density=np.array(inner_sample(crop, settings.measure_inset), copy=True),
        gamma=settings.gamma_bw if is_bw else settings.gamma_color,
        xyz_to_cam=np.eye(3) if xyz_to_cam is None else xyz_to_cam,
    )
    look_stats = _look_stats(look_sample, d_min, d_white, is_bw, NO_CROSSOVER)
    tint = _tint(crop, d_min, d_white, settings.bw_threshold)
    return FrameAnalysis(
        geometry=geometry,
        d_min=d_min,
        d_white=d_white,
        is_bw=is_bw,
        look_stats=look_stats,
        slide=_slide_check(
            density[..., 0],
            film,
            crop_rect,
            slide_min,
            is_bw or tint == "none",
            xyz_to_cam,
            settings,
        ),
        tint=tint,
        exposure=exposure,
        density_sample=sample_window(inner),
        base_measured=measured,
        base_blurred=base.blurred,
        look_sample=look_sample,
        picture=_small_picture(crop, d_min),
    )


def reduced(picture: FloatImage, factor: int) -> FloatImage:
    """Smaller by `factor`; smoothed, so that a shift by part of it is harmless."""
    picture = np.asarray(cv2.GaussianBlur(picture, (0, 0), factor), np.float32)
    size = (picture.shape[1] // factor, picture.shape[0] // factor)
    return np.asarray(
        cv2.resize(picture, size, interpolation=cv2.INTER_AREA), np.float32
    )


def _small_picture(crop: FloatImage, d_min: Triple) -> FloatImage:
    """The crop's mean density above the base, averaged over PICTURE_STEP blocks."""
    if min(crop.shape[:2]) < PICTURE_STEP:
        return EMPTY_PICTURE
    grey = crop.mean(axis=2) - np.float32(np.mean(d_min))
    return reduced(np.asarray(grey, np.float32), PICTURE_STEP)


def _clear_rim(
    lum: FloatImage, geometry: FrameGeometry, d_min: Triple, settings: AnalyzerSettings
) -> tuple[float, float, float, float]:
    """How far clear film reaches into the frame at its left, top, right, bottom.

    The frame is found to about a pixel of the preview, and a film edge or a
    bar that is not pixel-sharp leaves a few lines of clear film inside it:
    a dark rim in the picture. At each end the lines of the frame are looked
    at as far as `crop_inset` reaches. A line is clear film if more than
    EDGE_BAND_FRACTION of its pixels lie less than `loose_delta` above the
    film base; the rim ends behind the innermost such line, and RIM_LINES
    more lines are taken for the blur of its edge. The shares (of the
    frame's width or height) are then levelled so that the crop keeps the
    proportions of the frame (see same_proportions).

    Clear lines that go on beyond RIM_SHADOW x the reach of `crop_inset` are
    no rim but a deep shadow along the border of the picture; nothing is cut
    for them. A shadow that ends before looks like a rim and is cut, as far
    as `crop_inset` allows.
    """
    rect = geometry.crop_rect((lum.shape[0], lum.shape[1]), inset=0.0)
    clear = lum[rect.slices()] < float(np.mean(d_min)) + settings.loose_delta
    columns, rows = clear.mean(axis=0), clear.mean(axis=1)

    def rim(share: npt.NDArray[np.floating]) -> float:
        reach = min(len(share), max(1, round(settings.crop_inset * len(share))))
        beyond = RIM_SHADOW * reach
        lines = np.flatnonzero(share[: beyond + 1] > EDGE_BAND_FRACTION)
        depth = int(lines[-1]) + 1 if lines.size else 0
        if depth > beyond:  # clear that far inside: a shadow of the picture
            depth = 0
        return min(settings.crop_inset, (depth + RIM_LINES) / len(share))

    return same_proportions(
        (rim(columns), rim(rows), rim(columns[::-1]), rim(rows[::-1]))
    )


def _base_around(lum: FloatImage, crop: Rect, settings: AnalyzerSettings) -> BoolMask:
    """Clear film beside the picture of a given crop: its film base lies there.

    A crop set to the picture, or to a part of it, holds no unexposed film;
    the base would be the clearest part of the motif. So the exposed part
    around the crop is followed to its end, and the clear film next to it
    counts for the base as well:
    - A *clear patch* is even (largest minus smallest value within
      `loose_delta` over the window of _film_mask) and at most `loose_delta`
      denser than the clearest part of the picture (the 0.5 % quantile
      inside the crop): unexposed film, bare light, or a deep even shadow.
    - The *picture* is everything reached from the crop without crossing a
      clear patch or anything as dense as `holder_min` above the clearest
      part (a holder). It ends at the clear film around it.
    - Film base is what of a clear patch lies within one window of the
      picture and is no denser than its clearest part. Beside a picture
      lies film; bare light shows only beyond the film's edge or beyond a
      holder, further away than that.
    Without any such pixel the crop alone gives the base. A crop that ends
    on the very edge of a film with bare light next to it cannot be told
    from one that ends on the picture with clear film next to it.
    """
    own = crop.slices()
    clearest = float(np.percentile(lum[own], 0.5))
    size = max(3, max(lum.shape) // 100) | 1  # as in _film_mask
    kernel = np.ones((size, size), dtype=np.uint8)
    even = (cv2.dilate(lum, kernel) - cv2.erode(lum, kernel)) <= settings.loose_delta
    clear = even & (lum <= clearest + settings.loose_delta)
    passable = ~clear & (lum < clearest + settings.holder_min)
    passable[own] = True
    clear[own] = False  # a shadow within the crop is never an adjacent film edge
    _, labels = cv2.connectedComponents(passable.astype(np.uint8))
    picture = (labels == labels[own][0, 0]).astype(np.uint8)
    reach = np.ones((2 * size + 1, 2 * size + 1), dtype=np.uint8)
    near = cv2.dilate(picture, reach).astype(bool)
    return np.asarray(clear & near & (lum <= clearest), dtype=bool)


def _slide_check(
    red: FloatImage,
    film: BoolMask,
    crop: Rect,
    d_min: Triple,
    is_bw: bool,
    xyz_to_cam: npt.NDArray[np.floating] | None,
    settings: AnalyzerSettings,
) -> SlideCheck:
    """Negative, slide or in doubt: by the density range in red, then the mask.

    Nothing in a single picture proves which of the two it is, and the
    colour of the film base alone does not tell: the lamp of the scan
    shifts it by as much as the orange mask does. What the lamp cannot
    change is the range of densities:
    - A slide is made to be looked at: about three times the gradation of a
      negative, the same in all three layers, from clear highlights to a
      black of density 3 and more.
    - A colour negative is flat, and flattest in red as a camera sees it:
      in real scans the densest picture part lay in red 0.5 to 1.3 above
      the film base, well below `slide_range`.
    The red range is the `white_percentile` of the red density in the inner
    window of the crop minus the film base. Only pixels inside the outline
    of the film (its convex hull) count: the dark parts of a slide lie in
    it, the holder next to a film that the crop did not separate does not.

    From `slide_range` on the scan is a slide, whatever its colour. Within
    SLIDE_DOUBT below, where a very contrasty negative can lie as well, it
    is in doubt if the film base shows no orange mask (blue denser than red
    by less than `slide_mask`, against D65 through the camera matrix): a
    mask under a neutral lamp speaks for the negative, while its absence
    proves nothing (a cold lamp hides it), hence only a doubt.

    A black-and-white picture is never taken for a slide (the gradation of
    black-and-white negatives varies too much with development): neither a
    scan given as black-and-white film nor one that shows no colour anywhere
    (`is_bw` covers both). Nor is anything with `slide_range` 0. Without a
    usable camera matrix the mask is unknown and nothing is in doubt.
    """
    if settings.slide_range <= 0.0 or is_bw:
        return NO_SLIDE
    window = crop.inner(settings.measure_inset).slices()
    inside = _convex_hull(film)[window]
    if not inside.any():
        return NO_SLIDE
    densest = float(np.percentile(red[window][inside], settings.white_percentile))
    red_range = densest - d_min[0]
    mask = _orange_mask(d_min, xyz_to_cam)
    verdict: SlideVerdict = "negative"
    if red_range >= settings.slide_range:
        verdict = "slide"
    elif (
        red_range >= settings.slide_range - SLIDE_DOUBT
        and mask is not None
        and mask < settings.slide_mask
    ):
        verdict = "doubt"
    return SlideCheck(verdict=verdict, red_range=red_range, mask=mask)


def _orange_mask(
    d_min: Triple, xyz_to_cam: npt.NDArray[np.floating] | None
) -> float | None:
    """Blue minus red density of the film base, against a D65-neutral camera.

    None if the camera matrix does not tell what the camera sees as neutral.
    """
    matrix = np.eye(3) if xyz_to_cam is None else np.asarray(xyz_to_cam, np.float64)
    neutral = matrix @ D65_WHITE
    if not np.all(np.isfinite(neutral)) or np.any(neutral <= 0.0):
        return None
    return float(d_min[2] - d_min[0] + np.log10(neutral[2] / neutral[0]))


def _convex_hull(mask: BoolMask) -> BoolMask:
    """`mask` with everything between its outermost pixels filled in."""
    points = cv2.findNonZero(mask.astype(np.uint8))
    if points is None:
        return np.zeros(mask.shape, dtype=bool)
    hull = np.zeros(mask.shape, np.uint8)
    cv2.fillConvexPoly(hull, cv2.convexHull(points), 1)
    return hull.astype(bool)


def _edge_white(
    density: FloatImage,
    film: BoolMask,
    crop: Rect,
    inner_white: npt.NDArray[np.floating],
    settings: AnalyzerSettings,
    *,
    verified: bool,
) -> npt.NDArray[np.floating]:
    """White point that also sees bright picture parts near the border.

    Skies and bright foregrounds often lie in the outer ring of a picture;
    measured in the inner window only, they would lie above the white point
    and clip. The same percentile on nearly the whole crop (EDGE_INSET, film
    pixels only) may therefore raise the white point, per channel, by at
    most `edge_white`: more than that is more likely a holder fringe or a
    dense rim than picture, and such a rim then darkens the picture by no
    more than that bound. The white point is never lowered.
    """
    # A verified, already inset boundary allows the light meter to see
    # more of a continuous gradient near the edge. Keep extra distance
    # where a dark holder could still be mistaken for a bright patch.
    window = crop.inner(min(settings.measure_inset, 0.01 if verified else EDGE_INSET))
    on_film = film[window.slices()]
    if not on_film.any():
        return inner_white
    wide = np.percentile(
        density[window.slices()][on_film], settings.white_percentile, axis=0
    )
    return np.clip(wide, inner_white, inner_white + settings.edge_white)


def look_stats_for(
    analysis: FrameAnalysis,
    crossover: Triple,
    *,
    d_min: Triple | None = None,
    d_white: Triple | None = None,
) -> LookStats:
    """Look statistics of the frame's neutral preview with `crossover` applied.

    Recompute when a roll supplies a different film base, white point
    or crossover. An unchanged measurement can use the pass-one statistics.
    """
    lo = d_min or analysis.d_min
    hi = d_white or analysis.d_white
    if analysis.look_sample.density.size == 0 or (
        crossover == NO_CROSSOVER and lo == analysis.d_min and hi == analysis.d_white
    ):
        return analysis.look_stats
    return _look_stats(
        analysis.look_sample,
        lo,
        hi,
        analysis.is_bw,
        crossover,
    )


def _look_stats(
    sample: LookSample,
    d_min: Triple,
    d_white: Triple,
    is_bw: bool,
    crossover: Triple,
) -> LookStats:
    """Look statistics on a neutral sRGB preview of the crop.

    Same steps as render.develop, on the look grid of the preview density:
    the frame's own pass-1 d_min/d_white, gamma by its pass-1 colour/BW
    result, crossover, black point on the inner window, camera -> sRGB. Every
    step is per pixel or a statistic over the same grid, so with the same
    film base and colour/BW result this equals measuring on the developed
    preview crop.
    """
    params = ToneParams(d_min, d_white, sample.gamma, crossover=crossover)
    linear = density_to_linear(sample.density.copy(), params)
    window = Rect(0, 0, linear.shape[0], linear.shape[1])
    apply_black_point(linear, black_point(linear, window, step=1), clip=False)
    if is_bw:
        neutral = to_mono(linear, mono_weights(d_min))
        luminance = neutral
    else:
        neutral = apply_matrix(linear, camera_to_srgb_matrix(sample.xyz_to_cam))
        luminance = neutral @ LUMA
    mid, upper = np.percentile(luminance, [50, 95])
    lift = shadow_recovery(
        luminance,
        sample.density,
        d_min,
        sample.gamma,
        mid=float(mid),
        upper=float(upper),
    )
    srgb = srgb_encode(neutral, inplace=True)
    return replace(
        measure_sampled(srgb), mid=float(mid), upper=float(upper), shadow_lift=lift
    )


def detect_frame(
    lum: FloatImage, settings: AnalyzerSettings
) -> tuple[FrameGeometry, BoolMask]:
    """Find the image frame on the film strip and its skew angle.

    A first pass without rotation gives the rough frame; its outer edges give
    the skew angle (film outline as fallback); after rotating, the frame
    detection runs again on the deskewed preview. In either pass the
    translucent strips of a holder along the image borders are taken out of
    the film mask if need be (see _locate_past_strips): a holder that lies
    askew with the film shows them along the borders only after deskewing.
    If the rotated pass is not confident but the unrotated one was, the
    unrotated frame is kept (angle 0).
    """
    edge = max(lum.shape)
    bare = _bare_light(lum, settings.holder_delta)
    d_ref = _base_reference(lum, bare)
    threshold = d_ref + settings.holder_delta
    film = _film_mask(lum, threshold, edge, bare)
    notes: list[str] = [BARE_NOTE] if bare.any() else []
    if _bare_patches(lum):
        notes.append(PATCH_NOTE)
    rough, edges, film, strip_note = _locate_past_strips(
        lum, film, bare, d_ref, settings, 0.0
    )
    if strip_note:
        notes.append(strip_note)
    angle = _edge_angle(lum, film, edges, settings)
    skew: tuple[float | None, float | None] = (None, None)
    if angle is not None:
        skew = _edge_differences(lum, film, edges, settings)
    source = "frame edges"
    if angle is None:
        angle = _skew_angle(film)
        source = "film outline"
    if settings.min_skew_deg <= abs(angle) <= settings.max_skew_deg:
        rotated_note = f"rotated {angle:.2f}\N{DEGREE SIGN} ({source})"
    else:
        rotated_note = _not_rotated_note(settings, angle)
        angle = 0.0
    kept_note = rotated_note
    if not angle:
        return _noted(rough, kept_note, notes, skew), film
    rotated = deskew(
        film.astype(np.uint8),
        angle,
        interpolation=cv2.INTER_NEAREST,
        border=cv2.BORDER_CONSTANT,
    ).astype(bool)
    # the strips of a holder that is turned with the film run along the
    # borders only now
    turned_bare = deskew(
        bare.astype(np.uint8),
        angle,
        interpolation=cv2.INTER_NEAREST,
        border=cv2.BORDER_CONSTANT,
    ).astype(bool)
    final, _, rotated, strip_note = _locate_past_strips(
        deskew(lum, angle), rotated, turned_bare, d_ref, settings, angle
    )
    if strip_note and strip_note not in notes:
        notes = [*notes, strip_note]
    straight_only = _saw_bar(final) and not _saw_bar(rough)
    if rough.confident and not final.confident and not straight_only:
        # an uncertain film-box crop is worse than no rotation; but a bar
        # that shows only on the straightened film says the unrotated
        # frame reaches into the neighbouring picture
        return (
            _noted(rough, "rotated pass uncertain, kept unrotated", notes, skew),
            film,
        )
    return _noted(final, rotated_note, notes, skew), rotated


def _locate_past_strips(
    lum: FloatImage,
    film: BoolMask,
    bare: BoolMask,
    d_ref: float,
    settings: AnalyzerSettings,
    angle: float,
) -> tuple[FrameGeometry, Rect, BoolMask, str]:
    """_locate, once more without the translucent holder strips if need be.

    If the fixed holder threshold gives no confident frame, or one that
    reaches into a translucent holder strip, the strips along the image
    borders are taken out of the film mask and the frame is located again;
    that result is used only if it is confident. Returns the frame, its
    edges, the film mask used and the note about removed strips ("" if none
    were).
    """
    rough, edges = _locate(lum, film, d_ref, settings, angle)
    strips = _holder_strips(lum, d_ref, settings, bare=bare)
    # a confident frame is detected again only if it reaches into a strip
    share = _strip_share(strips, rough) if rough.confident else 0.0
    revisit = share > STRIP_FRAME_SHARE if rough.confident else strips.any()
    if not revisit:
        return rough, edges, film, ""
    threshold = d_ref + settings.holder_delta
    narrowed = _film_mask(lum, threshold, max(lum.shape), strips | bare)
    candidate, candidate_edges = _locate(lum, narrowed, d_ref, settings, angle)
    # a frame that was confident may lose what the strips took from it
    # (in both directions, the format is kept), not more: a wide "strip"
    # that cuts deep into it is picture, not holder
    smallest = (1.0 - share) ** 2 * (1.0 - STRIP_AREA_SLACK)
    keeps_enough = not rough.confident or (
        candidate.size[0] * candidate.size[1]
        >= smallest * rough.size[0] * rough.size[1]
    )
    if candidate.confident and keeps_enough:
        return candidate, candidate_edges, narrowed, _holder_note(strips)
    return rough, edges, film, ""


def _not_rotated_note(settings: AnalyzerSettings, angle: float) -> str:
    """Why no rotation was applied; `angle` is the measured (rejected) one."""
    degree = "\N{DEGREE SIGN}"
    measured = f"abs angle {abs(angle):.2f}{degree}"
    if abs(angle) > settings.max_skew_deg:
        return f"not rotated ({measured} > {settings.max_skew_deg:g}{degree})"
    return f"not rotated ({measured} < {settings.min_skew_deg:g}{degree})"


def _noted(
    geometry: FrameGeometry,
    rotation: str,
    notes: list[str],
    skew: tuple[float | None, float | None] = (None, None),
) -> FrameGeometry:
    """`geometry` with its reason (rotation, then `notes`, then the crop part)
    and the angles between its opposite edges."""
    reason = "; ".join([rotation, *notes, geometry.reason])
    return replace(geometry, reason=reason, edge_skew=skew)


def _percent(part: float, whole: float) -> str:
    return f"{100.0 * part / max(1.0, whole):.1f} %"


def _strip_widths(strips: BoolMask) -> dict[str, int]:
    """Width in lines of the holder strip at each image side (0 = none)."""
    height, width = strips.shape
    return {
        "left": int(np.argmin(strips[height // 2])) if strips[height // 2, 0] else 0,
        "right": (
            int(np.argmin(strips[height // 2, ::-1])) if strips[height // 2, -1] else 0
        ),
        "top": int(np.argmin(strips[:, width // 2])) if strips[0, width // 2] else 0,
        "bottom": (
            int(np.argmin(strips[::-1, width // 2])) if strips[-1, width // 2] else 0
        ),
    }


def _strip_share(strips: BoolMask, frame: FrameGeometry) -> float:
    """Share of the detected frame's area that lies in holder strips.

    A dense holder lies outside the film mask and so outside any frame; a
    translucent one is film to the fixed threshold and can end up inside a
    frame that snapped to a format all the same.
    """
    rect = frame.crop_rect(strips.shape, inset=0.0)
    return float(strips[rect.slices()].mean())


def _holder_note(strips: BoolMask) -> str:
    """Widths of the removed holder strips, in percent of the image side."""
    height, width = strips.shape
    parts = [
        f"{name} {_percent(size, width if name in ('left', 'right') else height)}"
        for name, size in _strip_widths(strips).items()
        if size
    ]
    return f"translucent holder strips removed ({', '.join(parts)} of the image side)"


def _locate(
    lum: FloatImage,
    film: BoolMask,
    d_ref: float,
    settings: AnalyzerSettings,
    angle: float,
) -> tuple[FrameGeometry, Rect]:
    """Frame rectangle on a preview already rotated by `angle`.

    Also returns the frame edges for the deskew bands: the segment found
    between gaps/rebate before aspect snapping and end-shortening
    moved any side, or the film bounding box when the frame is not confident.
    """
    edge = max(lum.shape)
    x, y, box_w, box_h = cv2.boundingRect(film.astype(np.uint8))
    window = max(3, edge // 100) | 1
    std = _local_std(lum, window, film)
    strict = (lum < d_ref + settings.gap_delta) & (std < settings.gap_std)
    loose = ((lum < d_ref + settings.loose_delta) & (std < settings.loose_std)) | ~film
    strict = strict[y : y + box_h, x : x + box_w]
    loose = loose[y : y + box_h, x : x + box_w]
    min_run = max(2, max(box_w, box_h) // 100)
    spans = _frame_spans(strict, loose, min_run, 0)
    aspect, (width, height) = _snap_aspect(*_span_size(spans), settings.aspect_tol)
    # Where the film edge is not pixel-sharp (lens blur, a turned or deskewed
    # film) its outermost lines are a mix of film and holder: neither
    # base-like nor quiet, as far as the window of the local std reaches,
    # and the rebate behind them is not cut. The frame then keeps the rebate
    # and may fit another, wider format. Cutting through such an edge
    # decides only if it leads to another format: with the same
    # format the frame edges place the crop as before.
    outside = ~film[y : y + box_h, x : x + box_w]
    through = _frame_spans(strict, loose, min_run, window, outside)
    if through != spans:
        other, size = _snap_aspect(*_span_size(through), settings.aspect_tol)
        if other not in (aspect, "free"):
            spans, aspect, (width, height) = through, other, size
    dens = lum[y : y + box_h, x : x + box_w] - d_ref
    clear = loose & film[y : y + box_h, x : x + box_w]
    found = spans
    spans, bar_note = _past_bars(spans, dens, strict, clear, min_run, settings)
    if spans != found:
        aspect, (width, height) = _snap_aspect(*_span_size(spans), settings.aspect_tol)
    # the deskew bands keep the edges found without the bars, unless a bar
    # cut a neighbouring picture off: the angle is as steady as before
    (c0, c1), (r0, r1), _, _ = spans if bar_note == BAR_NOTE else found
    segment = (y + r0, x + c0, y + r1, x + c1)
    (c0, c1), (r0, r1), found_c, found_r = spans
    axes: list[str] = []
    if aspect != "free":
        band = dens[r0:r1, :]
        shrunk, anchors = _shrink_span(band, (c0, c1), width)
        axes.append(
            _explain_shrink(
                (c0, c1), shrunk, anchors, "width", ("left", "right"), lum.shape[1]
            )
        )
        c0, c1 = shrunk
        band = dens[:, c0:c1].T
        shrunk, anchors = _shrink_span(band, (r0, r1), height)
        axes.append(
            _explain_shrink(
                (r0, r1), shrunk, anchors, "height", ("top", "bottom"), lum.shape[0]
            )
        )
        r0, r1 = shrunk
    # the film's outline: a sky as dense as the holder leaves holes in the mask
    fraction = width * height / max(1, int(_convex_hull(film).sum()))
    confident = aspect != "free" and (found_c or found_r) and 0.25 <= fraction <= 0.98
    if bar_note in (BAR_OPEN_NOTE, BAR_FAINT_NOTE):
        confident = False
    if confident:
        center = (x + (c0 + c1) / 2.0, y + (r0 + r1) / 2.0)
        edges = Rect(*segment)
        reason = "; ".join([f"snapped to {aspect}", *filter(None, axes)])
    else:
        aspect = "free"
        center = (x + box_w / 2.0, y + box_h / 2.0)
        width, height = float(box_w), float(box_h)
        edges = Rect(y, x, y + box_h, x + box_w)
        reason = "no format (crop uncertain, full film area kept)"
    if bar_note:
        reason = f"{reason}; {bar_note}"
    geometry = FrameGeometry(
        source_shape=(lum.shape[0], lum.shape[1]),
        angle_deg=angle,
        center=center,
        size=(width, height),
        confident=confident,
        aspect=aspect,
        reason=reason,
        edges=_edge_profiles(
            lum - d_ref, Rect(y, x, y + box_h, x + box_w), strict, loose, min_run
        ),
    )
    return geometry, edges


type _Spans = tuple[Span, Span, bool, bool]  # columns, rows, found per axis


def _frame_spans(
    strict: BoolMask,
    loose: BoolMask,
    min_run: int,
    rim: int,
    outside: BoolMask | None = None,
) -> _Spans:
    """Column and row span of the frame in the film box, and what was found.

    Along the film (its longer side) the ends are trimmed and the widest
    segment between gaps is kept; across it the rebate is trimmed. `rim` and
    `outside` (the pixels of the box that are not film): see _trim_edges.
    """
    box_h, box_w = loose.shape
    off_columns = None if outside is None else outside.mean(axis=0)
    off_rows = None if outside is None else outside.mean(axis=1)
    if box_w >= box_h:
        columns, found_c = _long_axis(
            strict.mean(axis=0), loose.mean(axis=0), min_run, rim, off_columns
        )
        rows, found_r = _trim_edges(loose.mean(axis=1), rim, off_rows)
    else:
        rows, found_r = _long_axis(
            strict.mean(axis=1), loose.mean(axis=1), min_run, rim, off_rows
        )
        columns, found_c = _trim_edges(loose.mean(axis=0), rim, off_columns)
    return columns, rows, found_c, found_r


class _Split(NamedTuple):
    """A span along one axis and the bars found in it (see _split_at_bars)."""

    sure: Span  # without the bars that lie at its very ends
    cut: Span  # ... and cut at the bars near its ends as well
    inner: list[Span]  # the bars further inside


def _saw_bar(geometry: FrameGeometry) -> bool:
    """True if a narrow bar decided or doubted the frame (see _past_bars)."""
    notes = (BAR_NOTE, BAR_OPEN_NOTE, BAR_FAINT_NOTE)
    return any(note in geometry.reason for note in notes)


def _past_bars(
    spans: _Spans,
    dens: FloatImage,
    strict: BoolMask,
    clear: BoolMask,
    min_run: int,
    settings: AnalyzerSettings,
) -> tuple[_Spans, str]:
    """The frame's spans, cut at the narrow bars that cross it, and a note.

    `spans` is the frame between the gaps and film edges found by their
    quiet base pixels; `dens` is the density above the base and `clear` the
    base-like film pixels of the film box. Narrow bars (see _bar_lines) are
    looked for along both axes, and so are the gaps of quiet base (`strict`,
    see _long_axis), which were searched along the longer side of the film
    box only: a frame that is longer across the film than the piece of
    film in the scan (6x4.5 with a sliver of its neighbour) has them along
    the shorter one.

    A bar at the very end of the frame is the clear film that ends it: the
    rim of a gap, the rebate beside a holder's edge. The frame ends before
    it. A bar near an end (within BAR_SPAN x the longer side of the film
    box) with picture between the two is the bar before a sliver of the
    next picture, or a line in this one (a horizon, the edge of a house):
    cutting there is the first reading. If the frame that comes of it
    (after the bars further inside are judged, see below) fits a format,
    but not to BAR_EXACT, keeping the end is tried: it is taken instead if
    it gives a frame as well that deviates from its format by at most
    BAR_FIT x the deviation of the cut one. A bar between two frames lies
    where the format ends, a line in the picture hardly ever does; the
    line is picture then (BAR_LINE_NOTE). A cut frame that fits no format
    stays as it is: it is uncertain, and no line makes it confident.

    A bar further inside is the bar between two frames, or a thin clear
    line in one picture: locally both look alike, so the two readings are
    judged against each other by how well they fit a format.
    - The whole span can only be a frame if clear film lies beyond both of
      its ends (see _clear_beyond); an end at the holder's window or at the
      image border may cut the frame anywhere.
    - The widest part between the bars is a frame with the film running
      across the bar (FILM_ASPECTS).
    The reading wins that deviates from its format by less than
    `aspect_tol` and by at most BAR_FIT x the deviation of the other: the
    part (BAR_NOTE) or the whole (BAR_LINE_NOTE). If neither is that much
    better, the picture alone does not tell one frame with a line from two
    frames, or a frame from a cut one (BAR_OPEN_NOTE, not confident).
    A film runs in one direction only. A gap with a picture on either side
    (see _parts_pictures) speaks for it: the whole span across the film may
    then be a frame even where the holder hides clear film at its ends. The
    parts are judged all the same, since a dark band in the picture can
    look like a gap.
    The note is empty if no bar lies inside the frame.
    """
    columns, rows, _, _ = spans
    reach = max(min_run, round(BAR_SPAN * max(dens.shape)))
    width = max(3, reach) | 1
    splits: list[_Split] = []
    faints: list[BoolMask] = []
    parted: list[bool] = []
    for lines, quiet, span, across in (
        (dens, strict, columns, rows),
        (dens.T, strict.T, rows, columns),
    ):
        bars, faint = _bar_lines(lines[across[0] : across[1]], width, settings)
        between = False
        if across[1] > across[0]:
            gaps = quiet[across[0] : across[1]].mean(axis=0) > GAP_FRACTION
            for start, end in _runs(gaps):
                if end - start >= min_run:
                    bars[start:end] = True
            # Lines that are film from end to end: picture, a bar, the rebate.
            solid = (lines[across[0] : across[1]] < settings.holder_delta).mean(
                axis=0
            ) > BAR_SOLID
            between = _parts_pictures(
                gaps, solid, clear if lines is dens else clear.T, across, min_run
            )
        else:
            solid = np.zeros(lines.shape[1], dtype=bool)
        parted.append(between)
        splits.append(_split_at_bars(bars, span, reach, min_run, solid))
        faints.append(faint)
    choices = _end_choices(splits[0], splits[1])
    judge = partial(
        _between_bars,
        spans,
        splits=splits,
        faints=faints,
        along=(parted[1] and not parted[0], parted[0] and not parted[1]),
        clear=clear,
        min_run=min_run,
        settings=settings,
    )
    frame, note = judge(next(choices))
    if note in (BAR_OPEN_NOTE, BAR_FAINT_NOTE):
        return frame, note
    fit = _deviation(_ratio(frame[0], frame[1]), ASPECTS, both_ways=True)
    if not BAR_EXACT <= fit < settings.aspect_tol:
        # a frame that fits its format is one; one that fits none stays
        # uncertain, and no line would make it confident
        return frame, note
    best = (BAR_FIT * fit, frame, note)
    for ends in choices:  # an end kept where a bar would have cut it
        frame, note = judge(ends)
        if note in (BAR_OPEN_NOTE, BAR_FAINT_NOTE):
            continue
        fit = _deviation(_ratio(frame[0], frame[1]), ASPECTS, both_ways=True)
        if fit <= best[0]:
            best = (fit, frame, note or BAR_LINE_NOTE)
    return best[1], best[2]


def _end_choices(columns: _Split, rows: _Split) -> Iterator[tuple[Span, Span]]:
    """The ways to end both spans: all cut at the bars near the ends first.

    Then every other way to cut or keep the four ends (see _split_at_bars).
    """
    ends = [
        tuple(dict.fromkeys(pair))
        for split in (columns, rows)
        for pair in zip(split.cut, split.sure, strict=True)
    ]
    for c0, c1, r0, r1 in itertools.product(*ends):
        yield (c0, c1), (r0, r1)


def _between_bars(
    spans: _Spans,
    ends: tuple[Span, Span],
    *,
    splits: list[_Split],
    faints: list[BoolMask],
    along: tuple[bool, bool],
    clear: BoolMask,
    min_run: int,
    settings: AnalyzerSettings,
) -> tuple[_Spans, str]:
    """The frame with the given `ends`, judged at the bars inside (see _past_bars).

    `along`: per axis whether a bar across it would run along the film.
    """
    was_columns, was_rows, found_c, found_r = spans
    columns, rows = ends
    reach = max(min_run, round(BAR_SPAN * max(clear.shape)))
    column_cut, row_cut = (
        (span[0] != was[0], span[1] != was[1])
        for span, was in zip(ends, (was_columns, was_rows), strict=True)
    )
    column_parts, row_parts = (
        _parts_between(span, split.inner)
        for span, split in zip(ends, splits, strict=True)
    )
    found_c, found_r = found_c or any(column_cut), found_r or any(row_cut)
    note = ""
    for axis, parts in enumerate((column_parts, row_parts)):
        if len(parts) < 2:
            continue
        span, across = (columns, rows) if axis == 0 else (rows, columns)
        base = (
            clear[across[0] : across[1]].mean(axis=0)
            if axis == 0
            else clear[:, across[0] : across[1]].mean(axis=1)
        )
        cut = column_cut if axis == 0 else row_cut
        beyond = _clear_beyond(base, span, min_run)
        height = float(across[1] - across[0])
        whole = math.inf
        if along[axis] or ((cut[0] or beyond[0]) and (cut[1] or beyond[1])):
            whole = _deviation((span[1] - span[0]) / height, ASPECTS, both_ways=True)
        part = max(parts, key=lambda s: s[1] - s[0])
        inner = _deviation((part[1] - part[0]) / height, FILM_ASPECTS)
        tolerance = settings.aspect_tol
        if along[axis] and inner < tolerance:
            # the direction speaks against a bar here, the format for one
            return (columns, rows, found_c, found_r), BAR_OPEN_NOTE
        if inner < tolerance and inner <= BAR_FIT * whole:
            note = BAR_NOTE
            if axis == 0:
                columns, found_c = part, True
            else:
                rows, found_r = part, True
        elif whole < tolerance and whole <= BAR_FIT * inner:
            note = note or BAR_LINE_NOTE
        else:
            return (columns, rows, found_c, found_r), BAR_OPEN_NOTE
    for faint, span, split, line in zip(
        faints, (columns, rows), splits, along, strict=True
    ):
        if line:
            continue
        # a bar near an end has a faint rim, whether the end was cut there
        # or the bar is a line in the picture
        low, high = max(span[0], split.cut[0]), min(span[1], split.cut[1])
        if faint[low + reach : max(low + reach, high - reach)].any():
            return (columns, rows, found_c, found_r), BAR_FAINT_NOTE
    return (columns, rows, found_c, found_r), note


def _parts_pictures(
    gaps: BoolMask, solid: BoolMask, clear: BoolMask, across: Span, min_run: int
) -> bool:
    """True if a gap of quiet base lies between two pictures.

    Either side of the gap must show at least 2 x `min_run` lines that are
    film from end to end and mostly not clear. The rebate has the holder,
    the perforation or bare light beyond it.
    """
    picture = solid & (clear[across[0] : across[1]].mean(axis=0) < 0.5)
    return any(
        end - start >= min_run
        and min(picture[:start].sum(), picture[end:].sum()) >= 2 * min_run
        for start, end in _runs(gaps)
    )


def _bar_lines(
    dens: FloatImage, width: int, settings: AnalyzerSettings
) -> tuple[BoolMask, BoolMask]:
    """Columns of `dens` that are a narrow bar between two frames, and faint ones.

    `dens` is the density above the base between the frame's edges across
    the film, the film running along its columns. The gap between two
    frames is found by its quiet base pixels, and "quiet" is judged in a
    square window (see _locate): of a bar only the lines survive that lie
    half a window from either picture, and at least `min_run` of them are
    asked for. A bar thinner than about 2 % of the long edge is therefore
    no gap; the frame reaches over it into the neighbouring picture and
    snaps to the next wider format. The rebate behind a soft film edge is
    lost the same way.

    Such a bar is a feature of its own: a valley in the density across it,
    with a picture (or the holder) on either side and the film base at its
    bottom. A pixel belongs to a bar if it lies
    - in a valley at most `width` pixels wide (BAR_SPAN) and deeper than
      `gap_delta` (black top-hat along the film) whose bottom lies within
      BAR_FLOOR of the base (a lens that is not focused to the pixel fills
      a thin bar that far), or
    - on base-like film (density below `loose_delta`): where the pictures
      beside the bar are as clear as the bar itself.
    A column is a bar if more than GAP_FRACTION of its pixels belong to one
    and more than BAR_SHARE of them show the valley: without that share it
    is a dark part of a picture.

    A column is a faint bar if more than GAP_FRACTION of its pixels lie in
    a valley BAR_FAINT_DEPTH x as deep, whatever its bottom: a bar that
    blur has filled, or a straight dark line in the picture.
    """
    if dens.size == 0:
        none = np.zeros(dens.shape[1], bool)
        return none, none
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (width, 1))
    depth = cv2.morphologyEx(
        np.ascontiguousarray(dens, np.float32), cv2.MORPH_BLACKHAT, kernel
    )
    deep = (depth > settings.gap_delta) & (dens < BAR_FLOOR)
    fits = deep | (dens < settings.loose_delta)
    bars = (fits.mean(axis=0) > GAP_FRACTION) & (deep.mean(axis=0) > BAR_SHARE)
    marked = depth > BAR_FAINT_DEPTH * settings.gap_delta
    faint = (marked.mean(axis=0) > GAP_FRACTION) & ~bars
    return np.asarray(bars), np.asarray(faint)


def _split_at_bars(
    bars: BoolMask,
    span: Span,
    reach: int,
    rim: int = 0,
    solid: BoolMask | None = None,
) -> _Split:
    """`span` without the bars at and near its ends, and the bars inside.

    A bar at the very end of the span is clear film and no picture: the
    span ends before it (`sure`). So is one with no picture before it:
    - one that begins within `rim` lines of the end (where the film edge is
      not pixel-sharp, a few lines of film and holder mixed lie before the
      rebate), or
    - one with the holder before it: fewer than GAP_FRACTION of the lines
      between the end and the bar are film from end to end (`solid`, all
      of them if omitted). The edge of a film, a holder's clip or the rim
      of its window lie there, not a picture.
    A bar that begins within `reach` lines of an end, with picture between
    the two, may be the bar before a sliver of the next picture, or a line
    in this one: `cut` ends there, and the format decides (see _past_bars).
    A bar of fewer than BAR_MIN lines ends nothing: a single line at the
    image border may be the last of a picture that fills the scan.
    """

    def picture(start: int, stop: int) -> bool:
        """True if the lines from `start` to `stop` are long and solid enough."""
        if stop - start <= rim:
            return False
        return solid is None or bool(solid[start:stop].mean() >= GAP_FRACTION)

    lo, hi = span
    runs = [(max(a, lo), min(b, hi)) for a, b in _runs(bars) if b > lo and a < hi]
    sure_lo, sure_hi = lo, hi
    at_end = True
    while runs and runs[0][0] - span[0] <= reach:
        first = runs.pop(0)
        at_end = at_end and not picture(sure_lo, first[0])
        if first[1] - first[0] >= BAR_MIN:
            lo = first[1]
            sure_lo = lo if at_end else sure_lo
    at_end = True
    while runs and span[1] - runs[-1][1] <= reach:
        last = runs.pop()
        at_end = at_end and not picture(last[1], sure_hi)
        if last[1] - last[0] >= BAR_MIN:
            hi = last[0]
            sure_hi = hi if at_end else sure_hi
    least = 0.1 * (span[1] - span[0])  # as _trim_edges: nothing left
    if sure_hi - sure_lo < least:
        return _Split(span, span, [])
    if hi - lo < least:
        lo, hi = sure_lo, sure_hi
    return _Split((sure_lo, sure_hi), (lo, hi), runs)


def _ratio(columns: Span, rows: Span) -> float:
    return (columns[1] - columns[0]) / max(1, rows[1] - rows[0])


def _parts_between(span: Span, bars: list[Span]) -> list[Span]:
    """The parts of `span` between the bars inside it."""
    cuts = [span[0], *(v for bar in bars for v in bar), span[1]]
    return [(cuts[i], cuts[i + 1]) for i in range(0, len(cuts), 2)]


def _clear_beyond(
    base: npt.NDArray[np.floating], span: Span, min_run: int
) -> tuple[bool, bool]:
    """Whether clear film lies beyond the low and the high end of `span`.

    `base` is the share of base-like film pixels per line of the axis. A
    frame ends at clear film: a gap, the rebate, the film's end. At least
    `min_run` of the 3 x `min_run` lines beyond an end must be base-like
    (more than EDGE_BAND_FRACTION). An end at the holder's window or at
    the image border has none: the frame may be cut there.
    """
    lo, hi = span
    low = base[max(0, lo - 3 * min_run) : lo] > EDGE_BAND_FRACTION
    high = base[hi : hi + 3 * min_run] > EDGE_BAND_FRACTION
    return int(low.sum()) >= min_run, int(high.sum()) >= min_run


def _deviation(
    ratio: float, targets: dict[str, float], *, both_ways: bool = False
) -> float:
    """Relative deviation of a side ratio from the nearest of `targets`.

    `both_ways`: the ratio may be that of either side to the other (as in
    _snap_aspect, which does not know which way the film runs).
    """
    if not math.isfinite(ratio) or ratio <= 0.0:
        return math.inf
    if both_ways:
        ratio = max(ratio, 1.0 / ratio)
    return min(abs(ratio - target) / target for target in targets.values())


def _span_size(spans: _Spans) -> tuple[float, float]:
    (c0, c1), (r0, r1), _, _ = spans
    return float(c1 - c0), float(r1 - r0)


def _edge_profiles(
    dens: FloatImage, box: Rect, strict: BoolMask, loose: BoolMask, min_run: int
) -> EdgeProfiles:
    """Edges and unexposed lines across the film, per column and per row.

    Edges: median over the film box of the density step to the next column
    (row), far from zero only where an edge runs straight across most of the
    film, as the borders of the frames do; its sign tells a frame's
    beginning (rising) from its end (falling). Unexposed lines: along the
    film (its longer side) the columns that are a gap between frames (more
    than GAP_FRACTION strict base, in runs of at least `min_run`), across it
    the rows that are rebate (more than EDGE_BAND_FRACTION loose base).
    `strict` and `loose` are the base masks of the film box. Everything is
    indexed like the preview; outside the film box there is nothing.
    """
    region = dens[box.slices()]
    columns = np.zeros(dens.shape[1] - 1, np.float32)
    rows = np.zeros(dens.shape[0] - 1, np.float32)
    if region.shape[1] > 1:
        columns[box.left : box.right - 1] = np.median(np.diff(region, axis=1), axis=0)
    if region.shape[0] > 1:
        rows[box.top : box.bottom - 1] = np.median(np.diff(region, axis=0), axis=1)
    base_columns = np.zeros(dens.shape[1], bool)
    base_rows = np.zeros(dens.shape[0], bool)
    along_columns = box.width >= box.height
    gap_fraction = strict.mean(axis=0 if along_columns else 1)
    rebate_fraction = loose.mean(axis=1 if along_columns else 0)
    gaps = np.zeros(gap_fraction.shape, bool)
    for start, end in _runs(gap_fraction > GAP_FRACTION):
        if end - start >= min_run:
            gaps[start:end] = True
    rebate = rebate_fraction > EDGE_BAND_FRACTION
    if along_columns:
        base_columns[box.left : box.right] = gaps
        base_rows[box.top : box.bottom] = rebate
    else:
        base_rows[box.top : box.bottom] = gaps
        base_columns[box.left : box.right] = rebate
    return EdgeProfiles(
        columns=columns,
        rows=rows,
        box=box,
        base_columns=base_columns,
        base_rows=base_rows,
    )


def _triple(values: npt.NDArray[np.floating]) -> Triple:
    return (float(values[0]), float(values[1]), float(values[2]))


def _film_mask(
    lum: FloatImage, threshold: float, edge: int, holder: BoolMask | None = None
) -> BoolMask:
    """Largest film region: lum below threshold and outside `holder` strips."""
    film = lum < threshold
    if holder is not None:
        film &= ~holder
    mask = film.astype(np.uint8)
    size = max(3, edge // 100) | 1  # odd: even kernels shift the mask by one pixel
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (size, size))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    if count <= 1:
        return np.ones(lum.shape, dtype=bool)
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    result = np.asarray(labels == largest)
    if holder is not None:
        result &= ~holder  # closing refills strips thinner than the kernel
    return result


def _bare_light(lum: FloatImage, holder_delta: float | None = None) -> BoolMask:
    """Pixels clearly clearer than any film base: bare light.

    Two cases are found.

    A thin strip along the image border. The first base estimate ignores a
    border margin, where a thin strip of bare light (film edge, holder gap)
    would be the lowest density of the image. Bare light is whatever lies
    BARE_GAP below that estimate; film, including its clear base, never does.
    One case looks the same and is film: a frame that fills the scan, with
    its clear film edge all around inside the margin and no shadow in the
    picture as clear as the base. Light beside a film or through a holder
    gap lies along one side or two opposite ones, perforation shows in
    patches; only the edge of a frame runs along all four sides. If the
    clear pixels of the margin cover at least RIM_COVERAGE of each side,
    nothing is bare light by this rule.

    Light beside a film that does not fill the holder's window, anywhere in
    the image and of any width: see _lit_beside_film. `holder_delta` is the
    setting of that name (its default if omitted).
    """
    margin = max(1, round(BORDER_MARGIN * max(lum.shape)))
    inner = lum[margin:-margin, margin:-margin]
    if inner.size == 0:
        return np.zeros(lum.shape, dtype=bool)
    clear = np.asarray(lum < float(np.percentile(inner, 0.5)) - BARE_GAP)
    if clear.any() and _runs_all_around(clear, margin):
        clear = np.zeros(lum.shape, dtype=bool)
    if holder_delta is None:
        holder_delta = AnalyzerSettings().holder_delta
    return clear | _lit_beside_film(lum, holder_delta)


def _lit_beside_film(lum: FloatImage, holder_delta: float) -> BoolMask:
    """Bare light beside the film, told by the clear straight lines of the film.

    A strip of film shorter than the holder's window, or narrower, leaves
    light beside it. That light is the clearest part of the scan, as the
    film base is in a scan without it; the level alone does not tell the
    two apart. The film does: its unexposed parts are straight lines that
    cross it from edge to edge (the bars between the pictures, the rebate),
    all of one density, the film base.

    A line is a run of at least BAR_MIN columns (or rows) of the film box,
    each with more than GAP_FRACTION of its pixels within LINE_FLAT of its
    median, no denser than LINE_RANGE above the clearest pixels of the
    image. The film box is the bounding box of what lies within
    `holder_delta` of those pixels. Lines whose levels differ by less than
    BARE_GAP share a level. Every line votes for its level, a line with
    picture on both sides (see _line_votes) LINE_SURE times: that one is a
    bar between two pictures, and film for certain. The level with the most
    votes is the film base, the clearer one if two are level. Bare light is
    every patch BARE_GAP clearer than that which reaches an edge of the film
    box (within max(3, long edge / 100) pixels): the light lies between the
    film and the window's edge, a clear patch inside the film does not.

    The rule needs the holder: if the film box is the whole image (a scan
    cut to the picture, without holder and rebate), nothing is found. The
    straight lines of such a scan are bands of its picture, a flat sky or a
    wall, and what is clearer than them is its shadows.

    A strip of light behind the film end is a line as well, but one against
    the several of the film; a wedge of light, or a slit, is no line at all.
    Without any line nothing is found. What cannot be told: a scan whose
    lines of bare light outnumber those of its film (the light then stays
    the film base), and a picture with more clear straight lines across it,
    at one level, than the film shows of its base.
    """
    clearest = float(np.percentile(lum, BOX_PERCENTILE))
    film = _film_mask(lum, clearest + holder_delta, max(lum.shape))
    x, y, box_w, box_h = cv2.boundingRect(film.astype(np.uint8))
    if (box_h, box_w) == lum.shape:
        return np.zeros(lum.shape, dtype=bool)
    box = lum[y : y + box_h, x : x + box_w]
    top = clearest + LINE_RANGE
    lines = sorted(_line_votes(box, top) + _line_votes(box.T, top))
    levels: list[list[float]] = []  # level and votes, clearest first
    for level, votes in lines:
        if levels and level - levels[-1][0] < BARE_GAP:
            levels[-1][1] += votes
        else:
            levels.append([level, float(votes)])
    if not levels:
        return np.zeros(lum.shape, dtype=bool)
    most = max(votes for _, votes in levels)
    base = next(level for level, votes in levels if votes == most)
    clear = (lum < base - BARE_GAP).astype(np.uint8)
    # Two independent film bars agree on a level. Brighter holes inside
    # the holder cannot be film, even if they do not touch the window.
    bars = sum(
        votes == LINE_SURE and abs(value - base) < BARE_GAP for value, votes in lines
    )
    if bars >= 2:
        return clear.astype(bool)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(clear)
    reach = max(3, max(lum.shape) // 100)
    beside = [
        label
        for label in range(1, count)
        if _at_window_edge(stats[label], (x, y, box_w, box_h), reach)
    ]
    return np.asarray(np.isin(labels, beside))


def _at_window_edge(
    stats: npt.NDArray[np.int32], box: tuple[int, int, int, int], reach: int
) -> bool:
    """True if a patch (its component statistics) reaches an edge of `box`."""
    x, y, box_w, box_h = box
    left, top = int(stats[cv2.CC_STAT_LEFT]), int(stats[cv2.CC_STAT_TOP])
    right = left + int(stats[cv2.CC_STAT_WIDTH])
    bottom = top + int(stats[cv2.CC_STAT_HEIGHT])
    return (
        left - x <= reach
        or top - y <= reach
        or x + box_w - right <= reach
        or y + box_h - bottom <= reach
    )


def _line_votes(box: FloatImage, top: float) -> list[tuple[float, int]]:
    """Level and votes of the clear straight lines along the columns of `box`.

    See _lit_beside_film. A line has picture on a side if, within BAR_SPAN x
    the longer side of the box, at least max(3, longer side / 100) columns
    are denser than the line by more than the default `gap_delta` and are no
    holder: their 10th percentile lies less than the default `holder_min`
    above the line (a holder is dense from end to end, a picture is not).
    """
    if box.size == 0:
        return []
    median = np.median(box, axis=0)
    p10 = np.percentile(box, 10, axis=0)
    flat = (np.abs(box - median) < LINE_FLAT).mean(axis=0) > GAP_FRACTION
    flat &= median <= top
    defaults = AnalyzerSettings()
    reach = max(BAR_MIN, round(BAR_SPAN * max(box.shape)))
    need = max(3, max(box.shape) // 100)
    found: list[tuple[float, int]] = []
    for start, end in _runs(np.asarray(flat)):
        if end - start < BAR_MIN:
            continue
        level = float(np.median(median[start:end]))
        beside = (median > level + defaults.gap_delta) & (
            p10 < level + defaults.holder_min
        )
        sure = (
            int(beside[max(0, start - reach) : start].sum()) >= need
            and int(beside[end : end + reach].sum()) >= need
        )
        found.append((level, LINE_SURE if sure else 1))
    return found


def _runs_all_around(clear: BoolMask, margin: int) -> bool:
    """True if `clear` covers RIM_COVERAGE of each image side within `margin`."""
    sides = (
        clear[:margin].any(axis=0),
        clear[-margin:].any(axis=0),
        clear[:, :margin].any(axis=1),
        clear[:, -margin:].any(axis=1),
    )
    return all(float(side.mean()) >= RIM_COVERAGE for side in sides)


def _bare_patches(lum: FloatImage) -> bool:
    """True if bare light shows in patches inside the film (e.g. perforation).

    `_bare_light` only finds bare light that is rarer than its percentile.
    Larger patches become the "film base" themselves: the picture then keeps
    the colour of the film mask. They show as a second cluster among the
    clearest PATCH_DECILE of the pixels, at least BARE_GAP clearer than the
    rest (a valley of bins holding at most PATCH_VALLEY x the highest bin
    below), in at least PATCH_MIN_COUNT patches of similar size (largest
    to smallest area at most PATCH_AREA_RATIO), none of which spans more
    than PATCH_SPAN of the long edge: perforation repeats, rebate and gaps
    are long strips, and a deep shadow is one spot of its own shape. The
    case is only reported: several alike deep shadows in a frame without
    visible rebate would look the same.
    """
    margin = max(1, round(BORDER_MARGIN * max(lum.shape)))
    inner = lum[margin:-margin, margin:-margin]
    if inner.size == 0:
        return False
    top = float(np.percentile(inner, PATCH_DECILE))
    low = inner[inner <= top]
    run = math.ceil(BARE_GAP / PATCH_BIN)
    bins = np.arange(float(low.min()), top + PATCH_BIN, PATCH_BIN)
    if len(bins) < run + 3:
        return False
    counts, _ = np.histogram(low, bins)
    below = np.maximum.accumulate(counts)
    valley = (counts <= PATCH_VALLEY * below) & (below > 0)
    starts = [i for i in range(len(valley) - run) if valley[i : i + run].all()]
    if not starts:
        return False
    end = starts[0] + run
    while end < len(valley) and valley[end]:
        end += 1
    if end >= len(counts):
        return False  # nothing above the valley: no second cluster
    mask = (lum < float(bins[end])).astype(np.uint8)
    count, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    if count <= 1:
        return False
    patches = stats[1:][stats[1:, cv2.CC_STAT_AREA] >= PATCH_MIN_PIXELS]
    if len(patches) < PATCH_MIN_COUNT:
        return False
    areas = patches[:, cv2.CC_STAT_AREA]
    if float(areas.max()) > PATCH_AREA_RATIO * float(areas.min()):
        return False
    limit = PATCH_SPAN * max(lum.shape)
    spans = np.maximum(patches[:, cv2.CC_STAT_WIDTH], patches[:, cv2.CC_STAT_HEIGHT])
    return bool(np.all(spans <= limit))


def _base_reference(lum: FloatImage, bare: BoolMask | None = None) -> float:
    """Density of the film base: 0.5 % quantile of the image without bare light."""
    if bare is None:
        bare = _bare_light(lum)
    return float(np.percentile(lum[~bare] if bare.any() else lum, 0.5))


def _holder_strips(
    lum: FloatImage,
    d_ref: float,
    settings: AnalyzerSettings,
    bare: BoolMask | None = None,
) -> BoolMask:
    """Translucent holder strips along the four image borders.

    A strip is the run of lines (columns at the left/right border, rows at
    the top/bottom) from the border inwards whose density above d_ref has a
    median >= holder_min and a 10th percentile >= HOLDER_P10 x holder_min
    over the whole side, i.e. uniformly dense along >= 90 % of it. It counts
    only if a base-like line (median <= loose_delta above d_ref) follows
    within HOLDER_STEP of the long edge; the strip then reaches up to that
    line. A motif band at the border (sky) has no base-like line after it.
    Bare-light pixels do not enter the line statistics.
    """
    dens = lum - d_ref
    if bare is not None and bare.any():
        dens = np.where(bare, np.float32(np.nan), dens)
    strips = np.zeros(lum.shape, dtype=bool)
    window = max(2, round(HOLDER_STEP * max(lum.shape)))
    for side, out in (
        (dens, strips),
        (dens[:, ::-1], strips[:, ::-1]),
        (dens.T, strips.T),
        (dens.T[:, ::-1], strips.T[:, ::-1]),
    ):
        out[:, : _holder_width(side, settings, window)] = True
    return strips


def _holder_width(dens: FloatImage, settings: AnalyzerSettings, window: int) -> int:
    """Width of the holder strip at the left border of `dens`, 0 if none."""
    lead = 0  # leading lines without any film pixel (all bare light) are skipped
    while lead < dens.shape[1] and np.isnan(dens[:, lead]).all():
        lead += 1
    if lead:
        width = _holder_width(dens[:, lead:], settings, window)
        return lead + width if width else 0
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # all-bare lines give NaN
        median = np.nanmedian(dens, axis=0)
        p10 = np.nanpercentile(dens, 10, axis=0)
    holder = (median >= settings.holder_min) & (p10 >= HOLDER_P10 * settings.holder_min)
    width = int(np.argmin(holder))  # first line that is not holder
    if not holder[0] or holder[width]:  # no strip, or the whole image
        return 0
    base = np.flatnonzero(median[width : width + window + 1] <= settings.loose_delta)
    return width + int(base[0]) if base.size else 0


def _skew_angle(film: BoolMask) -> float:
    """Angle of the film outline (minAreaRect), normalised to -45..+45 degrees."""
    contours, _ = cv2.findContours(
        film.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    if not contours:
        return 0.0
    _, _, angle = cv2.minAreaRect(max(contours, key=cv2.contourArea))
    angle = float(angle)
    while angle >= 45.0:
        angle -= 90.0
    while angle < -45.0:
        angle += 90.0
    return angle


@dataclass(frozen=True)
class _EdgeBand:
    """Pixels of one band around a frame edge, weighted by gradient magnitude."""

    x: npt.NDArray[np.float64]
    y: npt.NDArray[np.float64]
    weight: npt.NDArray[np.float64]
    horizontal: bool  # top/bottom band: profile over rows, else over columns


def _edge_angle(
    lum: FloatImage, film: BoolMask, edges: Rect, settings: AnalyzerSettings
) -> float | None:
    """Skew angle from the outer edges of the rough frame.

    `edges` are the frame edges before aspect snapping (see _locate), so the
    angle does not depend on how end-shortening cuts the frame.
    Gradient magnitude in bands around the four frame edges only (the frame
    interior is excluded), on the film only: the film/holder boundary is the
    film outline (the minAreaRect fallback), and a holder that sits straight
    on the sensor would otherwise outweigh a tilted frame. The band pixels are
    rotated like geometry.deskew would rotate them; score = sum of squared row
    profiles (top/bottom bands) plus squared column profiles (left/right
    bands). Coarse search, then fine over +-COARSE_STEP around the coarse
    best; ties go to the smaller |angle| (see _best_angle). None when the best
    angle gains less than MIN_GAIN over 0 deg (no usable edge).
    """
    bands = _edge_bands(lum, film, edges)
    center = (lum.shape[1] / 2.0, lum.shape[0] / 2.0)
    steps = int(settings.max_skew_deg / COARSE_STEP)
    coarse = [k * COARSE_STEP for k in range(-steps, steps + 1)]
    scores = {theta: _edge_score(bands, center, theta) for theta in coarse}
    best = _best_angle(scores)
    span = math.ceil(COARSE_STEP / FINE_STEP)  # round(12.5) would give 12
    for k in range(-span, span + 1):
        theta = round(best + k * FINE_STEP, 6)
        if abs(theta) <= settings.max_skew_deg and theta not in scores:
            scores[theta] = _edge_score(bands, center, theta)
    best = _best_angle(scores)
    zero = scores[0.0]
    if zero <= 0.0 or scores[best] < (1.0 + MIN_GAIN) * zero:
        return None
    return best


def _band_angle(scores: npt.NDArray[np.float64], coarse: list[float]) -> float | None:
    """Angle of one edge band: peak of its coarse scores, parabola-refined.

    None if the peak lies at the end of the search range or gains less than
    MIN_GAIN over the weakest angle (no straight edge in the band).
    """
    index = int(np.argmax(scores))
    if index in (0, len(scores) - 1) or scores[index] <= 0.0:
        return None
    if scores[index] < (1.0 + MIN_GAIN) * float(scores.min()):
        return None
    left, mid, right = (float(scores[index + k]) for k in (-1, 0, 1))
    curve = left - 2.0 * mid + right
    offset = 0.0 if curve >= 0.0 else 0.5 * (left - right) / curve
    return coarse[index] + offset * COARSE_STEP


def _edge_differences(
    lum: FloatImage, film: BoolMask, edges: Rect, settings: AnalyzerSettings
) -> tuple[float | None, float | None]:
    """Angle between opposite frame edges: (top - bottom, left - right) in degrees.

    A frame is a rectangle; edges that are not parallel mean the camera does
    not look squarely at the film (keystone). Each of the four edge bands is
    scored on its own over the coarse angles of _edge_angle; a pair without
    a clear edge in both bands gives None. A single frame's value is noisy
    (a band may lock onto something else), so only the roll context judges
    it, over all frames of a batch.
    """
    bands = _edge_bands(lum, film, edges)
    center = (lum.shape[1] / 2.0, lum.shape[0] / 2.0)
    steps = int(settings.max_skew_deg / COARSE_STEP)
    coarse = [k * COARSE_STEP for k in range(-steps, steps + 1)]
    if len(coarse) < 3:
        return None, None
    per_band = np.array(
        [[_edge_score([band], center, theta) for theta in coarse] for band in bands]
    ).reshape(len(bands), len(coarse))
    result: list[float | None] = []
    for horizontal in (True, False):
        angles = [
            _band_angle(per_band[i], coarse)
            for i, band in enumerate(bands)
            if band.horizontal is horizontal
        ]
        if len(angles) == 2 and angles[0] is not None and angles[1] is not None:
            result.append(angles[0] - angles[1])
        else:
            result.append(None)
    return result[0], result[1]


def _best_angle(scores: dict[float, float]) -> float:
    """Highest score; ties go to the smaller |theta|, then to the negative one."""
    return min(scores, key=lambda theta: (-scores[theta], abs(theta), theta))


def _edge_bands(lum: FloatImage, film: BoolMask, rect: Rect) -> list[_EdgeBand]:
    """Bands of EDGE_BAND x long edge inside and outside each frame edge.

    The profile coordinate gets a fixed sub-pixel dither: without it, pixel
    centres fall exactly on the profile bins at 0 deg only, and linear binning
    would favour 0 deg over every other angle.
    """
    height, width = lum.shape
    half = max(2, round(EDGE_BAND * max(rect.height, rect.width)))
    grad_y, grad_x = np.gradient(lum.astype(np.float64))
    size = max(3, max(height, width) // 100) | 1  # as in _film_mask
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (size, size))
    inside = cv2.erode(film.astype(np.uint8), kernel, borderType=cv2.BORDER_REPLICATE)
    magnitude = np.hypot(grad_x, grad_y) * inside
    rng = np.random.default_rng(0)
    spans = [
        (rect.top - half, rect.top + half, rect.left, rect.right, True),
        (rect.bottom - half, rect.bottom + half, rect.left, rect.right, True),
        (rect.top, rect.bottom, rect.left - half, rect.left + half, False),
        (rect.top, rect.bottom, rect.right - half, rect.right + half, False),
    ]
    bands: list[_EdgeBand] = []
    for top, bottom, left, right, horizontal in spans:
        top, bottom = max(0, top), min(height, bottom)
        left, right = max(0, left), min(width, right)
        if bottom <= top or right <= left:
            continue
        yy, xx = np.mgrid[top:bottom, left:right].astype(np.float64)
        dither = rng.random(yy.shape) - 0.5
        if horizontal:
            yy += dither
        else:
            xx += dither
        weight = magnitude[top:bottom, left:right]
        bands.append(_EdgeBand(xx.ravel(), yy.ravel(), weight.ravel(), horizontal))
    return bands


def _edge_score(
    bands: list[_EdgeBand], center: tuple[float, float], theta: float
) -> float:
    """Sum of squared profiles of the bands rotated counter-clockwise by theta."""
    matrix = cv2.getRotationMatrix2D(center, theta, 1.0)
    total = 0.0
    for band in bands:
        row = matrix[1] if band.horizontal else matrix[0]
        pos = row[0] * band.x + row[1] * band.y
        pos -= np.floor(pos.min())
        index = pos.astype(np.int64)
        frac = pos - index
        size = int(index.max()) + 2
        profile = np.bincount(index, band.weight * (1.0 - frac), size)
        profile += np.bincount(index + 1, band.weight * frac, size)
        total += float(np.dot(profile, profile))
    return total


def _local_std(lum: FloatImage, window: int, valid: BoolMask) -> FloatImage:
    """Local std over `valid` pixels only, so the holder cannot spike the film edge."""
    size = (window, window)
    weight = cv2.blur(valid.astype(np.float32), size)
    safe = np.maximum(weight, np.float32(1e-6))
    masked = np.where(valid, lum, np.float32(0.0)).astype(np.float32)
    mean = cv2.blur(masked, size) / safe
    mean_sq = cv2.blur(masked * masked, size) / safe
    variance = np.maximum(mean_sq - mean * mean, np.float32(0.0))
    return np.asarray(np.sqrt(variance), dtype=np.float32)


def _runs(mask: BoolMask) -> list[Span]:
    padded = np.concatenate(([False], mask, [False])).astype(np.int8)
    edges = np.flatnonzero(np.diff(padded))
    return list(zip(edges[::2].tolist(), edges[1::2].tolist(), strict=True))


def _trim_edges(
    loose_fraction: npt.NDArray[np.floating],
    rim: int = 0,
    outside_fraction: npt.NDArray[np.floating] | None = None,
) -> tuple[Span, bool]:
    """Cut base-like bands (rebate, gap rim, holder fringe) touching both ends.

    `rim` and `outside_fraction`: see _trim_end.
    """
    n = len(loose_fraction)
    if outside_fraction is None:
        off = np.zeros(n, bool)
    else:
        off = np.asarray(outside_fraction > OUTSIDE_FRACTION)
    lo = _trim_end(loose_fraction, rim, off)
    hi = n - _trim_end(loose_fraction[::-1], rim, off[::-1])
    if hi - lo < 0.1 * n:
        return (0, n), False
    return (lo, hi), lo > 0 or hi < n


def _trim_end(loose_fraction: npt.NDArray[np.floating], rim: int, off: BoolMask) -> int:
    """Number of lines to cut at the beginning of an axis of the film box.

    The base-like band that touches the end is cut. With `rim`, a band may
    also lie behind the soft film edge (see _locate): up to `rim` lines that
    are not base-like themselves, counted from behind the lines that lie
    mostly outside the film (`off`; a film that is not exactly parallel to
    the image has a few of them at each end of its box, base-like but no
    rebate). Such a band does not touch the end, so it must be clear along
    nearly its whole length, as a gap between frames is (GAP_FRACTION): a
    band that is base-like along most of it only (EDGE_BAND_FRACTION) may as
    well be a dark part of the picture. Without a band behind the soft edge
    nothing more is cut.
    """
    n = len(loose_fraction)
    base = np.asarray(loose_fraction > EDGE_BAND_FRACTION)
    lo = 0
    while lo < n and base[lo]:
        lo += 1
    if rim <= 0:
        return lo
    clear = np.asarray(loose_fraction > GAP_FRACTION)
    first = 0 if off.all() else int(np.argmin(off))
    hits = np.flatnonzero(clear[first : first + rim + 1])
    if not hits.size or first + int(hits[0]) < lo:
        return lo
    end = first + int(hits[0])
    while end < n and clear[end]:
        end += 1
    return end


def _long_axis(
    strict_fraction: npt.NDArray[np.floating],
    loose_fraction: npt.NDArray[np.floating],
    min_run: int,
    rim: int = 0,
    outside_fraction: npt.NDArray[np.floating] | None = None,
) -> tuple[Span, bool]:
    """Trim the ends, then split at inter-frame gaps; keep the widest segment."""
    (lo, hi), trimmed = _trim_edges(loose_fraction, rim, outside_fraction)
    gaps = [
        (a, b)
        for a, b in _runs(strict_fraction[lo:hi] > GAP_FRACTION)
        if b - a >= min_run
    ]
    cuts = [lo, *(lo + v for gap in gaps for v in gap), hi]
    segments = [(cuts[i], cuts[i + 1]) for i in range(0, len(cuts), 2)]
    best = max(segments, key=lambda s: s[1] - s[0])
    return best, trimmed or bool(gaps)


def _snap_aspect(
    width: float, height: float, tolerance: float
) -> tuple[str, tuple[float, float]]:
    long_side, short_side = max(width, height), min(width, height)
    if short_side <= 0:
        return "free", (width, height)
    ratio = long_side / short_side
    name, target = min(ASPECTS.items(), key=lambda kv: abs(ratio - kv[1]) / kv[1])
    if abs(ratio - target) / target >= tolerance:
        return "free", (width, height)
    if ratio > target:
        long_side = short_side * target
    else:
        short_side = long_side / target
    if width >= height:
        return name, (long_side, short_side)
    return name, (short_side, long_side)


def _shrink_span(
    band: FloatImage, span: Span, length: float
) -> tuple[Span, tuple[int | None, int | None]]:
    """Shrink span to length; also returns the anchors it used.

    band is the density above the film base, shrinking axis along columns and
    the other axis' frame extent along rows. An end with a sharp straight edge
    nearby is a frame border and stays put: excess goes to the other end. With
    both ends anchored the excess is split evenly, unless that would keep a
    band outside an anchoring edge (fog or rebate beyond the border): then the
    split moves just enough to remove it, or centres between both edges when
    they are closer than length. Without any anchor, the excess is taken where
    the removed bands have the lowest summed median density (fog, rebate, gap
    fringe); ties resolve towards the symmetric split. The anchors are the
    edge indices per end (None = not anchored) for the crop reason;
    (None, None) when nothing had to be cut.
    """
    lo, hi = span
    excess = round((hi - lo) - length)
    if excess <= 0:
        return span, (None, None)
    lo_edge, hi_edge = _anchor_edges(band, span)
    if lo_edge is not None and hi_edge is not None:
        start = _split_between_edges(excess, lo_edge + 1 - lo, hi - (hi_edge + 1))
    elif lo_edge is not None:
        start = 0
    elif hi_edge is not None:
        start = excess
    else:
        profile = np.median(band, axis=0)
        cum = np.concatenate(([0.0], np.cumsum(profile[lo:hi], dtype=np.float64)))
        k = np.arange(excess + 1)
        cost = cum[k] + (cum[-1] - cum[len(cum) - 1 - (excess - k)])
        cost = cost + 1e-9 * np.abs(k - excess / 2.0)
        start = int(np.argmin(cost))
    return (lo + start, hi - (excess - start)), (lo_edge, hi_edge)


def _explain_shrink(
    before: Span,
    after: Span,
    anchors: tuple[int | None, int | None],
    axis: str,
    names: tuple[str, str],
    side: int,
) -> str:
    """Reason for the end-shortening of one axis; empty if nothing was cut.

    Sizes are percent of the image side along that axis (analysis preview).
    """
    excess = (before[1] - before[0]) - (after[1] - after[0])
    if excess <= 0:
        return ""
    anchored = [
        f"{name} edge"
        for name, edge in zip(names, anchors, strict=True)
        if edge is not None
    ]
    state = " + ".join(anchored) + " anchored" if anchored else "no edge anchored"
    from_lo, from_hi = after[0] - before[0], before[1] - after[1]
    if from_hi == 0:
        taken = f"taken from the {names[0]}"
    elif from_lo == 0:
        taken = f"taken from the {names[1]}"
    else:
        taken = (
            f"split, {_percent(from_lo, side)} from the {names[0]}"
            f" and {_percent(from_hi, side)} from the {names[1]}"
        )
    if not anchored:
        taken += " (lower density)"
    return f"{axis}: {state}, excess {_percent(excess, side)} of the {axis} {taken}"


def _split_between_edges(excess: int, outer_lo: int, outer_hi: int) -> int:
    """Excess taken at the low end when both ends are anchored.

    outer_lo/outer_hi: span pixels outside the anchoring edge at each end
    (negative when the edge lies outside the span). Start from the even split
    and move it just enough that no outer band stays; if both cannot go, centre
    the frame between the two edges.
    """
    low, high = outer_lo, excess - outer_hi
    start = min(max(excess // 2, low), high) if low <= high else (low + high) // 2
    return min(max(start, 0), excess)


def _anchor_edges(band: FloatImage, span: Span) -> tuple[int | None, int | None]:
    """Sharp straight edge near each end of span, or None.

    Edge score per column = median over rows of |first difference|; an end is
    anchored if the strongest score within EDGE_WINDOW of the axis length
    reaches EDGE_FACTOR x the median score inside the span. Returns the index
    of that strongest step (between columns k and k + 1) per end.
    """
    lo, hi = span
    if hi - lo < 3:  # no inside to compare with (tiny crops)
        return None, None
    scores = np.median(np.abs(np.diff(band, axis=1)), axis=0)
    typical = float(np.median(scores[lo : hi - 1]))
    window = max(1, round(EDGE_WINDOW * band.shape[1]))

    def anchor(end: int) -> int | None:
        first = max(0, end - window)
        near = scores[first : end + window]
        if near.size == 0 or float(near.max()) < EDGE_FACTOR * typical:
            return None
        return int(first + near.argmax())

    return anchor(lo), anchor(hi - 1)


def _tint(crop: FloatImage, d_min: Triple, d_white: Triple, threshold: float) -> Tint:
    """What the picture looks like: no colour, colour for certain, or unsure.

    "none": no part of the frame is coloured (p99.9 of the deviation of the
    channels from each other, in blocks of BW_BLOCK pixels, below
    `threshold`). A colour photo may be mostly neutral with a few coloured
    details, while black-and-white film has no colour anywhere: a high
    percentile catches even a small coloured share.
    "colour": the same measure over blocks of COLOUR_BLOCK pixels reaches
    COLOUR_CLEAR x `threshold` beyond what all blocks of the same tone share:
    at the sensor's limit the channels of dense black-and-white film drift
    apart with the density, while colours differ at one tone. In between
    nothing is said: the noise of a dense black-and-white negative lies
    there as well as a colour picture of a nearly colourless subject.
    """
    d_min_arr = np.asarray(d_min, np.float32)
    d_hi = np.maximum(
        np.asarray(d_white, np.float32) - d_min_arr, np.float32(MIN_SPREAD)
    )
    norm, _ = normalize_density(crop, d_min_arr, d_hi)
    fine = _channel_deviation(norm, BW_BLOCK)
    if fine is None:
        return "unsure"
    if fine < threshold:
        return "none"
    coarse = _channel_deviation(norm, COLOUR_BLOCK, same_tone=True)
    if coarse is not None and coarse >= COLOUR_CLEAR * threshold:
        return "colour"
    return "unsure"


def _channel_deviation(
    norm: FloatImage, block: int, *, same_tone: bool = False
) -> float | None:
    """p99.9 of how far the channels of a block mean lie apart; None: too small.

    With `same_tone` only the difference from the median of the blocks of
    about the same tone (TONE_GROUPS of equal size) counts.
    """
    h, w = norm.shape[0] // block * block, norm.shape[1] // block * block
    if h == 0 or w == 0:
        return None
    blocks = norm[:h, :w].reshape(h // block, block, w // block, block, 3)
    means = blocks.mean(axis=(1, 3))
    tone = means.mean(axis=2, keepdims=True)
    cast = (means - tone).reshape(-1, 3)
    if same_tone:
        for group in np.array_split(np.argsort(tone, axis=None), TONE_GROUPS):
            if len(group):
                cast[group] -= np.median(cast[group], axis=0)
    return float(np.percentile(np.abs(cast).mean(axis=1), BW_PERCENTILE))
