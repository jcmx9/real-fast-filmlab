"""Thin wrapper around the external exiftool binary (optional at runtime)."""

import json
import logging
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from real_fast_filmlab import paths

log = logging.getLogger(__name__)

TIMEOUT_SECONDS = 300
EXIFTOOL_TEMP = "_exiftool_tmp"  # what exiftool appends to the file it rewrites
# DNG-specific tags (colour, rendering, raw layout, embedded data): ours
# describe our data; a DNG used as input must never add its own (another
# camera matrix, profile, calibration, black/white levels or crop). The JXL*
# tags describe JPEG XL compression of the source's image data and do not
# apply to ours either. Names as exiftool lists them (`exiftool -list`).
DNG_TAGS = (
    "DNGVersion",
    "DNGBackwardVersion",
    "DNGPrivateData",
    "DNGAdobeData",
    "UniqueCameraModel",
    "LocalizedCameraModel",
    "ColorMatrix1",
    "ColorMatrix2",
    "ColorMatrix3",
    "CameraCalibration1",
    "CameraCalibration2",
    "CameraCalibration3",
    "CameraCalibrationSig",
    "ReductionMatrix1",
    "ReductionMatrix2",
    "ReductionMatrix3",
    "ForwardMatrix1",
    "ForwardMatrix2",
    "ForwardMatrix3",
    "CalibrationIlluminant1",
    "CalibrationIlluminant2",
    "CalibrationIlluminant3",
    "IlluminantData1",
    "IlluminantData2",
    "IlluminantData3",
    "AnalogBalance",
    "AsShotNeutral",
    "AsShotWhiteXY",
    "AsShotICCProfile",
    "AsShotPreProfileMatrix",
    "AsShotProfileName",
    "BaselineExposure",
    "BaselineExposureOffset",
    "BaselineNoise",
    "BaselineSharpness",
    "LinearResponseLimit",
    "DefaultBlackRender",
    "NoiseProfile",
    "ProfileName",
    "ProfileCopyright",
    "ProfileEmbedPolicy",
    "ProfileCalibrationSig",
    "ProfileDynamicRange",
    "ProfileGroupName",
    "ProfileType",
    "ProfileGainTableMap",
    "ProfileGainTableMap2",
    "ProfileHueSatMapDims",
    "ProfileHueSatMapData1",
    "ProfileHueSatMapData2",
    "ProfileHueSatMapData3",
    "ProfileHueSatMapEncoding",
    "ProfileLookTableDims",
    "ProfileLookTableData",
    "ProfileLookTableEncoding",
    "ProfileToneCurve",
    "RawToPreviewGain",
    "MakerNoteSafety",
    "OpcodeList1",
    "OpcodeList2",
    "OpcodeList3",
    "ActiveArea",
    "MaskedAreas",
    "BlackLevel",
    "BlackLevelRepeatDim",
    "BlackLevelDeltaH",
    "BlackLevelDeltaV",
    "WhiteLevel",
    "LinearizationTable",
    "ShadowScale",
    "BayerGreenSplit",
    "AntiAliasStrength",
    "ChromaBlurRadius",
    "BestQualityScale",
    "DefaultScale",
    "DefaultCropOrigin",
    "DefaultCropSize",
    "DefaultUserCrop",
    "ColumnInterleaveFactor",
    "RowInterleaveFactor",
    "RawImageDigest",
    "NewRawImageDigest",
    "OriginalRawFileData",
    "OriginalRawFileDigest",
    "RawImageSegmentation",
    "ColorimetricReference",
    "CacheVersion",
    "EnhanceParams",
    "DepthFormat",
    "DepthNear",
    "DepthFar",
    "DepthUnits",
    "DepthMeasureType",
    "SemanticName",
    "SemanticInstanceID",
    "JXLDistance",
    "JXLEffort",
    "JXLDecodeSpeed",
)


JPEG_SUFFIXES = frozenset({".jpg", ".jpeg"})
TIFF_SUFFIXES = frozenset({".tif", ".tiff"})
# The places of a RAW's EXIF block whose tags are taken over. Not taken:
# IFD1 (it describes the camera's thumbnail, which is not copied: its tags
# alone are an incomplete IFD1), the IFDs of the raw data and of further
# previews (SubIFD, IFD2 ...) and InteropIFD (the colour space of the
# camera's own JPEG).
EXIF_SOURCES = ("IFD0", "ExifIFD", "GPS")
# Never taken from the RAW, wherever they are. They describe the RAW or the
# camera's own JPEG (size, turning, colour, hints for printers), or we write
# them ourselves.
NOT_COPIED = (
    "MakerNotes",
    "Orientation",
    "ImageDescription",
    "ICC_Profile",
    "UserComment",
    "Software",
    "ImageWidth",
    "ImageHeight",
    "ExifImageWidth",
    "ExifImageHeight",
    "ColorSpace",
    "WhitePoint",
    "PrimaryChromaticities",
    "Gamma",
    "PrintIM",
    "XMP-crs:all",
)
# what exiftool prints for a rational number 0/0 ("not known"); exiftool's
# validation objects to a tag that has nothing else to say
UNDEFINED_VALUE = "undef"
GPS_GROUP = "GPS"
GPS_POSITION = f"{GPS_GROUP}:GPSLatitude"


def _pattern_free(path: Path) -> str:
    """`path` for -TagsFromFile, which takes it for a pattern (%d, %f, %e ...).

    exiftool has no way to escape a percent sign: a `%` that no letter
    follows stays, so each one is followed by `%0f`, no letters of a name.
    """
    return str(path).replace("%", "%%0f")


def probe_command(executable: Path, source: Path) -> list[str]:
    """exiftool arguments reading the EXIF tags of a RAW as JSON.

    Keys are `<place>:<tag>`, numbers are not put into words (-n) and tags
    that occur twice are all listed (-a).
    """
    return [
        str(executable),
        "-j",
        "-G1",
        "-a",
        "-n",
        *(f"-{group}:all" for group in EXIF_SOURCES),
        str(source),
    ]


def unusable(tags: dict[str, object]) -> tuple[str, ...]:
    """What `copy_command` must leave out, given the EXIF tags of the RAW.

    A tag whose whole value is undefined (a lens without contacts: FNumber
    0/0) says nothing. A GPS block without a position says nothing either
    (cameras without a receiver write its version alone); without the
    position it is left out as a whole.
    """
    names = [
        key.split(":", 1)[1]
        for key, value in tags.items()
        if ":" in key and value == UNDEFINED_VALUE
    ]
    has_gps = any(key.startswith(f"{GPS_GROUP}:") for key in tags)
    if has_gps and GPS_POSITION not in tags:
        names.append(f"{GPS_GROUP}:all")
    return tuple(dict.fromkeys(names))


def copy_command(
    executable: Path, source: Path, target: Path, *, without: Sequence[str] = ()
) -> list[str]:
    """exiftool arguments copying all metadata except tags we set ourselves.

    EXIF tags go to the place the standard gives them, wherever the RAW has
    them (many RAW formats keep the date of the picture in IFD0); everything
    else (XMP, IPTC) keeps its place. `without` names further tags that are
    not taken (see ExifTool.unusable_tags).

    JPEG declares sRGB, TIFF uses its own ProPhoto ICC profile, independent
    of the camera's profile. EXIF has no colour space code for ProPhoto.
    A JPEG gets the EXIF tags its standard requires: the size of the
    picture itself (the RAW's is not copied) and the position of the colour
    samples. A TIFF does not take the tag that describes the components of
    a JPEG and gets the version tag its EXIF block requires.
    """
    suffix = target.suffix.lower()
    own: list[str] = []
    skipped: list[str] = []
    if suffix in JPEG_SUFFIXES:
        own += [
            "-EXIF:ColorSpace#=1",
            "-EXIF:YCbCrPositioning#=1",
            # from the target itself: the size it really has
            "-TagsFromFile",
            "@",
            "-EXIF:ExifImageWidth<File:ImageWidth",
            "-EXIF:ExifImageHeight<File:ImageHeight",
        ]
    elif suffix in TIFF_SUFFIXES:
        own.append("-EXIF:ColorSpace#=65535")
        skipped = ["--ComponentsConfiguration"]
        own += ["-EXIF:FlashpixVersion=0100", "-EXIF:ComponentsConfiguration="]
    excluded = [
        *(f"--{tag}" for tag in NOT_COPIED),
        *skipped,
        *(f"--{tag}" for tag in DNG_TAGS),
        *(f"--{tag}" for tag in without),
    ]
    return [
        str(executable),
        "-q",
        "-q",
        "-overwrite_original",
        # everything but EXIF, each tag where the RAW has it
        "-TagsFromFile",
        _pattern_free(source),
        "-all:all",
        "--EXIF:all",
        *excluded,
        # EXIF: each tag where the standard wants it; a later place wins, so
        # ExifIFD has the last word over a stray copy in IFD0
        "-TagsFromFile",
        _pattern_free(source),
        *(f"-EXIF:all<{group}:all" for group in EXIF_SOURCES),
        *excluded,
        "-ThumbnailImage=",
        "-PreviewImage=",
        "-Orientation#=1",
        *own,
        str(target),
    ]


def _present(value: str) -> str | None:
    return None if value in ("", "-") else value


def join_camera_name(make: str | None, model: str | None) -> str | None:
    """'<Make> <Model>', without the maker where the model names it already."""
    if make is None or model is None:
        return make or model
    if model.casefold().startswith(make.split()[0].casefold()):
        return model
    return f"{make} {model}"


def private_exiftool_path(platform: str = sys.platform) -> Path:
    """Where the installer puts its own exiftool (app data dir)."""
    data_dir = paths.data_dir()
    name = "exiftool.exe" if platform == "win32" else "exiftool"
    return data_dir / "exiftool" / name


class ExifTool:
    """Read camera names and copy EXIF; silently degrades when not installed."""

    def __init__(self, executable: Path | None) -> None:
        self.executable = executable

    @classmethod
    def locate(cls, configured: Path | None = None) -> "ExifTool":
        """Use the configured binary, else PATH, else the installer's copy."""
        if configured is not None:
            return cls(configured if configured.is_file() else None)
        found = shutil.which("exiftool")
        if found:
            return cls(Path(found))
        private = private_exiftool_path()
        return cls(private if private.is_file() else None)

    @property
    def available(self) -> bool:
        return self.executable is not None

    def camera_name(self, source: Path) -> str | None:
        """'<Make> <Model>' of a file, or None.

        Many cameras repeat the maker in the model ("Canon" / "Canon EOS
        R5"): the model alone is the name then.
        """
        if self.executable is None:
            return None
        try:
            done = subprocess.run(
                # one line, tab-separated, "-" for a missing tag
                [str(self.executable), "-T", "-Make", "-Model", str(source)],
                check=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=TIMEOUT_SECONDS,
            )
        except Exception as exc:  # best effort: metadata must never fail a file
            log.warning("exiftool could not read %s: %s", source.name, exc)
            return None
        fields = [field.strip() for field in done.stdout.strip().split("\t")]
        make, model = ([*fields, "", ""])[:2]
        return join_camera_name(_present(make), _present(model))

    def unusable_tags(self, source: Path) -> tuple[str, ...]:
        """The tags of `source` that are not worth copying (see `unusable`)."""
        if self.executable is None:
            return ()
        try:
            done = subprocess.run(
                probe_command(self.executable, source),
                check=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=TIMEOUT_SECONDS,
            )
            [tags] = json.loads(done.stdout)
            return unusable(tags)
        except Exception as exc:  # best effort: metadata must never fail a file
            log.warning("exiftool could not read %s: %s", source.name, exc)
            return ()

    def copy_metadata(
        self,
        source: Path,
        targets: Sequence[Path],
        without: Sequence[str] | None = None,
    ) -> bool:
        """Copy metadata from `source` into every target; False if any failed.

        `without`: the result of `unusable_tags`, if the caller has it already.
        """
        if self.executable is None:
            return False
        if without is None:
            without = self.unusable_tags(source)
        ok = True
        for target in targets:
            try:
                subprocess.run(
                    copy_command(self.executable, source, target, without=without),
                    check=True,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=TIMEOUT_SECONDS,
                )
            except Exception as exc:  # best effort: metadata must never fail a file
                log.warning("exiftool failed for %s: %s", target.name, exc)
                ok = False
        return ok
