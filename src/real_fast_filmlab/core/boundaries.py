"""Confirm the four film edges, then maximise the safe area at fixed aspect."""

from dataclasses import dataclass, replace
from itertools import combinations

import cv2
import numpy as np
import numpy.typing as npt

from real_fast_filmlab.core.converter import FloatImage
from real_fast_filmlab.core.geometry import (
    FrameGeometry,
    Point,
    Quadrilateral,
    same_proportions,
)

type Mask = npt.NDArray[np.bool_]
type Vector = npt.NDArray[np.float64]
SIDES = ("left", "top", "right", "bottom")
EDGE_SEARCH = 0.065  # maximum refinement as a share of the short side
MIN_SUPPORT = 0.55  # an edge must be visible across most of its length
PART_SUPPORT = 1 / 3  # ... or across this much where the format confirms it
FORMAT_MATCH = 0.005  # width / height of measured frames, relative to the format
MAX_SLOPE = 0.14  # after rotation, about eight degrees
MARGIN = 1.0  # preview pixel for fit, rounding and resampling error


@dataclass(frozen=True)
class _Line:
    """Across = offset + slope * along. Coordinates describe pixel boundaries."""

    offset: float
    slope: float
    aperture: bool = False

    def reversed(self, extent: int) -> "_Line":
        return _Line(extent - self.offset, -self.slope, self.aperture)


def _fit(
    x: Vector, y: Vector, total: int, support: float = MIN_SUPPORT
) -> _Line | None:
    """Deterministic robust line, with a final fit over individual inliers.

    The inliers cover `support` of the edge and span a quarter more.
    """
    if len(x) < max(16, support * total):
        return None
    # Subsample uniformly for the median pairwise slope. A dark shadow or
    # a bright scratch may hide part of an otherwise well-defined edge.
    selection = np.linspace(0, len(x) - 1, min(49, len(x)), dtype=int)
    i, j = np.triu_indices(len(selection), k=1)
    left, right = selection[i], selection[j]
    slope = float(np.median((y[right] - y[left]) / (x[right] - x[left])))
    offset = float(np.median(y - slope * x))
    mask = np.abs(y - (offset + slope * x)) < 1.5
    span = min(0.7, 1.25 * support + 0.0125)
    if mask.sum() < support * total or np.ptp(x[mask]) < span * total:
        return None
    xs, ys = x[mask], y[mask]
    centred = xs - xs.mean()
    slope = float(centred @ (ys - ys.mean()) / (centred @ centred))
    if abs(slope) > MAX_SLOPE:
        return None
    return _Line(float(np.mean(ys - slope * xs)), slope)


def _soft_edge(
    strip: FloatImage,
    mask: Mask,
    start: int,
    lo: int,
    at: int,
    reach: int,
    base: float,
    support: float,
) -> _Line | None:
    """A shaded picture edge can rise by less than the grain in one pixel.

    Pool short sections *along* the edge and measure across four rows.
    Require clear film before the rise, then the same long straight line
    as for an ordinary edge. A dark patch alone supplies neither.
    """
    total = strip.shape[1]
    avg = cv2.blur(strip, (max(3, total // 40 | 1), 1))
    clear = (np.abs(avg - base) < 0.09) & mask
    before = cv2.boxFilter(
        clear.astype(np.float32),
        -1,
        (1, 5),
        anchor=(0, 4),
        borderType=cv2.BORDER_CONSTANT,
    )
    rise = avg[4:] - avg[:-4]
    valid = mask[:-4] & mask[4:] & (before[:-4] >= 0.6) & (rise > 0.013)
    distance = np.arange(len(rise)) + lo + 2 - at
    weight = 1 / (1 + (distance / max(3, reach * 0.2)) ** 2)
    scores = np.where(valid, rise * weight[:, None], 0)
    peak = np.argmax(scores, axis=0)
    column = np.flatnonzero(valid.any(axis=0))
    return _fit(
        column.astype(np.float64) + start + 0.5,
        peak[column].astype(np.float64) + lo + 2,
        total,
        support,
    )


def _aperture(
    strip: FloatImage,
    mask: Mask,
    start: int,
    lo: int,
    at: int,
    base: float,
    support: float,
) -> _Line | None:
    """Bound the picture where the opaque holder overlaps the film frame.

    Unlike a film edge, this is a rise in transmission from outside the
    mask. Estimate 10, 50 and 90 percent of the local step before fitting
    the line. Leave space for the actual blur width. If clear film lies
    between the aperture and the picture, this is not a picture edge.
    """
    total = strip.shape[1]
    smooth = cv2.blur(strip, (max(3, total // 100 | 1), 1))
    rows = np.arange(1, len(strip))
    distance = abs(rows + lo - at)
    # Both sides must be available to establish the local transmission.
    possible = (rows >= 3) & (rows + 9 < len(strip)) & (distance <= 12)
    # A soft edge reaches the holder's density a few lines further out.
    outside = cv2.dilate(smooth, np.ones((4, 1), np.uint8), anchor=(0, 3))
    entry = mask[1:] & ~mask[:-1] & (outside[:-1] > base + 1.45)
    entry &= possible[:, None]
    columns = np.flatnonzero(entry.any(axis=0))
    if len(columns) < support * total:
        return None
    centre = np.argmax(entry[:, columns] * (13 - distance[:, None]), axis=0) + 1
    sample = smooth[centre + np.arange(-3, 10)[:, None], columns]
    transmission = np.power(10.0, base - sample)
    high = transmission.max(axis=0)
    low = np.median(transmission[:3], axis=0)
    valid = (high < 0.8) & (high > 2 * low)
    if valid.sum() < support * total:
        return None
    profile = (transmission[:, valid] - low[valid]) / (high[valid] - low[valid])
    first, mid, last = ((profile > level).argmax(axis=0) for level in (0.1, 0.5, 0.9))
    edge = lo + centre[valid] - 3 + mid
    guard = 0.65 * float(np.median(last - first))
    return _fit(
        columns[valid].astype(np.float64) + start + 0.5,
        edge.astype(np.float64) + guard,
        total,
        support,
    )


def _edge(
    lum: FloatImage,
    film: Mask,
    along: tuple[int, int],
    at: int,
    reach: int,
    base: float,
    support: float = MIN_SUPPORT,
) -> _Line | None:
    """View one side from outside in. Look for a step from clear film to image."""
    start, end = along
    skip = round(0.06 * (end - start))
    start, end = start + skip, end - skip
    lo, hi = max(0, at - reach), min(len(lum), at + reach)
    if hi - lo < 5 or end - start < 16:
        return None
    strip = lum[lo:hi, start:end]
    mask = film[lo:hi, start:end]
    # An increase in density must start on clear film. The holder is
    # excluded on both sides of the step, as is distant picture structure.
    clear = (np.abs(strip - base) < 0.10) & mask
    depth = min(9, max(3, round(reach * 0.36)))
    before = cv2.boxFilter(
        clear.astype(np.float32),
        -1,
        (1, depth),
        anchor=(0, depth - 1),
        borderType=cv2.BORDER_CONSTANT,
    )
    delta = np.diff(strip, axis=0)
    valid = mask[:-1] & mask[1:] & (before[:-1] > 0)
    # A thin, clear feature *inside* the image can have a stronger
    # gradient than the frame itself. Prefer local peaks near the
    # initial edge. Do not bias the subpixel fit of a peak we select.
    scores = np.where(valid, delta, 0.0)
    local = np.zeros_like(valid)
    local[1:-1] = (scores[1:-1] >= scores[:-2]) & (scores[1:-1] >= scores[2:])
    distance = np.arange(len(delta), dtype=np.float32) + lo + 1 - at
    weight = 1.0 / (1.0 + (distance / max(3.0, reach * 0.35)) ** 2)
    # A stretch of clear film before the peak supports the exterior
    # edge over a thin clear line directly inside the image.
    merit = scores * weight[:, None] * (0.25 + 0.75 * before[:-1])
    peak = np.argmax(np.where(local & (scores > 0.03), merit, 0), axis=0)
    column = np.arange(len(peak))
    good = (scores[peak, column] > 0.03) & (peak > 0) & (peak < len(delta) - 1)
    peak, column = peak[good], column[good]
    # Parabolic subpixel refinement of the gradient maximum.
    a, b, c = (delta[peak + k, column].astype(np.float64) for k in (-1, 0, 1))
    correction = np.clip(0.5 * (c - a) / np.maximum(2 * b - a - c, 1e-6), -0.5, 0.5)
    line = _fit(
        column.astype(np.float64) + start + 0.5,
        peak + lo + 1 + correction,
        end - start,
        support,
    )
    if line is None:
        line = _soft_edge(strip, mask, start, lo, at, reach, base, support)
    if line is not None:
        return line
    opening = _aperture(strip, mask, start, lo, at, base, support)
    return replace(opening, aperture=True) if opening is not None else None


def _intersection(vertical: _Line, horizontal: _Line) -> Point:
    x = (vertical.offset + vertical.slope * horizontal.offset) / (
        1 - vertical.slope * horizontal.slope
    )
    return x, horizontal.offset + horizontal.slope * x


def _fits_format(
    edges: tuple[_Line | None, ...],
    extent: tuple[int, int],
    centre: Point,
    size: tuple[float, float],
) -> bool:
    """True if four edges, each seen from outside, enclose the format of `size`."""
    sides = []
    for axis in (0, 1):
        near, far = edges[axis], edges[axis + 2]
        if near is None or far is None:
            return False
        along = centre[1 - axis]
        sides.append(
            extent[axis] - near.offset - far.offset - (near.slope + far.slope) * along
        )
    return abs(sides[0] / sides[1] * size[1] / size[0] - 1) < FORMAT_MATCH


def _safe_trim(
    boundary: Quadrilateral, frame: FrameGeometry
) -> tuple[float, float, float, float] | None:
    """Largest axis-aligned rectangle inside a convex quadrilateral.

    Each edge bounds a linear expression of centre x, centre y and scale:
    use the corner farthest towards that edge. The optimum touches at
    least three constraints. Try all four triples, including asymmetric
    crops, then centre between tied optima.
    """
    corners = np.asarray(boundary, np.float64)
    vectors = np.roll(corners, -1, axis=0) - corners
    normals = np.column_stack((vectors[:, 1], -vectors[:, 0]))
    normals /= np.linalg.norm(normals, axis=1, keepdims=True)
    half = np.array(frame.size) * 0.5
    system = np.column_stack((normals, np.abs(normals) @ half))
    limits = (normals * corners).sum(axis=1) - MARGIN
    proposals = []
    for group in combinations(range(4), 3):
        indices = list(group)
        try:
            solution = np.linalg.solve(system[indices], limits[indices])
        except np.linalg.LinAlgError:
            continue
        if np.all(system @ solution <= limits + 1e-7):
            proposals.append(solution)
    if not proposals:
        return None
    best = max(s[2] for s in proposals)
    if not 0.85 <= best <= 1.08:
        return None
    # When an aspect constraint leaves room to slide, subpixel fitting
    # noise can favour one end. Average feasible near-ties (a convex set)
    # instead of losing an entire strip at the other end to save < 1/4 px.
    tie = 0.25 / max(frame.size)
    options = np.array([s for s in proposals if best - s[2] < tie])
    cx, cy, scale = options.mean(axis=0)
    if frame.missing_edges and len(options) > 1:
        # Keep the first pass's opposite anchor. Sliding to the centre
        # would give away actual picture area to retain a fogged edge.
        missing = SIDES.index(frame.missing_edges[0])
        axis = missing % 2
        extent = half[axis] if missing < 2 else -half[axis]
        anchors = options[:, axis] + extent * options[:, 2]
        target = frame.center[axis] + extent
        span = np.ptp(anchors)
        if span > 1e-6:
            weight = np.clip((target - anchors.min()) / span, 0, 1)
            cx, cy, scale = (1 - weight) * options[anchors.argmin()] + weight * options[
                anchors.argmax()
            ]
    dx, dy = (np.array([cx, cy]) - frame.center) / frame.size
    margin = (1 - scale) / 2
    return (
        float(margin + dx),
        float(margin + dy),
        float(margin - dx),
        float(margin - dy),
    )


def _bounded_transform(frame: FrameGeometry) -> bool:
    """Reject projective poles or strong magnification outside the frame."""
    h, w = frame.source_shape
    matrix = frame.alignment((h, w))
    corners = np.array([[(0, 0), (w, 0), (w, h), (0, h)]], np.float64)
    depth = corners[0] @ matrix[2, :2] + matrix[2, 2]
    if not np.all((depth > 0.65) & (depth < 1.5)):
        return False
    mapped = cv2.perspectiveTransform(corners, matrix)[0]
    return bool(np.all(np.abs(mapped - corners[0]) < 0.24 * np.array([w, h])))


def refine(
    lum: FloatImage, film: Mask, frame: FrameGeometry, base: float, *, correct: bool
) -> FrameGeometry:
    """Fit in the deskewed preview. Project only if four edges agree."""
    if frame.given:
        return frame
    frame = replace(
        frame, boundary=None, trim=None, perspective=False, missing_edges=()
    )
    if not frame.confident:
        return replace(frame, missing_edges=SIDES)
    h, w = film.shape
    rect = frame.crop_rect((h, w), inset=0)
    reach = max(5, round(EDGE_SEARCH * min(rect.width, rect.height)))
    horizontal = (rect.left, rect.right)
    vertical = (rect.top, rect.bottom)
    views = (
        (lum.T, film.T, vertical, rect.left),
        (lum, film, horizontal, rect.top),
        (lum.T[::-1], film.T[::-1], vertical, w - rect.right),
        (lum[::-1], film[::-1], horizontal, h - rect.bottom),
    )
    edges = tuple(
        _edge(lines, mask, along, at, reach, base) for lines, mask, along, at in views
    )
    in_part = None in edges
    if in_part:
        # Deep shadow is as clear as the film beside it and hides parts of
        # an edge. What still shows counts if all four together have the
        # proportions of the format: a line in the picture has not.
        parts = tuple(
            edge or _edge(lines, mask, along, at, reach, base, PART_SUPPORT)
            for edge, (lines, mask, along, at) in zip(edges, views, strict=True)
        )
        if _fits_format(parts, (w, h), frame.center, frame.size):
            edges = parts
    left, top, right, bottom = edges
    missing = tuple(s for s, e in zip(SIDES, edges, strict=True) if e is None)
    if len(missing) > 2:
        return replace(frame, missing_edges=missing)
    # Unresolved sides must not discard the known limits.
    # Retain the first estimate there and report it for review.
    frame = replace(frame, missing_edges=missing)
    left = left or _Line(rect.left, 0)
    top = top or _Line(rect.top, 0)
    right = right.reversed(w) if right else _Line(rect.right, 0)
    bottom = bottom.reversed(h) if bottom else _Line(rect.bottom, 0)
    quad = (
        _intersection(left, top),
        _intersection(right, top),
        _intersection(right, bottom),
        _intersection(left, bottom),
    )
    if any(not (0 <= x <= w and 0 <= y <= h) for x, y in quad):
        return replace(frame, missing_edges=SIDES)
    trim = _safe_trim(quad, frame)
    if trim is None:
        return replace(frame, missing_edges=SIDES)
    measured = replace(frame, boundary=quad, trim=trim)
    # A holder can be in a different plane from the film. Only four
    # directly observed film edges determine the perspective transform.
    if in_part or any(e.aperture for e in edges if e is not None):
        return measured
    convergence = max(
        abs(left.slope - right.slope) * rect.height,
        abs(top.slope - bottom.slope) * rect.width,
    )
    if not correct or convergence < max(1.5, 0.002 * max(rect.height, rect.width)):
        return measured
    candidate = replace(
        measured, perspective=True, trim=(MARGIN / min(frame.size),) * 4
    )
    if not _bounded_transform(candidate):
        return replace(measured, missing_edges=SIDES)
    return candidate


def _corner_limits(
    values: FloatImage, base: float, holder: float
) -> npt.NDArray[np.int32]:
    """Horizontal clearance for each possible vertical trim of a rounded corner."""
    n = len(values)
    empty = np.zeros(n + 1, np.int32)
    # Defocus mixes light, not density. Estimate the local transmission
    # on the two straight edges and inside the image. A curved aperture
    # approaches either clear film (1) or opaque holder (0) from here.
    t = np.power(10.0, base - values)
    half = n // 2
    reference = float(
        np.median(
            [
                np.median(t[:3, half:]),
                np.median(t[half:, :3]),
                np.median(t[half:, half:]),
            ]
        )
    )
    if t[0, 0] > reference:
        bad = t > reference + max(0.08, 0.30 * (1.0 - reference))
    else:
        bad = t < max(10.0**-holder, 0.70 * reference)
    if not bad[0, 0]:
        # A tiny holder tip can sit in front of brighter image detail.
        # Require transmission to rise along both edges and diagonally
        # before excluding the corner pixel and its rounding allowance.
        adjacent = min(t[0, 1], t[1, 0], t[1, 1], t[0, 2], t[2, 0])
        if t[0, 0] < 0.85 * adjacent:
            empty[:2] = 2
        return empty
    _, labels, stats, _ = cv2.connectedComponentsWithStats(bad.astype(np.uint8))
    _, _, width, height, area = stats[labels[0, 0]]
    # A broad fragment extends beyond the blur of a focussed edge.
    # Require evidence of either material at its tip. A patch of the
    # subject can have the same outline without approaching either.
    if 0.1 < t[0, 0] < 0.75:
        # A small blurred tip may only partly reach the reference. It
        # must nevertheless show a distinct transition into the picture.
        change = np.max(np.abs(t[:3, :3] - t[0, 0]))
        if min(width, height) >= 6 or change < 0.05:
            return empty
    # A border fragment starts on both edges and tapers into the corner.
    # Reject broad bands and flat shadows. A tiny remaining tip of a
    # rounded corner may cover only one or two pixels after the first cut.
    if max(width, height) >= n or (
        min(width, height) > 2 and area > 0.78 * width * height
    ):
        return empty
    fragment = labels == labels[0, 0]
    if fragment[0].sum() < 0.65 * width or fragment[:, 0].sum() < 0.65 * height:
        return empty
    last = (fragment * np.arange(1, n + 1, dtype=np.int32)).max(axis=1)
    # A one-pixel guard remains next to any measured obstruction.
    empty[1:] = np.maximum.accumulate(last[::-1])[::-1]
    empty[0] = empty[1]
    empty[empty > 0] += 1
    return empty


def clear_corners(
    lum: FloatImage, frame: FrameGeometry, base: float, holder: float
) -> FrameGeometry:
    """Keep the largest fixed-aspect crop clear of measured corner fragments."""
    if frame.boundary is None or frame.trim is None:
        return frame
    r = frame.crop_rect(lum.shape[:2])
    n = round(0.08 * min(r.width, r.height))
    if n < 5:
        return frame
    image = lum[r.slices()]
    tl, tr, bl, br = (
        _corner_limits(corner[:n, :n], base, holder)
        for corner in (image, image[:, ::-1], image[::-1], image[::-1, ::-1])
    )
    if not (tl[0] or tr[0] or bl[0] or br[0]):
        return frame
    # For every top/bottom pair, only the minimum side cuts can improve
    # the crop. Match both axes to the same retained share at the end.
    left = np.maximum(tl[:, None], bl)
    right = np.maximum(tr[:, None], br)
    width, height = frame.size
    rows = np.arange(n + 1)
    loss = np.maximum((left + right) / width, (rows[:, None] + rows) / height)
    top, bottom = np.unravel_index(np.argmin(loss), loss.shape)
    extra = (
        left[top, bottom] / width,
        top / height,
        right[top, bottom] / width,
        bottom / height,
    )
    x1, y1, x2, y2 = (
        current + add for current, add in zip(frame.trim, extra, strict=True)
    )
    return replace(frame, trim=same_proportions((x1, y1, x2, y2)))
