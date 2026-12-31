"""Write ProPhoto RGB TIFF (16-bit) and sRGB JPEG (8-bit) files."""

import io
import struct
from functools import cache
from pathlib import Path

import numpy as np
import numpy.typing as npt
import tifffile
from PIL import Image, ImageCms

from real_fast_filmlab import __version__
from real_fast_filmlab.core.color import ICC_D50, PROPHOTO_TO_XYZ
from real_fast_filmlab.core.converter import FloatImage
from real_fast_filmlab.exceptions import EncodeError
from real_fast_filmlab.fileio.atomic import atomic_write
from real_fast_filmlab.fileio.camera_exif import NO_CAPTURE, CameraExif, jpeg_exif

CHUNK_ROWS = 256
ICC_PROFILE_DATE = (2026, 1, 1, 0, 0, 0)  # year, month, day, hour, minute, second
TRC_ENTRIES = 4097  # includes the exact 1/32 breakpoint
JPEG_FULL_CHROMA = 0  # Pillow: 4:4:4, colour at full resolution
# Deflate with a predictor. TIFF 6.0 does not list it (exiftool -validate:
# "Invalid value for IFD0 tag 0x0103 Compression"), every common program
# reads it, and the files are smaller than uncompressed; LZW, which TIFF
# 6.0 knows, makes 16-bit pictures larger than leaving them as they are.
# The warning is known and accepted.
TIFF_COMPRESSION = "zlib"


def software() -> str:
    """What the Software tag of every output says."""
    return f"real-fast-filmlab {__version__}"


def quantize[T: (np.uint8, np.uint16)](
    encoded: FloatImage, dtype: type[T]
) -> npt.NDArray[T]:
    """Map [0, 1] (NaN -> 0, +inf -> 1) to the full integer range, in row chunks.

    Only one output array plus a small chunk buffer is allocated, never several
    full-size float temporaries.
    """
    scale = np.float32(np.iinfo(dtype).max)
    out = np.empty(encoded.shape, dtype)
    for start in range(0, encoded.shape[0], CHUNK_ROWS):
        rows = slice(start, start + CHUNK_ROWS)
        chunk = np.nan_to_num(encoded[rows], nan=0.0, posinf=1.0, neginf=0.0)
        np.clip(chunk, 0.0, 1.0, out=chunk)
        chunk *= scale
        np.rint(chunk, out=chunk)
        out[rows] = chunk
    return out


@cache
def srgb_icc_profile() -> bytes:
    """ICC profile bytes for sRGB with a fixed creation date (reproducible files).

    LittleCMS writes the current time into the header (bytes 24-35); the
    profile carries no MD5 profile ID, so the date can be replaced as is.
    """
    profile: bytes = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    date = struct.pack(">6H", *ICC_PROFILE_DATE)
    return profile[:24] + date + profile[36:]


def _s15_fixed16(*values: float) -> bytes:
    return b"".join(struct.pack(">i", round(value * 65536)) for value in values)


def _icc_tag(signature: bytes, payload: bytes) -> bytes:
    return signature + bytes(4) + payload


@cache
def prophoto_icc_profile() -> bytes:
    """Deterministic ICC v2 RGB matrix profile with a shared ROMM TRC."""
    name = b"ProPhoto RGB (D50)\0"
    steps = np.linspace(0, 1, TRC_ENTRIES)
    linear = np.where(steps < 1 / 32, steps / 16, steps**1.8)
    curve = _icc_tag(
        b"curv",
        struct.pack(">I", TRC_ENTRIES)
        + np.rint(linear * 65535).astype(">u2").tobytes(),
    )
    tags = {
        b"desc": _icc_tag(b"desc", struct.pack(">I", len(name)) + name + bytes(78)),
        b"wtpt": _icc_tag(b"XYZ ", _s15_fixed16(*ICC_D50)),
        b"cprt": _icc_tag(b"text", b"No copyright, use freely\0"),
    }
    for channel, xyz in zip((b"r", b"g", b"b"), PROPHOTO_TO_XYZ.T, strict=True):
        tags[channel + b"XYZ"] = _icc_tag(b"XYZ ", _s15_fixed16(*xyz))
        tags[channel + b"TRC"] = curve
    offset = 128 + 4 + 12 * len(tags)
    table = struct.pack(">I", len(tags))
    body = b""
    offsets: dict[bytes, int] = {}
    for signature, data in tags.items():
        if data not in offsets:
            offsets[data] = offset + len(body)
            body += data + bytes(-len(data) % 4)
        table += signature + struct.pack(">II", offsets[data], len(data))
    header = (
        struct.pack(">I", offset + len(body))
        + bytes(4)
        + struct.pack(">I", 0x02100000)
        + b"mntrRGB XYZ "
        + struct.pack(">6H", *ICC_PROFILE_DATE)
        + b"acsp"
        + bytes(28)
        + _s15_fixed16(*ICC_D50)
    )
    return header + bytes(128 - len(header)) + table + body


def _rgb[T: (np.uint8, np.uint16)](data: npt.NDArray[T]) -> npt.NDArray[T]:
    """Expand grey only after quantization, so no extra float image is needed."""
    if data.ndim == 2:
        return np.repeat(data[..., None], 3, axis=2)
    return data


def write_tiff(
    path: Path,
    prophoto: FloatImage,
    *,
    description: str,
    capture: CameraExif = NO_CAPTURE,
) -> None:
    """Write encoded ProPhoto RGB values losslessly, with the matching profile."""
    data = _rgb(quantize(prophoto, np.uint16))
    ascii_description = description.encode("ascii", "replace").decode("ascii")

    def write(tmp: Path) -> None:
        tifffile.imwrite(
            tmp,
            data,
            photometric="rgb",
            compression=TIFF_COMPRESSION,
            predictor=True,
            iccprofile=prophoto_icc_profile(),
            extratags=capture.tiff_tags(),
            metadata=None,
            description=ascii_description,
            software=software(),
        )
        capture.write_directory(tmp)

    atomic_write(path, write, create_parents=False, exclusive=True)


def write_jpeg(
    path: Path,
    srgb: FloatImage,
    *,
    description: str,
    quality: int = 95,
    capture: CameraExif = NO_CAPTURE,
) -> None:
    """Write an 8-bit RGB JPEG with its sRGB profile.

    Colour is stored at full resolution (4:4:4): the usual halving of the
    colour channels smears colour grain and fine coloured detail.

    The image is encoded in memory first, so an encoder failure (EncodeError,
    a problem of this file's data) is told apart from an OS error while
    writing the file (disk full, permissions).
    """
    data = _rgb(quantize(srgb, np.uint8))
    image = Image.fromarray(data)
    exif_bytes = jpeg_exif(description, image.width, image.height, software(), capture)
    buffer = io.BytesIO()
    try:
        image.save(
            buffer,
            format="JPEG",
            quality=quality,
            exif=exif_bytes,
            icc_profile=srgb_icc_profile(),
            subsampling=JPEG_FULL_CHROMA,
        )
    except (OSError, ValueError) as exc:
        raise EncodeError(f"cannot encode {path.name}: {exc}") from exc
    encoded = buffer.getvalue()
    del buffer

    def write(tmp: Path) -> None:
        tmp.write_bytes(encoded)

    atomic_write(path, write, create_parents=False, exclusive=True)
