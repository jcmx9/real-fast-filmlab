"""Roll context: what the frames of one film tell about each other.

Match frames by their film base and scan setup. The group supplies
references for high-key frames, white colour, exposure, crossover, frame
dimensions and contrast or saturation. Several scans of one negative count
as one frame wherever frames have to confirm each other.
"""

import logging
import math
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Literal

import numpy as np
import numpy.typing as npt

from real_fast_filmlab.core.analyzer import FrameAnalysis, look_stats_for
from real_fast_filmlab.core.converter import (
    MIN_SPREAD,
    NO_CROSSOVER,
    Triple,
)
from real_fast_filmlab.core.crossover import (
    ROLL_LIMIT,
    CrossoverSource,
    crossover_per_frame,
    frame_mids,
)
from real_fast_filmlab.core.exposure import compensation_ev
from real_fast_filmlab.core.geometry import FrameGeometry
from real_fast_filmlab.core.look import (
    BASE_CONTRAST,
    BASE_SATURATION,
    LookParams,
    LookStats,
    look_params,
)
from real_fast_filmlab.core.negatives import per_negative, same_negatives
from real_fast_filmlab.core.white_check import WHITE_CHECK, Factors, check_white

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
BASE_LEVEL_TOLERANCE = 0.10  # density, after scan exposure normalisation
BASE_TOO_DARK = 0.125  # of the sensor range: three stops of headroom unused
# A frame leaves a film that contradicts a neighbour closer than this share of
# the distance. Set, not measured: 0.5 means less than half as far away.
CLEARLY_CLOSER = 0.5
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
    white_check: float = WHITE_CHECK
    contrast: float = BASE_CONTRAST
    saturation: float = BASE_SATURATION


@dataclass(frozen=True)
class RollDecision:
    """Film base, white point, colour/bw, look, crossover and frame actually used.

    `d_white_used` and `geometry` are None where the frame's own measurement
    stands (analysis.d_white, analysis.geometry). `white_factors`: what the
    check against the neutral surfaces changed in the white point, or None.
    """

    d_min_used: Triple
    fallback_applied: bool
    group_id: int
    is_bw: bool
    look: LookParams
    crossover: Triple = NO_CROSSOVER
    crossover_source: CrossoverSource = "none"
    d_white_used: Triple | None = None
    white_factors: Factors | None = None
    geometry: FrameGeometry | None = None
    compensation_ev: float = 0.0
    shadow_lift: float = 0.0
    roll_contrast_ev: float = 0.0

    def frame_for(self, analysis: FrameAnalysis) -> FrameGeometry:
        """Use the verified boundaries measured in the roll's frame."""
        if self.geometry is None or self.geometry == analysis.geometry:
            return analysis.geometry
        return self.geometry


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
    group_id: int = field(default=0, compare=False)


def group_by_signature(
    signatures: Sequence[tuple[float, float]],
    hue_tol: float,
    *,
    scans: Sequence[FrameAnalysis] | None = None,
) -> list[int]:
    """Group frames that are all compatible with each other.

    The closest frames stay together (see _prefer_closest). Frames about
    halfway between two incompatible frames or films are developed on their
    own (see _settle). Measured film bases settle first; estimates can only
    join them, never break them up. Independent of input order.
    """
    if not signatures:
        return []
    hue = np.asarray(signatures, np.float64)
    distance = np.hypot(
        np.subtract.outer(hue[:, 0], hue[:, 0]), np.subtract.outer(hue[:, 1], hue[:, 1])
    )
    near = distance < hue_tol
    measured = np.zeros(len(hue), bool)
    if scans is not None:
        measured = np.array([a.base_measured for a in scans], bool)
        near &= _comparable(scans, distance, measured, hue_tol)
    np.fill_diagonal(near, False)
    single = np.zeros(len(hue), bool)
    if measured.any():
        both = np.logical_and.outer(measured, measured)
        edges = _prefer_closest(near & both, distance)
        single |= _settle(edges, distance, measured)
        near = np.where(both, edges, near)
        near[single] = False
        near[:, single] = False
        near = np.where(both, near, _prefer_closest(near, distance))
    else:
        near = _prefer_closest(near, distance)
    single |= _settle(near, distance, ~measured, single)
    groups: list[int] = []
    labels: dict[int, int] = {}
    for i in range(len(hue)):
        # after _settle a frame and its neighbours form a complete group
        others = np.flatnonzero(near[i] & ~single)
        first = i if single[i] or not len(others) else min(i, int(others[0]))
        groups.append(labels.setdefault(first, len(labels)))
    return groups


def _comparable(
    scans: Sequence[FrameAnalysis],
    distance: npt.NDArray[np.float64],
    measured: npt.NDArray[np.bool_],
    hue_tol: float,
) -> npt.NDArray[np.bool_]:
    """Pairs that film type, camera and base level allow."""
    cameras: dict[tuple[bool, bytes], int] = {}
    setups = []
    for a in scans:
        calibration = np.asarray(a.look_sample.xyz_to_cam, np.float64)
        key = (a.is_bw, calibration.round(5).tobytes())
        setups.append(cameras.setdefault(key, len(cameras)))
    usable = np.array(
        [not a.positive and np.isfinite(a.look_sample.xyz_to_cam).all() for a in scans]
    )
    allowed = np.equal.outer(setups, setups) & np.logical_and.outer(usable, usable)
    # Two real film edges allow a tighter test than estimates from motif
    # shadows. Correct for scanner exposure first.
    levels = np.array([np.mean(a.d_min) for a in scans])
    exposure = np.array(
        [a.exposure if a.exposure is not None else np.nan for a in scans]
    )
    shift = np.nan_to_num(np.subtract.outer(exposure, exposure), nan=0.0)
    level = np.abs(np.subtract.outer(levels, levels) + shift)
    tight = (distance < hue_tol / 2) & (level <= BASE_LEVEL_TOLERANCE)
    result: npt.NDArray[np.bool_] = allowed & (
        tight | ~np.logical_and.outer(measured, measured)
    )
    return result


def _prefer_closest(
    near: npt.NDArray[np.bool_], distance: npt.NDArray[np.float64]
) -> npt.NDArray[np.bool_]:
    """Drop matches that a clearly closer neighbour contradicts.

    Two films with similar bases can match in some of their frames. A frame
    then belongs to its closest neighbours, not to the larger group. How far
    two frames are apart is the largest step on the best way through matching
    frames between them: only a gap parts two films, the spread of one film
    has none. All pairs are judged on the same state, so the input order does
    not matter.
    """
    step = _steps(near, distance)
    dropped = np.zeros_like(near)
    for i, row in enumerate(near):
        others = np.flatnonzero(row)
        against = ~near[np.ix_(others, others)]
        np.fill_diagonal(against, False)
        if against.any():
            gap = step[i, others]
            closest = np.where(against, gap[:, None], np.inf).min(axis=0)
            dropped[i, others] = closest < CLEARLY_CLOSER * gap
    result: npt.NDArray[np.bool_] = near & ~(dropped | dropped.T)
    return result


def _steps(
    near: npt.NDArray[np.bool_], distance: npt.NDArray[np.float64]
) -> npt.NDArray[np.float64]:
    """Largest step on the best way through matching frames, for each pair."""
    step = np.where(near, distance, np.inf)
    np.fill_diagonal(step, 0.0)
    for via in range(len(step)):
        np.minimum(step, np.maximum.outer(step[:, via], step[via]), out=step)
    return step


def _settle(
    near: npt.NDArray[np.bool_],
    distance: npt.NDArray[np.float64],
    removable: npt.NDArray[np.bool_],
    single: npt.NDArray[np.bool_] | None = None,
) -> npt.NDArray[np.bool_]:
    """Frames to leave on their own until only complete groups remain.

    A conflict is a pair of frames that do not match each other but have a
    common neighbour. With a gap between them the neighbour is a bridge: the
    way across has a step clearly larger than the distances on either side.
    First, every bridge between two sides of at least ROLL_MIN_FRAMES frames
    each leaves. Then the frames with the largest share in the remaining
    conflicts leave: the outliers around a roll, the ends of an even spread,
    or the bridge between small groups. Equal frames leave together, so the
    order of the input does not matter. With equal shares the bridge goes.
    """
    size = len(near)
    out = np.zeros(size, bool) if single is None else single.copy()
    active = np.flatnonzero(~out & near.any(axis=0))
    links = near[np.ix_(active, active)].astype(np.float32)
    apart = distance[np.ix_(active, active)]
    free = removable[active]
    gone = np.zeros(len(active), bool)

    def leave(chosen: npt.NDArray[np.bool_]) -> None:
        links[chosen] = 0
        links[:, chosen] = 0
        gone[chosen] = True

    def conflicts() -> npt.NDArray[np.float32]:
        """Common neighbours of each pair that does not match itself."""
        shared: npt.NDArray[np.float32] = links @ links
        shared[links > 0] = 0
        np.fill_diagonal(shared, 0)
        return shared

    def across(frames: int) -> npt.NDArray[np.bool_]:
        """Conflicts over a gap; a side is judged by its closest `frames`."""
        step = _steps(links > 0, apart)
        close = np.sort(step, axis=1)[:, min(frames, len(step)) - 1]
        gap = np.maximum.outer(close, close) < CLEARLY_CLOSER * step
        result: npt.NDArray[np.bool_] = gap & (shared > 0)
        return result

    shared = conflicts()
    if shared.any():
        own = links.sum(axis=1)[:, None] + 1 - shared  # not matched by the other
        sides = np.minimum(own, own.T) >= ROLL_MIN_FRAMES
        films = (across(ROLL_MIN_FRAMES) & sides).astype(np.float32)
        between = ((links @ films) * links).any(axis=1)
        leave(between & free)
        shared = conflicts()
    while shared.any():
        ends = shared.sum(axis=1)
        gaps = across(2).astype(np.float32)
        middle = ((links @ gaps) * links).sum(axis=1) / 2
        share = np.where(free, ends + middle, 0)
        worst = share == share.max()
        if (middle[worst] > 0).any():
            worst &= middle > 0
        leave(worst)
        shared = conflicts()
    out[active[gone]] = True
    return out


def _groups(
    analyses: Sequence[FrameAnalysis], settings: RollSettings, negatives: Sequence[int]
) -> list[int]:
    """Film group per scan. A negative counts once, whatever its scans.

    One scan stands for each negative (one with a measured base if there is
    any); the others share its group if their film base allows it.
    """
    scans: dict[int, list[int]] = {}
    for index, negative in enumerate(negatives):
        scans.setdefault(negative, []).append(index)
    chosen: list[int] = []
    follows: dict[int, int] = {}
    for indices in scans.values():
        lead = min(
            indices,
            key=lambda i: (not analyses[i].base_measured, analyses[i].d_min),
        )
        chosen.append(lead)
        for i in indices:
            pair = [analyses[lead], analyses[i]]
            if i == lead or len(set(_group_scans(pair, settings))) == 1:
                follows[i] = lead
            else:
                chosen.append(i)
                follows[i] = i
    chosen.sort()
    group = dict(
        zip(chosen, _group_scans([analyses[i] for i in chosen], settings), strict=True)
    )
    labels: dict[int, int] = {}
    return [
        labels.setdefault(group[follows[i]], len(labels)) for i in range(len(analyses))
    ]


def _group_scans(
    analyses: Sequence[FrameAnalysis], settings: RollSettings
) -> list[int]:
    return group_by_signature(
        [a.signature for a in analyses], settings.hue_tol, scans=analyses
    )


def review_frames(
    analyses: Sequence[FrameAnalysis],
    settings: RollSettings,
    *,
    negatives: Sequence[int] | None = None,
) -> list[FrameReview]:
    """What the roll says about each frame's crop (see _review_group).

    Call it with the analyses of the frames' own detection. A frame that
    gets another geometry has to be measured again in it before `decide`:
    white point, colour/BW, crossover and look belong to the final crop.
    `negatives`: the result of `same_negatives`, found here if omitted.
    """
    if negatives is None:
        negatives = same_negatives(analyses)
    return _review(analyses, _groups(analyses, settings, negatives), negatives)


def decide(
    analyses: Sequence[FrameAnalysis],
    settings: RollSettings,
    frames: Sequence[FrameGeometry | None] | None = None,
    *,
    first_groups: Sequence[int] | None = None,
    negatives: Sequence[int] | None = None,
) -> list[RollDecision]:
    """Choose film base, white point, crossover, frame and look per frame.

    `frames` are the geometries `review_frames` gave for analyses that were
    measured again since (their own frame then is the roll's already), and
    `negatives` is the result of `same_negatives`; without them they are
    determined here.

    A frame without a reliable edge can borrow the roll's film base.
    White point: measured directly per channel and checked against the
    neutral surfaces of the frame; its level stays the frame's own, its
    colour leans on the roll. Crossover: measured per colour frame
    with the film base and white point finally used, combined with the roll's value.
    Frame: a frame whose border was not found, or that came out smaller or
    in another format than the clear majority of the roll's frames, gets the
    roll's frame, or loses its confidence (see _review_group).
    Look: the base look plus a top-up from the median statistics of its
    group (high-key frames left out while others exist); the statistics are
    those of the crossover-corrected preview.
    """
    if negatives is None:
        negatives = same_negatives(analyses)
    groups = _groups(analyses, settings, negatives)
    if first_groups is not None:
        # A remeasured frame may lose support, but changing the crop
        # must not join rolls already distinguished at the physical edge.
        labels: dict[tuple[int, int], int] = {}
        groups = [
            labels.setdefault(pair, len(labels))
            for pair in zip(first_groups, groups, strict=True)
        ]
    members: dict[int, list[int]] = {}
    for index, group in enumerate(groups):
        members.setdefault(group, []).append(index)
    baselines = [
        _high_key_baseline(
            analysis,
            [analyses[i] for i in members[group]],
            [negatives[i] for i in members[group]],
            settings,
        )
        for analysis, group in zip(analyses, groups, strict=True)
    ]
    d_min_used = [
        analysis.d_min if baseline is None else baseline
        for analysis, baseline in zip(analyses, baselines, strict=True)
    ]
    is_bw = [analysis.is_bw for analysis in analyses]  # given with the scans
    # checked before the roll compares: skin taken for white is no evidence
    checked = [
        None
        if bw
        else check_white(a.density_sample, d_min, a.d_white, settings.white_check)
        for a, d_min, bw in zip(analyses, d_min_used, is_bw, strict=True)
    ]
    whites = [
        a.d_white if check is None else check.d_white
        for a, check in zip(analyses, checked, strict=True)
    ]
    d_white_used = [
        white if white is not None else (check.d_white if check else None)
        for white, check in zip(
            _roll_white(whites, d_min_used, groups, negatives, is_bw, settings),
            checked,
            strict=True,
        )
    ]
    # BW frames are not measured; a roll group is all BW or all colour
    # and a roll value needs three measured frames, so BW frames get none.
    mids = [
        None if bw else frame_mids(a.density_sample, d_min, d_white or a.d_white)
        for a, d_min, d_white, bw in zip(
            analyses, d_min_used, d_white_used, is_bw, strict=True
        )
    ]
    crossover = crossover_per_frame(
        mids,
        groups,
        settings.crossover_limit,
        settings.crossover_roll_limit,
        negatives,
    )
    stats = [
        look_stats_for(analysis, k, d_min=lo, d_white=hi)
        for analysis, (k, _), lo, hi in zip(
            analyses, crossover, d_min_used, d_white_used, strict=True
        )
    ]
    geometries = (
        [review.geometry for review in _review(analyses, groups, negatives)]
        if frames is None
        else frames
    )
    roll_mid: dict[int, float] = {}
    for group, indices in members.items():
        known = {
            i: mid
            for i in indices
            if analyses[i].base_measured and (mid := stats[i].mid) is not None
        }
        values = per_negative(list(known.values()), [negatives[i] for i in known])
        if len(values) >= 2:
            roll_mid[group] = float(np.median(values))
    decisions: list[RollDecision] = []
    for index, group in enumerate(groups):
        everyone = members[group]
        regular = [i for i in everyone if baselines[i] is None] or everyone
        look = look_params(
            stats[index],
            is_bw[index],
            _group_tone([stats[i] for i in regular], [negatives[i] for i in regular]),
            base_contrast=settings.contrast,
            base_saturation=settings.saturation,
        )
        k, source = crossover[index]
        reference = roll_mid.get(group) if analyses[index].base_measured else None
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
                white_factors=check.factors if (check := checked[index]) else None,
                geometry=geometries[index],
                shadow_lift=stats[index].shadow_lift,
                compensation_ev=compensation_ev(stats[index].mid, reference),
                roll_contrast_ev=compensation_ev(reference, None),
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


def keystone_finding(
    analyses: Sequence[FrameAnalysis], negatives: Sequence[int] | None = None
) -> float | None:
    """Degrees by which opposite frame edges are not parallel, or None.

    The camera of a scanning setup stays where it is, so a tilt against the
    film shows in every frame the same way. The median over the frames of
    the angle between top and bottom edge, and between left and right edge
    (at least ROLL_MIN_FRAMES measured negatives each), is therefore reliable
    where a single frame is not. Returns the larger of the two medians (as
    a magnitude) if it exceeds KEYSTONE_TOLERANCE.
    """
    worst = 0.0
    if negatives is None:
        negatives = same_negatives(analyses)
    for pair in (0, 1):
        measured = [
            (skew, negative)
            for analysis, negative in zip(analyses, negatives, strict=True)
            if (skew := analysis.geometry.edge_skew[pair]) is not None
        ]
        values = per_negative([v for v, _ in measured], [n for _, n in measured])
        if len(values) >= ROLL_MIN_FRAMES:
            worst = max(worst, abs(float(np.median(values))))
    return worst if worst > KEYSTONE_TOLERANCE else None


def _group_tone(stats: Sequence[LookStats], negatives: Sequence[int]) -> LookStats:
    """Median spread and chroma over the negatives (a singleton: its own)."""
    values = per_negative([(st.spread, st.chroma) for st in stats], negatives)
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
    negatives: Sequence[int],
    settings: RollSettings,
) -> Triple | None:
    if analysis.base_measured or len(members) < 2:
        return None
    measured = any(m.base_measured for m in members)
    chosen = [i for i, m in enumerate(members) if m.base_measured or not measured]
    references = [members[i] for i in chosen]
    numbers = [negatives[i] for i in chosen]
    known = analysis.exposure is not None and all(
        m.exposure is not None for m in references
    )
    d_mins = per_negative([_comparable_base(m, known) for m in references], numbers)
    baseline = np.quantile(d_mins, 0.5 if measured else 0.25, axis=0)
    excess = _comparable_base(analysis, known) - baseline
    threshold = settings.highkey_delta
    if analysis.base_blurred and measured:
        # Even a small lift can be significant when a narrow rebate has
        # no plateau. Require matching scan exposures or independent,
        # agreeing references before accepting this smaller difference.
        reliable = known or (len(d_mins) >= 2 and np.max(np.ptp(d_mins, axis=0)) < 0.02)
        if reliable:
            threshold = min(threshold, 0.02)
    lifted = float(excess.min()) > threshold
    uniform = float(excess.max()) <= settings.uniform_ratio * float(excess.min())
    median_sig = np.median(
        per_negative([m.signature for m in references], numbers), axis=0
    )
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
    whites: Sequence[Triple],
    d_min_used: Sequence[Triple],
    groups: Sequence[int],
    negatives: Sequence[int],
    is_bw: Sequence[bool],
    settings: RollSettings,
) -> list[Triple | None]:
    """White point per frame with the colour of the roll, None = the frame's own.

    The white point of a frame is the density of its brightest part, per
    channel. Its level (mean over the channels) belongs to the frame; the
    ratio of the channels is a property of the film, unless the brightest
    part of the picture is coloured (blue sky, a lamp): then the frame's own
    ratio would turn that colour into white. With at least ROLL_MIN_FRAMES
    colour negatives in the group the ratio is the roll's median times half of
    the frame's own deviation from it, limited to +-white_limit. BW frames,
    small groups and white_limit 0 keep the frame's own white point.
    """
    result: list[Triple | None] = [None] * len(whites)
    if settings.white_limit <= 0.0:
        return result
    ratios = [
        _white_ratio(d_min, white)
        for white, d_min in zip(whites, d_min_used, strict=True)
    ]
    for group in set(groups):
        indices = [i for i, g in enumerate(groups) if g == group and not is_bw[i]]
        evidence = per_negative(
            [ratios[i][0] for i in indices], [negatives[i] for i in indices]
        )
        if len(evidence) < ROLL_MIN_FRAMES:
            continue
        roll = np.median(evidence, axis=0)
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
    geometries: Sequence[FrameGeometry], negatives: Sequence[int]
) -> dict[_Kind, npt.NDArray[np.float64]]:
    """Relative frame size per format the group's frames agree on.

    A format (with its orientation) has a size if ROLL_MIN_FRAMES confident
    negatives of it lie within SIZE_TOLERANCE of their median: the median of
    those. Formats in the order of their first frame.
    """
    confident = [
        (g, n) for g, n in zip(geometries, negatives, strict=True) if g.confident
    ]
    result: dict[_Kind, npt.NDArray[np.float64]] = {}
    for kind in dict.fromkeys(_kind(g) for g, _ in confident):
        same = [(_relative_size(g), n) for g, n in confident if _kind(g) == kind]
        sizes = per_negative([size for size, _ in same], [n for _, n in same])
        if len(sizes) < ROLL_MIN_FRAMES:
            continue
        median = np.median(sizes, axis=0)
        close = np.all(np.abs(sizes / median - 1.0) <= SIZE_TOLERANCE, axis=1)
        if int(close.sum()) >= ROLL_MIN_FRAMES:
            result[kind] = np.median(sizes[close], axis=0)
    return result


def _majority_format(
    geometries: Sequence[FrameGeometry],
    negatives: Sequence[int],
    sizes: dict[_Kind, npt.NDArray[np.float64]],
) -> _Kind | None:
    """The roll's format: one with a size that at least FORMAT_MAJORITY of the
    group's confident frames have. None without one (a mixed roll, a tie, a
    roll of two or three frames)."""
    pairs = zip(geometries, negatives, strict=True)
    votes = dict.fromkeys((_kind(g), n) for g, n in pairs if g.confident)
    kinds = [kind for kind, _ in votes]
    for kind in sizes:
        if kinds.count(kind) >= FORMAT_MAJORITY * len(kinds):
            return kind
    return None


def _review(
    analyses: Sequence[FrameAnalysis],
    groups: Sequence[int],
    negatives: Sequence[int],
) -> list[FrameReview]:
    result = [FrameReview()] * len(analyses)
    for group in sorted(set(groups)):
        indices = [i for i, g in enumerate(groups) if g == group]
        reviews = _review_group(
            [analyses[i].geometry for i in indices], [negatives[i] for i in indices]
        )
        for i, review in zip(indices, reviews, strict=True):
            result[i] = replace(review, group_id=group)
            if review.geometry is not None:
                log.info("frame %d: %s", i, review.geometry.reason.split("; ")[-1])
    return result


def _review_group(
    geometries: Sequence[FrameGeometry], negatives: Sequence[int]
) -> list[FrameReview]:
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
    pairs = zip(geometries, negatives, strict=True)
    voting = [(g, n) for g, n in pairs if not g.given]
    measured, scans = [g for g, _ in voting], [n for _, n in voting]
    sizes = _format_sizes(measured, scans)
    majority = _majority_format(measured, scans, sizes)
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
