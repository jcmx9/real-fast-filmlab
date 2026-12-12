"""Roll context: what the frames of one film tell about each other.

Frames are grouped by the hue of their film base. Within a group the roll
repairs what a single frame cannot know: the film base of high-key frames,
the colour of the white point, the colour crossover, the frame size of
frames whose border could not be found, the format of a frame that came
out in another one than the clear majority of its roll, and the look.
"""

import logging
import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Literal

import numpy as np
import numpy.typing as npt

from real_fast_filmlab.core.analyzer import FrameAnalysis, look_stats_for
from real_fast_filmlab.core.converter import MIN_SPREAD, NO_CROSSOVER, Triple
from real_fast_filmlab.core.crossover import (
    ROLL_LIMIT,
    CrossoverSource,
    crossover_per_frame,
    frame_mids,
)
from real_fast_filmlab.core.geometry import FrameGeometry
from real_fast_filmlab.core.look import (
    BASE_CONTRAST,
    BASE_SATURATION,
    LookParams,
    LookStats,
    look_params,
)

log = logging.getLogger(__name__)

ROLL_MIN_FRAMES = 3  # frames a roll value (white colour, frame size) needs
SIZE_TOLERANCE = 0.03  # frames this close to the roll's size are left alone
# Format of the roll: the format of at least this share of a group's
# confident frames; the smallest case is 3 of 4. Set, not measured: the real
# rolls at hand are all of one format.
FORMAT_MAJORITY = 0.75
# Same format, size further off than this: named. Measured on real rolls,
# sides against the median of the folder: within 0.1 % and 0.8 % for two
# rolls of one session each, -4.4 ... +0.7 % for a folder of several
# sessions. The smallest step between two formats is 8.9 % (6x7 to 6x4.5).
SIZE_NOTE_TOLERANCE = 0.06
# Scan exposure, judged by the brightest channel of the film base
BASE_TOO_DARK = 0.125  # of the sensor range: three stops of headroom unused
KEYSTONE_TOLERANCE = 0.4  # degrees between opposite frame edges, batch median
BASE_CLIPPED = 0.98  # film base at the sensor's limit

type ExposureFinding = Literal["under", "over"]
# what the roll found about a frame's crop (see review_frames)
type FrameFinding = Literal[
    "", "roll size", "roll format", "format unsure", "size differs"
]
type _Kind = tuple[str, bool]  # format and orientation (True: landscape or square)


@dataclass(frozen=True)
class RollSettings:
    """Thresholds for grouping, high-key fallback, white colour, crossover, look."""

    hue_tol: float = 0.06
    highkey_delta: float = 0.10
    uniform_ratio: float = 2.0
    crossover_limit: float = 0.10
    crossover_roll_limit: float = ROLL_LIMIT
    white_limit: float = 0.10
    contrast: float = BASE_CONTRAST
    saturation: float = BASE_SATURATION


@dataclass(frozen=True)
class RollDecision:
    """Film base, white point, colour/bw, look, crossover and frame actually used.

    `d_white_used` and `geometry` are None where the frame's own measurement
    stands (analysis.d_white, analysis.geometry).
    """

    d_min_used: Triple
    fallback_applied: bool
    group_id: int
    is_bw: bool
    look: LookParams
    crossover: Triple = NO_CROSSOVER
    crossover_source: CrossoverSource = "none"
    d_white_used: Triple | None = None
    geometry: FrameGeometry | None = None


@dataclass(frozen=True)
class FrameReview:
    """What the roll says about the crop of one frame.

    `geometry` replaces the frame's own (None: the own one stands).
    `finding`: "roll size" - the roll's frame size was put around a cut or an
    uncertain frame; "roll format" - the frame had another format than the
    roll and the roll's was found in the picture; "format unsure" - it had
    another format and the roll's was not found: the own crop is kept but no
    longer counts as confident; "size differs" - the roll's format, but
    clearly another size (kept, confident). `own_format` and `roll_format`
    name the frame's own format ("free": none) and the one it was compared
    to, where the roll changed the frame or its confidence.
    """

    geometry: FrameGeometry | None = None
    finding: FrameFinding = ""
    own_format: str = ""
    roll_format: str = ""


def group_by_signature(
    signatures: Sequence[tuple[float, float]], hue_tol: float
) -> list[int]:
    """Single-linkage grouping; ids follow the order of first appearance."""
    parent = list(range(len(signatures)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, a in enumerate(signatures):
        for j in range(i + 1, len(signatures)):
            b = signatures[j]
            if math.hypot(a[0] - b[0], a[1] - b[1]) < hue_tol:
                parent[find(i)] = find(j)
    labels: dict[int, int] = {}
    return [labels.setdefault(find(i), len(labels)) for i in range(len(signatures))]


def roll_frames(
    analyses: Sequence[FrameAnalysis], settings: RollSettings
) -> list[FrameGeometry | None]:
    """The frame per frame where the roll replaces the frame's own.

    None where the frame's own stands: the geometries of `review_frames`.
    """
    return [review.geometry for review in review_frames(analyses, settings)]


def review_frames(
    analyses: Sequence[FrameAnalysis], settings: RollSettings
) -> list[FrameReview]:
    """What the roll says about each frame's crop (see _review_group).

    Call it with the analyses of the frames' own detection. A frame that
    gets another geometry has to be measured again in it before `decide`:
    white point, colour/BW, crossover and look belong to the final crop.
    """
    groups = group_by_signature([a.signature for a in analyses], settings.hue_tol)
    return _review(analyses, groups)


def decide(
    analyses: Sequence[FrameAnalysis],
    settings: RollSettings,
    frames: Sequence[FrameGeometry | None] | None = None,
) -> list[RollDecision]:
    """Choose film base, white point, crossover, frame and look per frame.

    `frames` are the frames `roll_frames` gave for analyses that were
    measured again since (their own frame then is the roll's already);
    without it they are determined here.

    Film base: a high-key frame borrows the roll baseline. White point: its
    level stays the frame's own, its colour (the ratio of the channels)
    leans on the roll. Crossover: measured per colour frame with the film
    base and white point finally used, combined with the roll's value.
    Frame: a frame whose border was not found, or that came out smaller or
    in another format than the clear majority of the roll's frames, gets the
    roll's frame, or loses its confidence (see _review_group).
    Look: the base look plus a top-up from the median statistics of its
    group (high-key frames left out while others exist); the statistics are
    those of the crossover-corrected preview.
    """
    groups = group_by_signature([a.signature for a in analyses], settings.hue_tol)
    members = [
        [m for m, g in zip(analyses, groups, strict=True) if g == group]
        for group in groups
    ]
    baselines = [
        _high_key_baseline(analysis, group_members, settings)
        for analysis, group_members in zip(analyses, members, strict=True)
    ]
    d_min_used = [
        analysis.d_min if baseline is None else baseline
        for analysis, baseline in zip(analyses, baselines, strict=True)
    ]
    is_bw = [analysis.is_bw for analysis in analyses]  # given with the scans
    d_white_used = _roll_white(analyses, d_min_used, groups, is_bw, settings)
    # BW frames are not measured; a roll group is all BW or all colour
    # and a roll value needs three measured frames, so BW frames get none.
    mids = [
        None if bw else frame_mids(a.density_sample, d_min, d_white or a.d_white)
        for a, d_min, d_white, bw in zip(
            analyses, d_min_used, d_white_used, is_bw, strict=True
        )
    ]
    crossover = crossover_per_frame(
        mids, groups, settings.crossover_limit, settings.crossover_roll_limit
    )
    stats = [
        look_stats_for(analysis, k)
        for analysis, (k, _) in zip(analyses, crossover, strict=True)
    ]
    geometries = (
        [review.geometry for review in _review(analyses, groups)]
        if frames is None
        else frames
    )
    decisions: list[RollDecision] = []
    for index, group in enumerate(groups):
        regular = [
            st
            for st, g, b in zip(stats, groups, baselines, strict=True)
            if g == group and b is None
        ]
        everyone = [st for st, g in zip(stats, groups, strict=True) if g == group]
        look = look_params(
            stats[index],
            is_bw[index],
            _group_tone(regular or everyone),
            base_contrast=settings.contrast,
            base_saturation=settings.saturation,
        )
        k, source = crossover[index]
        decisions.append(
            RollDecision(
                d_min_used[index],
                baselines[index] is not None,
                group,
                is_bw[index],
                look,
                crossover=k,
                crossover_source=source,
                d_white_used=d_white_used[index],
                geometry=geometries[index],
            )
        )
    return decisions


def exposure_findings(
    analyses: Sequence[FrameAnalysis], decisions: Sequence[RollDecision]
) -> list[ExposureFinding]:
    """How the scans were exposed, judged by the film base of each roll group.

    The film base is the brightest part of a negative. "under": in some
    group its brightest channel sits (median over the frames) below
    BASE_TOO_DARK of the sensor range, so the picture uses only the noisy
    lower end. "over": it reaches BASE_CLIPPED, so the base (and with it
    the colour) cannot be measured. A frame whose crop came with the file
    is left out: its clearest part is picture, not necessarily film base.
    """
    per_group: dict[int, list[float]] = {}
    for analysis, decision in zip(analyses, decisions, strict=True):
        if analysis.geometry.given:
            continue
        per_group.setdefault(decision.group_id, []).append(10.0 ** -min(analysis.d_min))
    medians = [float(np.median(values)) for values in per_group.values()]
    findings: list[ExposureFinding] = []
    if any(value < BASE_TOO_DARK for value in medians):
        findings.append("under")
    if any(value >= BASE_CLIPPED for value in medians):
        findings.append("over")
    return findings


def keystone_finding(analyses: Sequence[FrameAnalysis]) -> float | None:
    """Degrees by which opposite frame edges are not parallel, or None.

    The camera of a scanning setup stays where it is, so a tilt against the
    film shows in every frame the same way. The median over the frames of
    the angle between top and bottom edge, and between left and right edge
    (at least ROLL_MIN_FRAMES measured frames each), is therefore reliable
    where a single frame is not. Returns the larger of the two medians (as
    a magnitude) if it exceeds KEYSTONE_TOLERANCE.
    """
    worst = 0.0
    for pair in (0, 1):
        values = [
            skew
            for analysis in analyses
            if (skew := analysis.geometry.edge_skew[pair]) is not None
        ]
        if len(values) >= ROLL_MIN_FRAMES:
            worst = max(worst, abs(float(np.median(values))))
    return worst if worst > KEYSTONE_TOLERANCE else None


def _group_tone(stats: Sequence[LookStats]) -> LookStats:
    """Median spread and chroma over the members (a singleton: its own)."""
    values = np.array([(st.spread, st.chroma) for st in stats])
    spread, chroma = (float(v) for v in np.median(values, axis=0))
    return LookStats(spread=spread, chroma=chroma)


def _comparable_base(member: FrameAnalysis, exposures_known: bool) -> np.ndarray:
    """Film base density on a scale shared by scans of different exposure.

    A scan exposed longer measures every density lower by the logarithm of
    the factor; adding the scan exposure takes that out. Without exposure
    data for all frames the measured values are compared as they are.
    """
    base = np.array(member.d_min, np.float64)
    if exposures_known and member.exposure is not None:
        base += member.exposure
    return base


def _high_key_baseline(
    analysis: FrameAnalysis,
    members: Sequence[FrameAnalysis],
    settings: RollSettings,
) -> Triple | None:
    if len(members) < 2:
        return None
    known = all(m.exposure is not None for m in members)
    d_mins = np.array([_comparable_base(m, known) for m in members])
    baseline = np.quantile(d_mins, 0.25, axis=0)
    excess = _comparable_base(analysis, known) - baseline
    lifted = float(excess.min()) > settings.highkey_delta
    uniform = float(excess.max()) <= settings.uniform_ratio * float(excess.min())
    median_sig = np.median(np.array([m.signature for m in members]), axis=0)
    hue_ok = (
        math.hypot(
            analysis.signature[0] - float(median_sig[0]),
            analysis.signature[1] - float(median_sig[1]),
        )
        < settings.hue_tol
    )
    if lifted and uniform and hue_ok:
        # back to this scan's own density scale
        shift = analysis.exposure if known and analysis.exposure is not None else 0.0
        own = baseline - shift
        return (float(own[0]), float(own[1]), float(own[2]))
    return None


def _white_ratio(d_min: Triple, d_white: Triple) -> tuple[np.ndarray, float]:
    """Channel ratio (mean 1) and level of the spread from base to white."""
    spread = np.maximum(
        np.asarray(d_white, np.float64) - np.asarray(d_min, np.float64), MIN_SPREAD
    )
    level = float(spread.mean())
    return spread / level, level


def _roll_white(
    analyses: Sequence[FrameAnalysis],
    d_min_used: Sequence[Triple],
    groups: Sequence[int],
    is_bw: Sequence[bool],
    settings: RollSettings,
) -> list[Triple | None]:
    """White point per frame with the colour of the roll, None = the frame's own.

    The white point of a frame is the density of its brightest part, per
    channel. Its level (mean over the channels) belongs to the frame; the
    ratio of the channels is a property of the film, unless the brightest
    part of the picture is coloured (blue sky, a lamp): then the frame's own
    ratio would turn that colour into white. With at least ROLL_MIN_FRAMES
    colour frames in the group the ratio is the roll's median times half of
    the frame's own deviation from it, limited to +-white_limit. BW frames,
    small groups and white_limit 0 keep the frame's own white point.
    """
    result: list[Triple | None] = [None] * len(analyses)
    if settings.white_limit <= 0.0:
        return result
    ratios = [
        _white_ratio(d_min, a.d_white)
        for a, d_min in zip(analyses, d_min_used, strict=True)
    ]
    for group in set(groups):
        indices = [i for i, g in enumerate(groups) if g == group and not is_bw[i]]
        if len(indices) < ROLL_MIN_FRAMES:
            continue
        roll = np.median(np.array([ratios[i][0] for i in indices]), axis=0)
        roll /= roll.mean()
        for i in indices:
            own, level = ratios[i]
            deviation = np.clip(
                np.sqrt(own / roll),
                1.0 - settings.white_limit,
                1.0 + settings.white_limit,
            )
            ratio = roll * deviation
            ratio /= ratio.mean()
            white = np.asarray(d_min_used[i], np.float64) + level * ratio
            result[i] = (float(white[0]), float(white[1]), float(white[2]))
    return result


def _relative_size(geometry: FrameGeometry) -> tuple[float, float]:
    """Frame size as a fraction of the preview width (previews may differ)."""
    width = float(geometry.source_shape[1])
    return geometry.size[0] / width, geometry.size[1] / width


def _kind(geometry: FrameGeometry) -> _Kind:
    return geometry.aspect, geometry.size[0] >= geometry.size[1]


def _format_sizes(
    geometries: Sequence[FrameGeometry],
) -> dict[_Kind, npt.NDArray[np.float64]]:
    """Relative frame size per format the group's frames agree on.

    A format (with its orientation) has a size if ROLL_MIN_FRAMES confident
    frames of it lie within SIZE_TOLERANCE of their median: the median of
    those. Formats in the order of their first frame.
    """
    confident = [g for g in geometries if g.confident]
    result: dict[_Kind, npt.NDArray[np.float64]] = {}
    for kind in dict.fromkeys(_kind(g) for g in confident):
        sizes = np.array([_relative_size(g) for g in confident if _kind(g) == kind])
        if len(sizes) < ROLL_MIN_FRAMES:
            continue
        median = np.median(sizes, axis=0)
        close = np.all(np.abs(sizes / median - 1.0) <= SIZE_TOLERANCE, axis=1)
        if int(close.sum()) >= ROLL_MIN_FRAMES:
            result[kind] = np.median(sizes[close], axis=0)
    return result


def _majority_format(
    geometries: Sequence[FrameGeometry], sizes: dict[_Kind, npt.NDArray[np.float64]]
) -> _Kind | None:
    """The roll's format: one with a size that at least FORMAT_MAJORITY of the
    group's confident frames have. None without one (a mixed roll, a tie, a
    roll of two or three frames)."""
    kinds = [_kind(g) for g in geometries if g.confident]
    for kind in sizes:
        if kinds.count(kind) >= FORMAT_MAJORITY * len(kinds):
            return kind
    return None


def _review(
    analyses: Sequence[FrameAnalysis], groups: Sequence[int]
) -> list[FrameReview]:
    result = [FrameReview()] * len(analyses)
    for group in sorted(set(groups)):
        indices = [i for i, g in enumerate(groups) if g == group]
        reviews = _review_group([analyses[i].geometry for i in indices])
        for i, review in zip(indices, reviews, strict=True):
            result[i] = review
            if review.geometry is not None:
                log.info("frame %d: %s", i, review.geometry.reason.split("; ")[-1])
    return result


def _review_group(geometries: Sequence[FrameGeometry]) -> list[FrameReview]:
    """The crop of each frame of one roll group, seen against the others.

    All frames of a roll have the same size and format, unless the roll is
    mixed (a camera with a format mask, two cameras with the same film). A
    dark picture edge (night sky, a black wall) looks like unexposed film,
    so a single frame may be cut there, snap to a smaller format or find no
    border at all; a gap that was not seen takes the neighbouring frame in,
    and the frame snaps to a wider format.

    A format (with its orientation) has a size if ROLL_MIN_FRAMES confident
    frames of it agree within SIZE_TOLERANCE (their median). It is the
    roll's format if at least FORMAT_MAJORITY of the group's confident
    frames have it; a group without such a format (a mixed roll, a tie, two
    or three frames) has none, and nothing below that needs it happens.

    - A confident frame of a format with a size is compared to that size
      only, whatever the majority (a second format of a mixed roll is left
      alone). Smaller by more than SIZE_TOLERANCE in one direction and
      larger in none: it was cut, the format's frame is put around it
      ("roll size"). Otherwise it stays; further than SIZE_NOTE_TOLERANCE
      from the size it is named ("size differs").
    - A confident frame of a format without a size, in a group with a
      roll's format, is an outlier. Smaller in one direction and larger in
      none: the roll's frame is put around it ("roll size"); this only adds
      picture. Otherwise the roll's frame would cut picture away, so it must
      show itself (FrameGeometry.fitted_format): then it is used ("roll
      format"). A frame that cannot be placed either way keeps its own crop
      but is no longer confident ("format unsure").
    - A frame that is not confident (the full film area was kept) gets the
      roll's frame if that lies on clear edges at both ends in both
      directions ("roll size").
    Frames are placed by their own edges (FrameGeometry.fitted).

    A crop that came with the file (FrameGeometry.given) is somebody's
    choice of a picture, not a measured frame: it has no vote on the roll's
    format and sizes, and the roll never changes it.
    """
    measured = [g for g in geometries if not g.given]
    sizes = _format_sizes(measured)
    majority = _majority_format(measured, sizes)
    return [
        FrameReview() if own.given else _review_frame(own, sizes, majority)
        for own in geometries
    ]


def _review_frame(
    own: FrameGeometry,
    sizes: dict[_Kind, npt.NDArray[np.float64]],
    majority: _Kind | None,
) -> FrameReview:
    same = own.confident and _kind(own) in sizes
    reference = _kind(own) if same else majority
    if reference is None:
        return FrameReview()
    aspect, roll_size = reference[0], sizes[reference]
    relative = np.array(_relative_size(own))
    width = float(own.source_shape[1])
    size = (float(roll_size[0]) * width, float(roll_size[1]) * width)
    finding: FrameFinding = "roll size"
    if own.confident:
        larger = bool(np.any(relative > roll_size * (1.0 + SIZE_TOLERANCE)))
        smaller = bool(np.any(relative < roll_size * (1.0 - SIZE_TOLERANCE)))
        cut = smaller and not larger
        fitted = None
        if cut:
            fitted = own.fitted(size, aspect, need_edges=False)
        elif not same:
            fitted = own.fitted_format(size, aspect, SIZE_TOLERANCE)
            finding = "roll format"
        if fitted is None and same:
            off = bool(np.any(np.abs(relative / roll_size - 1.0) > SIZE_NOTE_TOLERANCE))
            return FrameReview(finding="size differs" if off else "")
        if fitted is None:
            note = (
                f"format ({own.aspect}) is not the roll's ({aspect}) and the "
                "roll's frame was not found in the picture: crop uncertain"
            )
            unsure = replace(
                own, confident=False, reason="; ".join(filter(None, [own.reason, note]))
            )
            return FrameReview(unsure, "format unsure", own.aspect, aspect)
    else:
        fitted = own.fitted(size, aspect, need_edges=True)
        if fitted is None:
            return FrameReview()
    if finding == "roll format":
        note = (
            f"format of the roll ({aspect}) found in the picture and used "
            f"instead of the frame's own ({own.aspect})"
        )
    else:
        note = (
            f"frame size of the roll ({aspect}) used instead of the frame's "
            f"own ({own.aspect if own.confident else 'no format'})"
        )
    fitted = replace(fitted, reason="; ".join(filter(None, [own.reason, note])))
    return FrameReview(fitted, finding, own.aspect, aspect)
