"""Pass 2 for one file: convert the negative and write DNG, TIFF and JPEG."""

import contextlib
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

import numpy as np
import numpy.typing as npt
from PIL import Image

from real_fast_filmlab import __version__
from real_fast_filmlab.config import Config
from real_fast_filmlab.core.analyzer import FrameAnalysis
from real_fast_filmlab.core.color import (
    SRGB_TO_PROPHOTO,
    apply_matrix,
    camera_to_srgb_matrix,
    prophoto_encode,
    srgb_encode,
)
from real_fast_filmlab.core.converter import (
    FloatImage,
    ToneParams,
    apply_black_point,
    black_point,
    density_to_linear,
    mono_weights,
    to_density,
    to_mono,
)
from real_fast_filmlab.core.crossover import crossover_note
from real_fast_filmlab.core.detail import apply_detail
from real_fast_filmlab.core.geometry import (
    Rect,
    align_full,
    orient,
)
from real_fast_filmlab.core.metadata import DevelopmentRecord
from real_fast_filmlab.core.rolls import RollDecision
from real_fast_filmlab.core.white_check import white_note
from real_fast_filmlab.fileio import raw_loader
from real_fast_filmlab.fileio.atomic import OutputId, publications, remove_outputs
from real_fast_filmlab.fileio.dng_writer import write_dng
from real_fast_filmlab.fileio.exiftool import (
    EXIFTOOL_TEMP,
    ExifTool,
    join_camera_name,
)
from real_fast_filmlab.fileio.raster_writer import write_jpeg, write_tiff
from real_fast_filmlab.fileio.raw_loader import RawImage

log = logging.getLogger(__name__)

CROP_DETAIL = "crop_detail"  # LogRecord flag: console shows the line from -v on

OUTPUT_SUFFIXES = (".dng", ".tif", ".jpg")
FALLBACK_CAMERA = "real-fast-filmlab"
PREVIEW_LONG_EDGE = 1024


@dataclass(frozen=True)
class OutputPaths:
    """Target files of one frame; disabled formats have no target."""

    dng: Path | None
    tiff: Path | None
    jpeg: Path | None

    @property
    def sheet_source(self) -> Path:
        """One representative for the contact sheet, even without JPEG."""
        path = self.jpeg or self.dng or self.tiff
        if path is None:
            raise ValueError("Kein Ausgabeformat gewählt.")
        return path


@dataclass(frozen=True)
class Developed:
    """Result of developing one frame."""

    linear: FloatImage
    crop: Rect
    cam_to_srgb: npt.NDArray[np.float32] | None
    record: DevelopmentRecord

    @property
    def description(self) -> str:
        return self.record.description()

    @property
    def cropped(self) -> FloatImage:
        return self.linear[self.crop.slices()]

    @property
    def srgb(self) -> FloatImage:
        """Clip only in the output colour space, preserving camera headroom."""
        if self.cam_to_srgb is None:
            return srgb_encode(self.cropped)
        return srgb_encode(apply_matrix(self.cropped, self.cam_to_srgb), inplace=True)

    @property
    def prophoto(self) -> FloatImage:
        if self.cam_to_srgb is None:
            return prophoto_encode(self.cropped)
        matrix = SRGB_TO_PROPHOTO @ self.cam_to_srgb
        return prophoto_encode(apply_matrix(self.cropped, matrix), inplace=True)


def assign_outputs(
    stems: Sequence[str | datetime],
    photos_dir: Path,
    with_dng: bool,
    with_tiff: bool = True,
    taken: set[str] | None = None,
    *,
    with_jpeg: bool = True,
) -> list[OutputPaths]:
    """Output names that are free now and differ from each other.

    `taken` (lower-case names already given out; the new ones are added)
    lets a later call keep away from the names of an earlier one. A name
    is not reserved by this: the files are written exclusively, and a name
    that was taken in the meantime is given up (see batch).
    """
    taken = set() if taken is None else taken
    result: list[OutputPaths] = []
    # Scan bursts share a second. Avoid probing all the earlier numbers
    # again for each frame, even when several seconds are interleaved.
    counters: dict[str, int] = {}
    for stem in stems:
        dated = isinstance(stem, datetime)
        prefix = (
            f"Repro_{stem:%Y-%m-%d_%H-%M-%S}" if isinstance(stem, datetime) else stem
        )
        n = counters.get(prefix, 1) if dated else 1
        while True:
            name = f"{prefix}_{n}" if dated or n > 1 else prefix
            if name.lower() not in taken and not any(
                (photos_dir / f"{name}{s}").exists(follow_symlinks=False)
                for s in OUTPUT_SUFFIXES
            ):
                break
            n += 1
        if dated:
            counters[prefix] = n + 1
        taken.add(name.lower())
        result.append(
            OutputPaths(
                dng=photos_dir / f"{name}.dng" if with_dng else None,
                tiff=photos_dir / f"{name}.tif" if with_tiff else None,
                jpeg=photos_dir / f"{name}.jpg" if with_jpeg else None,
            )
        )
    return result


def develop(
    raw: RawImage,
    analysis: FrameAnalysis,
    decision: RollDecision,
    cfg: Config,
) -> Developed:
    """Negative -> neutral positive: density maths, deskew, orientation, crop.

    `linear` (for the DNG) keeps values below the black point and above the
    white point. Each raster output is encoded separately on demand.

    Consumes `raw`: its pixel buffer is taken over and converted in place, so
    the original frame is freed as soon as deskew/orientation replace it.
    """
    gamma = cfg.gamma_bw if decision.is_bw else cfg.gamma_color
    geometry = decision.frame_for(analysis)
    params = ToneParams(
        d_min=decision.d_min_used,
        d_white=decision.d_white_used or analysis.d_white,
        gamma=gamma,
        crossover=decision.crossover,
    )
    xyz_to_cam = raw.xyz_to_cam
    # rotate the densities, not the positive: dust and the holder are a few
    # density units from the picture there, but thousands of times brighter
    # in the unclipped positive, where a sharp filter would ring visibly
    rgb = raw.take_rgb()
    shape = (rgb.shape[0], rgb.shape[1])
    density, xoff, yoff = align_full(to_density(rgb, inplace=True), geometry)
    del rgb
    linear = density_to_linear(density, params)
    crop = geometry.crop_rect(shape, cfg.crop_inset).shifted(xoff, yoff)
    linear, crop = orient(linear, crop, cfg.rotate, cfg.mirror)
    # the DNG keeps values outside 0-1; TIFF/JPEG use them limited to 0-1
    black = black_point(linear, crop.inner(cfg.measure_inset))
    apply_black_point(linear, black, clip=False)
    cam_to_srgb = None
    if decision.is_bw:
        # Average before limiting any channel so DNG and both rasters agree.
        linear = to_mono(linear, mono_weights(decision.d_min_used))
    else:
        cam_to_srgb = camera_to_srgb_matrix(xyz_to_cam)
    record = DevelopmentRecord(
        version=__version__,
        tone=params,
        base_source="roll"
        if decision.fallback_applied
        else ("edge" if analysis.base_measured else "estimate"),
        black=black,
        crossover_note=crossover_note(decision.crossover, decision.crossover_source),
        white_note=white_note(decision.white_factors),
        look=decision.look,
        camera_to_srgb=cam_to_srgb,
        geometry=geometry,
        source_shape=shape,
        offset=(xoff, yoff),
        rotate=cfg.rotate,
        mirror=cfg.mirror,
        crop=crop,
        exposure_compensation=cfg.exposure_compensation,
        compensation_ev=decision.compensation_ev,
        shadow_lift=decision.shadow_lift,
        roll_contrast_ev=decision.roll_contrast_ev,
        dng_exposure_compensation=cfg.dng_exposure_compensation,
        integer_dng=cfg.dng_finder_preview,
        grain_reduction=cfg.grain_reduction,
        sharpening=cfg.sharpening,
        jpeg_quality=cfg.jpeg_quality,
    )
    return Developed(linear=linear, crop=crop, cam_to_srgb=cam_to_srgb, record=record)


def make_preview(srgb: FloatImage) -> npt.NDArray[np.uint8]:
    """8-bit RGB preview of a neutral sRGB image, long edge <= PREVIEW_LONG_EDGE."""
    step = max(1, max(srgb.shape[:2]) // (2 * PREVIEW_LONG_EDGE))
    small = srgb[::step, ::step]  # view: no full-size copy
    scaled = np.clip(small, 0.0, 1.0).astype(np.float32, copy=False)  # one copy
    scaled *= np.float32(255.0)
    np.round(scaled, out=scaled)
    data = scaled.astype(np.uint8)
    del scaled
    height, width = data.shape[:2]
    scale = PREVIEW_LONG_EDGE / max(height, width)
    if scale < 1.0:
        size = (max(1, round(width * scale)), max(1, round(height * scale)))
        data = np.asarray(
            Image.fromarray(data).resize(size, Image.Resampling.LANCZOS),
            dtype=np.uint8,
        )
    if data.ndim == 2:
        data = np.repeat(data[..., None], 3, axis=2)
    return data


def render(
    source: Path,
    analysis: FrameAnalysis,
    decision: RollDecision,
    cfg: Config,
    outputs: OutputPaths,
    exiftool: ExifTool,
    on_written: Callable[[Path, OutputId | None], None] | None = None,
    on_temp: Callable[[Path], None] | None = None,
) -> str:
    """Load, develop and write all outputs of one file; returns the description.

    An output is never written over an existing file (FileExistsError).
    After a failure the outputs written before are removed, but only those
    that still are the files written here: one that was replaced or
    rewritten in the meantime stays. `on_written` is told each output as
    soon as it has its name, with the identity of the file that was written
    (None if that is not known: such a file is never removed). `on_temp` is
    told each temp name before the file exists. exiftool completes the temp
    file, so name and identity stand for the finished picture.

    Memory: develop consumes the RAW, then we keep one linear master and
    encode one output at a time.
    """
    raw = raw_loader.load(source, balance=raw_loader.base_balance(decision.d_min_used))
    matrix = raw.xyz_to_cam
    # The optional metadata copy happens after writing. Keep the primary
    # capture data in each file even if the tool fails for a single target.
    capture = raw.capture.with_camera(source)
    developed = develop(raw, analysis, decision, cfg)
    del raw
    linear, crop = developed.linear, developed.crop
    note = crossover_note(decision.crossover, decision.crossover_source)
    log.info(
        "%s: crop %d\N{MULTIPLICATION SIGN}%d%s \N{EM DASH} %s",
        source.name,
        crop.width,
        crop.height,
        f", crossover {note}" if note else "",
        decision.frame_for(analysis).reason,
        extra={CROP_DETAIL: True},
    )
    description = developed.description
    camera = (
        (exiftool.camera_name(source) if exiftool.available else None)
        or join_camera_name(capture.make, capture.model)
        or FALLBACK_CAMERA
    )
    camera = camera.encode("ascii", "replace").decode("ascii")
    record = developed.record
    raster_curve, dng_curve = record.correction("TIFF"), record.correction("DNG")
    raster = outputs.tiff is not None or outputs.jpeg is not None
    # Compare complete curves, including roll protection at zero individual EV.
    split = outputs.dng is not None and raster and dng_curve != raster_curve
    neutral = developed.cropped.copy() if split else None
    master = linear if outputs.dng else developed.cropped
    curve = dng_curve if outputs.dng else raster_curve
    curve.apply(master, developed.cam_to_srgb)
    written: dict[Path, OutputId | None] = {}

    def done(path: Path) -> None:
        # the identity the writer gave the file, not that of whatever has
        # the name by now
        written[path] = published.get(path)
        if on_written is not None:
            on_written(path, written[path])

    without = exiftool.unusable_tags(source) if exiftool.available else ()
    incomplete = False

    def add_metadata(tmp: Path) -> None:
        nonlocal incomplete
        try:
            if not exiftool.copy_metadata(source, [tmp], without):
                incomplete = True
        finally:
            # left by an exiftool that was stopped; the name derives from ours
            with contextlib.suppress(OSError):
                tmp.with_name(f"{tmp.name}{EXIFTOOL_TEMP}").unlink()

    finish = add_metadata if exiftool.available else None
    try:
        with publications(on_temp, finish) as published:
            if outputs.dng is not None:
                preview = make_preview(developed.srgb)
                write_dng(
                    outputs.dng,
                    np.repeat(linear[..., None], 3, axis=2)
                    if linear.ndim == 2
                    else linear,
                    crop=crop,
                    preview=preview,
                    xyz_to_cam=matrix,
                    camera=camera,
                    description=record.description("DNG"),
                    capture=capture,
                    integer=cfg.dng_finder_preview,
                )
                done(outputs.dng)
                del preview
            del linear, master  # with `neutral`, the full picture ends here
            if neutral is not None:
                raster_curve.apply(neutral, developed.cam_to_srgb)
                developed = replace(
                    developed, linear=neutral, crop=Rect(0, 0, crop.height, crop.width)
                )
            if raster:
                apply_detail(
                    developed.cropped,
                    grain_reduction=cfg.grain_reduction,
                    sharpening=cfg.sharpening,
                )
            if outputs.tiff is not None:
                write_tiff(
                    outputs.tiff,
                    developed.prophoto,
                    description=record.description("TIFF"),
                    capture=capture,
                )
                done(outputs.tiff)
            if outputs.jpeg is not None:
                write_jpeg(
                    outputs.jpeg,
                    developed.srgb,
                    description=record.description("JPEG"),
                    capture=capture,
                    quality=cfg.jpeg_quality,
                )
                done(outputs.jpeg)
            if incomplete:
                log.warning("%s: EXIF metadata could not be copied", source.name)
    except BaseException:
        remove_outputs(written)
        raise
    return description
