"""Geometry primitives: rectangles, detected frame, deskew and user orientation."""

import math
from dataclasses import dataclass, field, replace
from typing import Literal

import cv2
import numpy as np
import numpy.typing as npt

type Point = tuple[float, float]
type Quadrilateral = tuple[Point, Point, Point, Point]
type Rotation = Literal[0, 90, 180, 270]

CROP_INSET = 0.01  # per end, x that side: the crop lies at most this far inside
MEASURE_INSET = 0.10  # per side; statistics use the inner 80 %
PICTURE_INTERPOLATION = cv2.INTER_LANCZOS4  # deskew of the developed picture
EDGE_INSET = 0.03  # per side; window for bright picture parts near the border


@dataclass(frozen=True)
class Rect:
    """Axis-aligned pixel rectangle; bottom and right are exclusive."""

    top: int
    left: int
    bottom: int
    right: int

    def __post_init__(self) -> None:
        if self.bottom <= self.top or self.right <= self.left:
            raise ValueError(f"empty rectangle: {self}")

    @property
    def height(self) -> int:
        return self.bottom - self.top

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def area(self) -> int:
        return self.height * self.width

    def shifted(self, x: int, y: int) -> "Rect":
        return Rect(self.top + y, self.left + x, self.bottom + y, self.right + x)

    def inner(self, fraction: float = MEASURE_INSET) -> "Rect":
        """Return the rectangle pulled in by `fraction` of its size per side."""
        dh, dw = int(self.height * fraction), int(self.width * fraction)
        if self.height - 2 * dh < 1 or self.width - 2 * dw < 1:
            return self
        return Rect(self.top + dh, self.left + dw, self.bottom - dh, self.right - dw)

    def slices(self) -> tuple[slice, slice]:
        """Return (row slice, column slice) for numpy indexing."""
        return slice(self.top, self.bottom), slice(self.left, self.right)

    def clamp(self, height: int, width: int) -> "Rect":
        """Return the rectangle restricted to an image of the given size."""
        return Rect(
            max(0, self.top),
            max(0, self.left),
            min(height, self.bottom),
            min(width, self.right),
        )


@dataclass(frozen=True, eq=False)
class EdgeProfiles:
    """Where straight edges cross the film, for fitting a frame of known size.

    `columns[k]` is the vertical edge between preview columns k and k + 1:
    the median over the film's rows of the density step, positive where the
    density rises to the right (unexposed film, then picture: the left
    border of a frame) and negative where it falls (a right border).
    `rows[k]` is the same for horizontal edges, top to bottom. `box` is the
    film's bounding box: a frame never reaches outside it.
    `base_columns[k]` / `base_rows[k]` tell whether
    preview column / row k is unexposed film across the film (rebate, a gap
    between frames, or a dark picture edge): a frame may begin or end with
    such lines but never has them in its middle, where they are the gap to
    the next frame.
    """

    columns: npt.NDArray[np.float32]
    rows: npt.NDArray[np.float32]
    box: Rect
    base_columns: npt.NDArray[np.bool_] | None = None
    base_rows: npt.NDArray[np.bool_] | None = None


@dataclass(frozen=True)
class FrameGeometry:
    """Detected image frame in coordinates of the deskewed analysis image."""

    source_shape: tuple[int, int]
    angle_deg: float
    center: tuple[float, float]
    size: tuple[float, float]
    confident: bool
    aspect: str
    reason: str = ""  # why the crop and rotation are what they are
    edges: EdgeProfiles | None = field(default=None, compare=False, repr=False)
    # degrees between opposite frame edges (top - bottom, left - right)
    edge_skew: tuple[float | None, float | None] = field(
        default=(None, None), compare=False, repr=False
    )
    # the crop came with the file (see given_frame): it is used exactly as
    # it is, and the picture is turned around its centre
    given: bool = False
    # how far clear film reaches into the frame at its left, top, right and
    # bottom end, as shares of that side (see crop_rect); None: not measured
    trim: tuple[float, float, float, float] | None = field(
        default=None, compare=False, repr=False
    )

    # Clockwise, starting at top left in deskewed preview coordinates.
    # Pixel boundaries run from 0 to width/height.
    boundary: Quadrilateral | None = field(default=None, compare=False, repr=False)
    # Like trim and boundary, perspective is a result of measuring this frame.
    perspective: bool = field(default=False, compare=False)
    missing_edges: tuple[str, ...] = field(default=(), compare=False)

    @property
    def needs_review(self) -> bool:
        return not self.confident or bool(self.missing_edges)

    def alignment(
        self, shape: tuple[int, int], *, upright: bool = False
    ) -> npt.NDArray[np.float64]:
        """Source to rectified pixel centres, including the rotation at most once."""
        matrix = np.eye(3, dtype=np.float64)
        if self.angle_deg and not upright:
            centre = self.pivot(shape) or (shape[1] / 2, shape[0] / 2)
            matrix[:2] = cv2.getRotationMatrix2D(centre, self.angle_deg, 1)
        if self.perspective and self.boundary is not None:
            left, right = self.span(0)
            top, bottom = self.span(1)
            scale = shape[1] / self.source_shape[1]
            target = np.array(
                [(left, top), (right, top), (right, bottom), (left, bottom)], np.float32
            )
            source = np.asarray(self.boundary, np.float32)
            warp = cv2.getPerspectiveTransform(
                source * scale - 0.5, target * scale - 0.5
            )
            matrix = warp @ matrix
        return matrix

    def pivot(self, shape: tuple[int, int]) -> tuple[float, float] | None:
        """Where an image of `shape` is turned around; None: its centre.

        A given crop is turned around its own centre, so it stays where it
        is and inside the image, wherever it lies.
        """
        if not self.given:
            return None
        scale = shape[1] / self.source_shape[1]
        return self.center[0] * scale, self.center[1] * scale

    def span(self, axis: int) -> tuple[float, float]:
        """(low, high) of the frame along x (axis 0) or y (axis 1)."""
        return (
            self.center[axis] - self.size[axis] / 2.0,
            self.center[axis] + self.size[axis] / 2.0,
        )

    def fitted(
        self, size: tuple[float, float], aspect: str, *, need_edges: bool
    ) -> "FrameGeometry | None":
        """This frame with the known `size` (width, height), placed by its edges.

        Per axis the frame of that length is put where the two edges it would
        have are strongest (`edges`). It must cover the detected frame if that
        is shorter (nothing found is given up), or lie inside it if that is
        longer (an uncertain crop holds rebate or neighbouring frames). With
        `need_edges` both ends of each axis must lie on a clear edge (at
        least FIT_EDGE_FACTOR x the typical edge strength on the film): a
        frame of another size, e.g. a panorama, has no such pair of edges
        and is left alone. None if it cannot be placed that way.
        """
        if self.edges is None:
            return None
        box = self.edges.box
        placed: list[float] = []
        for axis, (scores, base, low, high) in enumerate(
            (
                (self.edges.columns, self.edges.base_columns, box.left, box.right),
                (self.edges.rows, self.edges.base_rows, box.top, box.bottom),
            )
        ):
            start = _place(
                scores, self.span(axis), size[axis], (low, high), need_edges, base
            )
            if start is None:
                return None
            placed.append(start + size[axis] / 2.0)
        return replace(
            self,
            center=(placed[0], placed[1]),
            size=size,
            confident=True,
            aspect=aspect,
            # The next pass must measure this new frame's own limits.
            boundary=None,
            trim=None,
            perspective=False,
            missing_edges=(),
        )

    def fitted_format(
        self, size: tuple[float, float], aspect: str, tolerance: float
    ) -> "FrameGeometry | None":
        """A frame with the proportions of `size`, found in this picture.

        For a confident frame that came out in another format than its roll
        (the neighbouring frame was taken in, say): cutting into it gives
        picture away, so the roll's frame must show itself. Every length
        within `tolerance` of `size` (whole preview pixels of the longer
        side, the proportions kept) is tried; per axis the frame is placed
        like `fitted` does, but each of its four ends must be a frame's end:
        a strong edge (at least FORMAT_EDGE_FACTOR x the typical edge
        strength on the film) or unexposed film right outside (rebate or the
        gap to the next frame, `EdgeProfiles.base_columns` / `base_rows`).
        Among the lengths that can be placed the one with the strongest
        edges exactly at its ends wins, then the strongest edges near them,
        then the length nearest to `size`.
        None if no length can be placed that way.
        """
        if self.edges is None:
            return None
        box = self.edges.box
        axes = (
            (self.edges.columns, self.edges.base_columns, box.left, box.right),
            (self.edges.rows, self.edges.base_rows, box.top, box.bottom),
        )
        longer = 0 if size[0] >= size[1] else 1
        ratio = size[longer] / max(size[1 - longer], 1.0)
        best: tuple[tuple[float, float, float], list[float], list[float]] | None = None
        first = math.ceil(size[longer] * (1.0 - tolerance))
        last = math.floor(size[longer] * (1.0 + tolerance))
        for length in range(first, last + 1):
            lengths = [0.0, 0.0]
            lengths[longer] = float(length)
            lengths[1 - longer] = float(round(length / ratio))
            starts: list[float] = []
            exact = near = 0.0
            for axis, (scores, base, low, high) in enumerate(axes):
                found = _place_on_ends(
                    scores, base, self.span(axis), lengths[axis], (low, high)
                )
                if found is None:
                    break
                starts.append(found[0])
                exact += found[1]
                near += found[2]
            else:
                key = (exact, near, -abs(length - size[longer]))
                if best is None or key > best[0]:
                    best = (key, starts, lengths)
        if best is None:
            return None
        _, starts, lengths = best
        return replace(
            self,
            center=(starts[0] + lengths[0] / 2.0, starts[1] + lengths[1] / 2.0),
            size=(lengths[0], lengths[1]),
            confident=True,
            aspect=aspect,
            # The next pass must measure this new frame's own limits.
            boundary=None,
            trim=None,
            perspective=False,
            missing_edges=(),
        )

    def crop_rect(
        self, shape: tuple[int, int], inset: float = CROP_INSET, *, trimmed: bool = True
    ) -> Rect:
        """Return the frame for an image of `shape`, pulled inwards.

        Measured boundaries define the largest safe rectangle even when
        the optional margin is zero. For an estimated rim, `inset` caps
        the margin at each end. With `trimmed=False`, apply only `inset`
        to the initial frame. A given crop is never pulled in.
        """
        scale = shape[1] / self.source_shape[1]
        cx, cy = self.center[0] * scale, self.center[1] * scale
        width, height = self.size[0] * scale, self.size[1] * scale
        if self.given or (inset == 0 and self.boundary is None):
            left, top, right, bottom = (0.0,) * 4
        elif trimmed and self.trim is not None:
            # Measured boundaries must be respected even at the converging
            # end of a trapezoid. A guessed clear rim is capped at inset.
            left, top, right, bottom = (
                self.trim
                if self.boundary
                else tuple(min(end, inset) for end in self.trim)
            )
        else:
            left, top, right, bottom = (inset,) * 4
        slack_x, slack_y = max(0.0, width - 1.0), max(0.0, height - 1.0)
        if (left + right) * width > slack_x:
            left = right = slack_x / (2 * width)
        if (top + bottom) * height > slack_y:
            top = bottom = slack_y / (2 * height)
        if trimmed and self.boundary and self.trim:
            # Round the retained dimensions once. Independently rounding
            # opposite edges can cost a complete extra row or column.
            w = max(1, round(width * (1 - left - right)))
            h = max(1, round(height * (1 - top - bottom)))
            x = round(cx + ((left - right) * width - w) / 2)
            y = round(cy + ((top - bottom) * height - h) / 2)
            return Rect(y, x, y + h, x + w).clamp(shape[0], shape[1])
        y0 = round(cy - height / 2 + top * height)
        x0 = round(cx - width / 2 + left * width)
        rect = Rect(
            y0,
            x0,
            max(y0 + 1, round(cy + height / 2 - bottom * height)),
            max(x0 + 1, round(cx + width / 2 - right * width)),
        )
        return rect.clamp(shape[0], shape[1])


def same_proportions(
    trim: tuple[float, float, float, float],
) -> tuple[float, float, float, float]:
    """`trim` (left, top, right, bottom) with both directions losing the same share.

    The direction that loses less is cut further, at the end that loses
    less first, until both lose as much: the crop then has the proportions
    of the frame, and no end loses more than the largest of the four.
    """
    left, top, right, bottom = trim
    most = max(left + right, top + bottom)

    def widened(low: float, high: float) -> tuple[float, float]:
        extra = most - low - high
        gap = min(extra, abs(low - high))  # level the two ends first
        low, high = (low + gap, high) if low < high else (low, high + gap)
        return low + (extra - gap) / 2, high + (extra - gap) / 2

    left, right = widened(left, right)
    top, bottom = widened(top, bottom)
    return left, top, right, bottom


GIVEN_MIN_SIDE = 0.02  # a given crop is at least this x the image side long
GIVEN_MAX_ANGLE = 45.0  # degrees: Camera Raw turns a crop no further
GIVEN_SLACK = 0.002  # x the image side a given crop may lie outside the image
GIVEN_NOTE = "crop taken from the file"


def given_frame(
    corners: tuple[float, float, float, float],
    angle_deg: float,
    shape: tuple[int, int],
    aspects: dict[str, float],
    tolerance: float,
) -> FrameGeometry | None:
    """The frame of a crop that came with the file; None if it gives none.

    `corners` are top, left, bottom and right as Camera Raw stores them:
    fractions of the image of `shape` (height, width). With an angle,
    left/top and right/bottom are the two opposite corners of the turned
    rectangle; turning the image counter-clockwise by `angle_deg` (as
    `deskew` does) sets it upright. The frame keeps the middle between the
    two corners as its centre, and the image is turned around that point
    (FrameGeometry.pivot).

    None for values that give no picture: outside the image (more than
    GIVEN_SLACK; less is limited), turned by more than GIVEN_MAX_ANGLE, a
    side shorter than GIVEN_MIN_SIDE x the image side, or an upright frame
    that does not fit the image. The frame is named after the format of
    `aspects` it fits within `tolerance`, else "free".
    """
    top, left, bottom, right = corners
    values = (top, left, bottom, right, angle_deg)
    if not all(math.isfinite(v) for v in values) or abs(angle_deg) > GIVEN_MAX_ANGLE:
        return None
    if min(values[:4]) < -GIVEN_SLACK or max(values[:4]) > 1.0 + GIVEN_SLACK:
        return None
    height, width = shape
    x0, x1 = (min(max(v, 0.0), 1.0) * width for v in (left, right))
    y0, y1 = (min(max(v, 0.0), 1.0) * height for v in (top, bottom))
    # the diagonal between the two corners, seen in the turned image
    radians = math.radians(angle_deg)
    cos, sin = math.cos(radians), math.sin(radians)
    dx, dy = x1 - x0, y1 - y0
    frame_w, frame_h = dx * cos + dy * sin, -dx * sin + dy * cos
    if frame_w < GIVEN_MIN_SIDE * width or frame_h < GIVEN_MIN_SIDE * height:
        return None
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    slack = GIVEN_SLACK * max(width, height)
    if (
        cx - frame_w / 2.0 < -slack
        or cx + frame_w / 2.0 > width + slack
        or cy - frame_h / 2.0 < -slack
        or cy + frame_h / 2.0 > height + slack
    ):
        return None
    ratio = max(frame_w, frame_h) / min(frame_w, frame_h)
    name, target = min(aspects.items(), key=lambda item: abs(ratio - item[1]))
    fits = abs(ratio - target) / target <= tolerance
    turned = f" (turned {angle_deg:.2f}\N{DEGREE SIGN})" if angle_deg else ""
    return FrameGeometry(
        source_shape=shape,
        angle_deg=angle_deg,
        center=(cx, cy),
        size=(frame_w, frame_h),
        confident=True,
        aspect=name if fits else "free",
        reason=f"{GIVEN_NOTE}{turned}",
        given=True,
    )


EDGE_TOLERANCE = 2  # preview pixels an edge may lie beside the expected place
FIT_EDGE_FACTOR = 2.5  # a clear edge: this x the median edge strength on the film
# A frame's end: this x the median edge strength. In real pictures the
# strongest 1 % of the edges inside the picture mostly reach 3 to 23 x the
# median, a frame's border at the gap 100 x.
FORMAT_EDGE_FACTOR = 25.0


class _Steps:
    """Steps up (a frame begins) and down (it ends) near a place of a profile."""

    def __init__(self, scores: npt.NDArray[np.float32]) -> None:
        window = 2 * EDGE_TOLERANCE + 1
        self.signed = scores.astype(np.float64)
        # a frame begins with a step up from unexposed film and ends with a
        # step down: the strongest such step within the tolerance of each index
        self.rising, self.falling = (
            np.max(
                np.lib.stride_tricks.sliding_window_view(
                    np.pad(np.maximum(sign * self.signed, 0.0), EDGE_TOLERANCE + 1),
                    window,
                ),
                axis=1,
            )
            for sign in (1.0, -1.0)
        )

    def near(self, index: int, *, falling: bool) -> float:
        """Strongest step within EDGE_TOLERANCE of a span's end at `index`."""
        # steps[i] covers scores[i - 1 - EDGE_TOLERANCE ... i - 1 + EDGE_TOLERANCE]:
        # the edge of a span starting at column `index` is the step index - 1
        steps = self.falling if falling else self.rising
        return float(steps[min(max(index, 0), len(steps) - 1)])

    def exact(self, index: int, *, falling: bool) -> float:
        """The step exactly at a span's end at `index`."""
        step = index - 1
        if not 0 <= step < len(self.signed):
            return 0.0
        return max((-1.0 if falling else 1.0) * float(self.signed[step]), 0.0)

    def typical(self, limits: tuple[int, int]) -> float:
        """Median edge strength between the limits."""
        inside = np.abs(self.signed[limits[0] : max(limits[0] + 1, limits[1] - 1)])
        return float(np.median(inside))


def _starts(
    own: tuple[float, float],
    size: int,
    limits: tuple[int, int],
    base: npt.NDArray[np.bool_] | None,
) -> list[int]:
    """Where a span of `size` may start: see _place."""
    if size < 2 or size > limits[1] - limits[0]:
        return []
    own_lo, own_hi = round(own[0]), round(own[1])
    if own_hi - own_lo <= size:
        first, last = own_hi - size, own_lo
    else:
        first, last = own_lo, own_hi - size
    first, last = max(first, limits[0]), min(last, limits[1] - size)
    # a run of unexposed lines in the middle is the gap to the next frame
    gaps = _base_runs(base) if base is not None else []
    return [
        s
        for s in range(first, last + 1)
        if not any(s < lo and hi < s + size for lo, hi in gaps)
    ]


def _place(
    scores: npt.NDArray[np.float32],
    own: tuple[float, float],
    length: float,
    limits: tuple[int, int],
    need_edges: bool = False,
    base: npt.NDArray[np.bool_] | None = None,
) -> float | None:
    """Start of a span of `length` whose two ends lie on the strongest edges.

    Candidates cover `own` if it is shorter than `length`, else lie inside
    it; all stay within `limits`. Edges within EDGE_TOLERANCE count; among
    equals the start with the edges exactly at its ends wins, then the one
    nearest to centring the span on `own`. With `need_edges` the result is
    None unless both ends lie on an edge of at least FIT_EDGE_FACTOR x the
    median strength between the limits.
    """
    size = round(length)
    starts = _starts(own, size, limits, base)
    if not starts:
        return None
    steps = _Steps(scores)
    centred = (round(own[0]) + round(own[1]) - size) / 2.0
    best = max(
        starts,
        key=lambda s: (
            # both edges close by
            steps.near(s, falling=False) + steps.near(s + size, falling=True),
            # ... and exactly here
            steps.exact(s, falling=False) + steps.exact(s + size, falling=True),
            -abs(s - centred),
        ),
    )
    if need_edges:
        clear = FIT_EDGE_FACTOR * steps.typical(limits)
        weakest = min(
            steps.near(best, falling=False), steps.near(best + size, falling=True)
        )
        if clear <= 0.0 or weakest < clear:
            return None
    return float(best)


def _place_on_ends(
    scores: npt.NDArray[np.float32],
    base: npt.NDArray[np.bool_] | None,
    own: tuple[float, float],
    length: float,
    limits: tuple[int, int],
) -> tuple[float, float, float] | None:
    """Start of a span of `length` both ends of which are a frame's end.

    Candidates as in _place. An end counts if a step of at least
    FORMAT_EDGE_FACTOR x the median strength between the limits lies within
    EDGE_TOLERANCE of it, or if a line right outside it (same tolerance) is
    unexposed film (`base`). Of these candidates the one with the strongest
    steps exactly at its ends is taken, among equals the one with the
    strongest steps near them, then the first. Returns its start, the two
    steps exactly at the ends (summed) and the two near them (summed); None
    without a candidate.
    """
    size = round(length)
    steps = _Steps(scores)
    strong = FORMAT_EDGE_FACTOR * steps.typical(limits)

    def unexposed(first_outside: int) -> bool:
        if base is None:
            return False
        low = max(first_outside - EDGE_TOLERANCE, 0)
        return bool(base[low : max(first_outside + EDGE_TOLERANCE + 1, 0)].any())

    best: tuple[tuple[float, float], int] | None = None
    for start in _starts(own, size, limits, base):
        rise = steps.near(start, falling=False)
        fall = steps.near(start + size, falling=True)
        begins = (strong > 0.0 and rise >= strong) or unexposed(start - 1)
        ends = (strong > 0.0 and fall >= strong) or unexposed(start + size)
        if not (begins and ends):
            continue
        key = (
            steps.exact(start, falling=False) + steps.exact(start + size, falling=True),
            rise + fall,
        )
        if best is None or key > best[0]:
            best = (key, start)
    if best is None:
        return None
    return float(best[1]), best[0][0], best[0][1]


def _base_runs(base: npt.NDArray[np.bool_]) -> list[tuple[int, int]]:
    """(start, end) of every run of True in `base`, end exclusive."""
    padded = np.concatenate(([False], base, [False])).astype(np.int8)
    edges = np.flatnonzero(np.diff(padded))
    return list(zip(edges[::2].tolist(), edges[1::2].tolist(), strict=True))


def deskew[T: np.generic](
    img: npt.NDArray[T],
    angle_deg: float,
    *,
    interpolation: int = cv2.INTER_LINEAR,
    border: int = cv2.BORDER_REPLICATE,
    center: tuple[float, float] | None = None,
) -> npt.NDArray[T]:
    """Rotate `img` counter-clockwise by `angle_deg` around its centre.

    `center` (x, y) is turned around instead (FrameGeometry.pivot).

    The default (bilinear) is for masks and the analysis preview; the
    developed picture uses PICTURE_INTERPOLATION, which keeps grain and fine
    detail as sharp as in frames that need no rotation.

    A sharp filter has negative lobes. The unclipped picture holds values far
    outside 0-1 (dust, the holder), which those lobes would spread as a
    checkerboard of extremes, so every result is limited to the range of the
    source pixels around it.
    """
    if angle_deg == 0.0:
        return img
    height, width = img.shape[:2]
    middle = (width / 2.0, height / 2.0) if center is None else center
    matrix = cv2.getRotationMatrix2D(middle, angle_deg, 1.0)
    rotated = np.asarray(
        cv2.warpAffine(
            img, matrix, (width, height), flags=interpolation, borderMode=border
        ),
        dtype=img.dtype,
    )
    if interpolation not in (cv2.INTER_NEAREST, cv2.INTER_LINEAR):
        _limit_to_surroundings(rotated, img, matrix, border)
    return rotated


def align_full[T: np.generic](
    img: npt.NDArray[T], geometry: FrameGeometry
) -> tuple[npt.NDArray[T], int, int]:
    """Rectify once, extending the canvas to retain every corner of the scan.

    Return the translation of the preview's coordinate system as well, so
    both the crop and statistics move by the exact same integer offset.
    """
    if not (geometry.angle_deg or geometry.perspective):
        return img, 0, 0
    height, width = img.shape[:2]
    matrix = geometry.alignment((height, width))
    corners = (
        np.array([[(0, 0), (width, 0), (width, height), (0, height)]], np.float64) - 0.5
    )
    mapped = cv2.perspectiveTransform(corners, matrix)[0] + 0.5
    low = np.minimum(np.floor(mapped.min(axis=0)), 0).astype(int)
    high = np.maximum(np.ceil(mapped.max(axis=0)), (width, height)).astype(int)
    xoff, yoff = -int(low[0]), -int(low[1])
    size = int(high[0]) + xoff, int(high[1]) + yoff
    matrix[0] += xoff * matrix[2]
    matrix[1] += yoff * matrix[2]
    border = cv2.BORDER_REPLICATE
    aligned = np.asarray(
        cv2.warpPerspective(
            img, matrix, size, flags=PICTURE_INTERPOLATION, borderMode=border
        ),
        dtype=img.dtype,
    )
    _limit_to_surroundings(aligned, img, matrix, border)
    return aligned, xoff, yoff


def _limit_to_surroundings[T: np.generic](
    rotated: npt.NDArray[T],
    source: npt.NDArray[T],
    matrix: npt.NDArray[np.float64],
    border: int,
) -> None:
    """Clip `rotated` in place to the 3 x 3 source range around each pixel.

    The 3 x 3 block around the nearest source pixel holds the four pixels a
    result lies between. One channel at a time keeps the extra memory small.
    """
    size = (rotated.shape[1], rotated.shape[0])
    block = np.ones((3, 3), dtype=np.uint8)
    planes = (
        [(rotated, source)]
        if rotated.ndim == 2
        else [(rotated[..., c], source[..., c]) for c in range(rotated.shape[2])]
    )
    for out, src in planes:
        plane = np.ascontiguousarray(src)
        for extreme, limit in ((cv2.erode, np.maximum), (cv2.dilate, np.minimum)):
            warp = cv2.warpPerspective if matrix.shape[0] == 3 else cv2.warpAffine
            bound = warp(
                extreme(plane, block),
                matrix,
                size,
                flags=cv2.INTER_NEAREST,
                borderMode=border,
            )
            limit(out, bound, out=out)


def orient[T: np.generic](
    img: npt.NDArray[T], rect: Rect, rotation: Rotation, mirror: bool
) -> tuple[npt.NDArray[T], Rect]:
    """Mirror horizontally (optional), then rotate clockwise; crop follows."""
    if mirror:
        width = img.shape[1]
        img = img[:, ::-1]
        rect = Rect(rect.top, width - rect.right, rect.bottom, width - rect.left)
    for _ in range(rotation // 90):
        height = img.shape[0]
        img = np.rot90(img, k=-1)
        rect = Rect(rect.left, height - rect.bottom, rect.right, height - rect.top)
    return np.ascontiguousarray(img), rect
