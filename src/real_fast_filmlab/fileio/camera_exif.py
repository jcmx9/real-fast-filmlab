"""Basic capture EXIF available in-process, even without ExifTool.

Pillow serializes typed EXIF directories, tifffile writes the image planes.
Only our own temporary outputs are ever opened for writing here.
"""

import logging
import math
import os
import struct
from dataclasses import dataclass, replace
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from typing import BinaryIO

import tifffile
from PIL import ExifTags, TiffImagePlugin, TiffTags

log = logging.getLogger(__name__)

# tifffile filters ExifTag from extratags. Reserve the preceding number
# in sorted IFD0 so a pointer can be installed without moving other tags.
EXIF_SLOT = int(ExifTags.IFD.Exif) - 1
# TIFF, and the RAW formats that are TIFF with a number of their own:
# Olympus ORF (three variants) and Panasonic RW2
TIFF_HEADERS = frozenset({b"II*\0", b"MM\0*", b"IIRO", b"IIRS", b"MMOR", b"IIU\0"})
MAX_NAME_BYTES = 256
type ExtraTag = tuple[int, str, int, object, bool]


def _ascii_tags(stream: BinaryIO, wanted: tuple[int, ...]) -> dict[int, str]:
    """The short ASCII tags `wanted` of the first IFD; unusable ones are left out."""
    header = stream.read(8)
    if header[:4] not in TIFF_HEADERS:
        return {}
    order = "<" if header[:2] == b"II" else ">"
    stream.seek(struct.unpack(order + "I", header[4:])[0])
    [count] = struct.unpack(order + "H", stream.read(2))
    entries = stream.read(12 * count)
    found: dict[int, str] = {}
    for code, kind, length, value in struct.iter_unpack(order + "HHI4s", entries):
        if code not in wanted or kind != 2 or length > MAX_NAME_BYTES:
            continue
        if length > 4:
            stream.seek(struct.unpack(order + "I", value)[0])
            value = stream.read(length)
        text = value[:length].split(b"\0")[0].decode("latin-1").strip()
        if text and text.isascii() and text.isprintable():
            found[code] = text
    return found


@dataclass(frozen=True)
class CameraExif:
    timestamp: datetime | None = None
    shutter: float | None = None
    aperture: float | None = None
    iso: float | None = None
    focal_length: float | None = None
    make: str | None = None
    model: str | None = None

    @classmethod
    def from_libraw(cls, raw: object) -> "CameraExif":
        # Depending on the decoder, converting an invalid time may fail
        # while building the whole metadata tuple or only on field access.
        try:
            other = getattr(raw, "other", None)
        except (ValueError, OverflowError, OSError):
            return cls()
        try:
            stamp = getattr(other, "timestamp", None)
        except (ValueError, OverflowError, OSError):
            stamp = None
        # LibRaw represents absent dates as time_t 0 in local time.
        if not isinstance(stamp, datetime) or stamp == datetime.fromtimestamp(
            0, stamp.tzinfo
        ):
            stamp = None

        def positive(name: str) -> float | None:
            try:
                value = float(getattr(other, name))
            except (AttributeError, TypeError, ValueError, OverflowError, OSError):
                return None
            return value if math.isfinite(value) and 0 < value < 1e7 else None

        return cls(
            timestamp=stamp,
            shutter=positive("shutter_speed"),
            aperture=positive("aperture"),
            iso=positive("iso_speed"),
            focal_length=positive("focal_length"),
        )

    @property
    def exposure(self) -> float | None:
        """A missing aperture (manual lens) is constant across the scans."""
        if self.shutter is None or self.iso is None:
            return None
        return math.log10(self.shutter * self.iso / (self.aperture or 1.0) ** 2)

    def with_camera(self, path: Path) -> "CameraExif":
        """LibRaw supplies shooting data but no make/model via rawpy.
        For TIFF-based RAWs, read those two short ASCII tags in IFD0.
        Never fails: whatever the header holds, the picture can be developed.
        """
        try:
            with path.open("rb") as stream:
                names = _ascii_tags(stream, (271, 272))
        except Exception as exc:  # metadata must never fail a file
            log.debug("No camera name read from %s: %s", path.name, exc)
            return self
        return replace(self, make=names.get(271), model=names.get(272))

    def tiff_tags(self) -> list[ExtraTag]:
        tags: list[ExtraTag] = []
        if self.make:
            tags.append((271, "s", 0, self.make, True))
        if self.model:
            tags.append((272, "s", 0, self.model, True))
        if self.has_shooting_data:
            tags.append((EXIF_SLOT, "I", 1, 0, True))
        return tags

    @property
    def has_shooting_data(self) -> bool:
        return any(
            (self.timestamp, self.shutter, self.aperture, self.iso, self.focal_length)
        )

    def directory(
        self, *, jpeg: bool = False, order: str = "<"
    ) -> TiffImagePlugin.ImageFileDirectory_v2:
        """Use explicit field types. A nested dict would infer BYTE for
        Undefined fields such as ComponentsConfiguration and UserComment.
        """
        base = ExifTags.Base
        data = TiffImagePlugin.ImageFileDirectory_v2(
            prefix=b"II" if order == "<" else b"MM", group=ExifTags.IFD.Exif
        )
        for tag in (
            base.ExifVersion,
            base.FlashPixVersion,
            base.ComponentsConfiguration,
            base.UserComment,
        ):
            data.tagtype[tag] = TiffTags.UNDEFINED
        data[base.ExifVersion] = b"0232"
        data[base.FlashPixVersion] = b"0100"
        data[base.ColorSpace] = 1 if jpeg else 65535
        if self.timestamp is not None:
            data[base.DateTimeOriginal] = self.timestamp.strftime("%Y:%m:%d %H:%M:%S")
        if self.iso and 1 <= self.iso <= 65535:
            data.tagtype[base.ISOSpeedRatings] = TiffTags.SHORT
            data[base.ISOSpeedRatings] = round(self.iso)
        for tag, value in (
            (base.ExposureTime, self.shutter),
            (base.FNumber, self.aperture),
            (base.FocalLength, self.focal_length),
        ):
            if value:
                # LibRaw exposes floats. Recover familiar fractions such
                # as 1/80 and 28/5 instead of recording float32 noise.
                f = Fraction(float(value)).limit_denominator(100_000)
                data.tagtype[tag] = TiffTags.RATIONAL
                data[tag] = TiffImagePlugin.IFDRational(f.numerator, f.denominator)
        return data

    def write_directory(self, tmp: Path) -> None:
        """Finish a classic TIFF/DNG while it is still our private temp file."""
        if not self.has_shooting_data:
            return
        with tifffile.TiffFile(tmp) as tif:
            first = tif.pages[0]
            if not isinstance(first, tifffile.TiffPage) or tif.is_bigtiff:
                raise ValueError("expected classic TIFF for capture metadata")
            slot = first.tags[EXIF_SLOT].offset
            order = tif.byteorder
        with tmp.open("r+b") as output:
            output.seek(slot)
            if output.read(12) != struct.pack(order + "HHII", EXIF_SLOT, 4, 1, 0):
                raise ValueError("invalid EXIF directory slot")
            if output.seek(0, os.SEEK_END) % 2:
                output.write(b"\0")
            start = output.tell()
            output.write(self.directory(order=order).tobytes(start))
            output.seek(slot)
            output.write(struct.pack(order + "HHII", ExifTags.IFD.Exif, 4, 1, start))


NO_CAPTURE = CameraExif()


def jpeg_exif(
    description: str, width: int, height: int, software: str, capture: CameraExif
) -> bytes:
    """One APP1 segment including the effective JPEG development record."""
    base = ExifTags.Base
    text = description.encode("ascii", "replace")
    root = TiffImagePlugin.ImageFileDirectory_v2(prefix=b"II")
    root[base.ImageDescription] = text.decode("ascii")
    root[base.Software] = software
    root[base.YCbCrPositioning] = 1
    root[base.Orientation] = 1
    if capture.make:
        root[base.Make] = capture.make
    if capture.model:
        root[base.Model] = capture.model
    root[ExifTags.IFD.Exif] = 0
    data = capture.directory(jpeg=True)
    data[base.UserComment] = b"ASCII\0\0\0" + text
    data[base.ComponentsConfiguration] = bytes((1, 2, 3, 0))
    data[base.ExifImageWidth] = width
    data[base.ExifImageHeight] = height
    header = b"II*\0\x08\0\0\0"
    offset = len(header) + len(root.tobytes(len(header)))
    root[ExifTags.IFD.Exif] = offset
    return b"Exif\0\0" + header + root.tobytes(len(header)) + data.tobytes(offset)
