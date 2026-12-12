"""The crop a RAW brings along: Camera Raw settings in the file or beside it.

Lightroom and Camera Raw store the crop of a picture as XMP
(`crs:HasCrop`, `crs:CropTop`, `CropLeft`, `CropBottom`, `CropRight`,
`CropAngle`): inside a DNG (TIFF tag 700 of the first IFD), for every other
RAW format in the sidecar `<name>.xmp` next to it. The values are fractions
of the picture as the sensor recorded it, before any orientation is applied;
with an angle, left/top and right/bottom are the two opposite corners of the
turned rectangle.
"""

import logging
import math
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

import tifffile

from real_fast_filmlab.fileio.dng_writer import PROFILE_NAME

log = logging.getLogger(__name__)

CRS = "http://ns.adobe.com/camera-raw-settings/1.0/"
SIDECAR_SUFFIXES = (".xmp", ".XMP")
MAX_PACKET_BYTES = 16 * 1024 * 1024  # a sidecar is a few kilobytes
TAG_XMP = 700
TAG_SOFTWARE = 305
TAG_PROFILE_NAME = 50936
SOFTWARE_NAME = "real-fast-filmlab"
SIDES = ("CropTop", "CropLeft", "CropBottom", "CropRight")


@dataclass(frozen=True)
class FileCrop:
    """A crop as Camera Raw stores it (see the module text)."""

    top: float
    left: float
    bottom: float
    right: float
    angle: float = 0.0


class CropUnusableError(ValueError):
    """The file says it has a crop, but its values give none."""


def sidecar(raw: Path) -> Path | None:
    """The XMP sidecar of `raw`, None if it has none.

    A DNG carries its settings itself and has no sidecar.
    """
    if raw.suffix.lower() == ".dng":
        return None
    for suffix in SIDECAR_SUFFIXES:
        candidate = raw.with_suffix(suffix)
        if candidate.is_file():
            return candidate
    return None


def read(raw: Path) -> FileCrop | None:
    """The crop stored with `raw`; None if there is none.

    A file or sidecar that cannot be read or is not XMP has no crop. Raises
    CropUnusableError if a crop is announced whose values are missing or no
    numbers.
    """
    packet = _packet(raw)
    if packet is None:
        return None
    values = _settings(packet)
    if values.get("HasCrop", "").strip().lower() != "true":
        return None
    if values.get("AlreadyApplied", "").strip().lower() == "true":
        return None  # the pixels are cropped already: nothing left to do
    try:
        top, left, bottom, right = (float(values[name]) for name in SIDES)
        angle = float(values.get("CropAngle", "0"))
    except (KeyError, ValueError) as exc:
        raise CropUnusableError(f"crop values missing or no numbers: {exc}") from exc
    if not all(math.isfinite(v) for v in (top, left, bottom, right, angle)):
        raise CropUnusableError("crop values are not finite")
    return FileCrop(top=top, left=left, bottom=bottom, right=right, angle=angle)


def own_output(path: Path) -> bool:
    """True for a DNG this program wrote: a developed picture, not a scan."""
    if path.suffix.lower() != ".dng":
        return False
    try:
        with tifffile.TiffFile(path) as tif:
            tags = tif.pages[0].tags  # type: ignore[union-attr]  # the first IFD is a page
            profile = tags.get(TAG_PROFILE_NAME)
            software = tags.get(TAG_SOFTWARE)
            return (profile is not None and profile.value == PROFILE_NAME) or (
                software is not None and str(software.value).startswith(SOFTWARE_NAME)
            )
    except (OSError, ValueError, IndexError, tifffile.TiffFileError):
        return False  # not readable as TIFF: the RAW decoder reports it


def _packet(raw: Path) -> bytes | None:
    """The XMP of `raw`: embedded in a DNG, else its sidecar's contents."""
    try:
        if raw.suffix.lower() == ".dng":
            with tifffile.TiffFile(raw) as tif:
                tag = tif.pages[0].tags.get(TAG_XMP)  # type: ignore[union-attr]  # the first IFD is a page
                value = None if tag is None else tag.value
            if isinstance(value, str):
                return value.encode("utf-8")
            return bytes(value) if isinstance(value, bytes | bytearray) else None
        beside = sidecar(raw)
        if beside is None or beside.stat().st_size > MAX_PACKET_BYTES:
            return None
        return beside.read_bytes()
    except (OSError, ValueError, IndexError, tifffile.TiffFileError) as exc:
        log.debug("No crop settings read for %s: %s", raw.name, exc)
        return None


def _settings(packet: bytes) -> dict[str, str]:
    """The Camera Raw settings of an XMP packet, as attributes or elements."""
    # XMP declares no entities, and only a document type can declare any:
    # a packet with one is not parsed, so nothing is ever expanded or
    # fetched (the bytes without NUL: also for UTF-16 and UTF-32)
    plain = packet.replace(b"\x00", b"").upper()
    if b"<!DOCTYPE" in plain or b"<!ENTITY" in plain:
        return {}
    try:
        root = ElementTree.fromstring(packet.strip(b"\x00 \t\r\n"))
    except ElementTree.ParseError:
        return {}
    prefix = f"{{{CRS}}}"
    values: dict[str, str] = {}
    for element in root.iter():
        for name, value in element.attrib.items():
            if name.startswith(prefix):
                values.setdefault(name[len(prefix) :], value)
        if element.tag.startswith(prefix) and element.text and not len(element):
            values.setdefault(element.tag[len(prefix) :], element.text.strip())
    return values
