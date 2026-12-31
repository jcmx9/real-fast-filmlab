"""Optional detail controls on a cropped linear positive, before colour encoding."""

import cv2
import numpy as np

from real_fast_filmlab.core.color import srgb_encode
from real_fast_filmlab.core.converter import FloatImage

CHUNK_ROWS = 256
# A local range of this much or more in sRGB steps, i.e. as seen, protects an
# edge completely. In linear light an edge in the shadows would pass for grain.
GRAIN_RANGE = 0.12
SHARPEN_SIGMA = 1.0
SHARPEN_AMOUNT = 0.5
_NEIGHBOURS = np.ones((3, 3), np.uint8)


def _blur(block: FloatImage, size: int, sigma: float) -> FloatImage:
    # Filter each plane with identical vector alignment, including the last
    # column. Interleaved float RGB can round neutral channels differently.
    kernel = (size, size)
    if block.ndim == 2:
        return np.asarray(cv2.GaussianBlur(block, kernel, sigma), dtype=np.float32)
    return np.stack(
        [cv2.GaussianBlur(channel, kernel, sigma) for channel in cv2.split(block)],
        axis=2,
    )


def _tone(values: FloatImage) -> FloatImage:
    return srgb_encode(np.clip(values, 0.0, 1.0), inplace=True)


def _smooth(block: FloatImage, strength: float) -> None:
    """Blend a small binomial blur into low-contrast areas only.

    The largest channel range sets the weight for all channels, so a colour
    edge in a single channel protects the others too.
    """
    span = _tone(cv2.dilate(block, _NEIGHBOURS)) - _tone(cv2.erode(block, _NEIGHBOURS))
    if span.ndim == 3:
        span = np.max(span, axis=2, keepdims=True)
    weight = np.maximum(1 - (span / GRAIN_RANGE) ** 2, 0) ** 2
    block += (_blur(block, 3, 0) - block) * (strength * weight)


def _sharpen(block: FloatImage, strength: float) -> None:
    """Constrain fine contrast enhancement to the existing local range."""
    blurred = _blur(block, 5, SHARPEN_SIGMA)
    corrected = block + SHARPEN_AMOUNT * (block - blurred)
    np.clip(
        corrected,
        cv2.erode(block, _NEIGHBOURS),
        cv2.dilate(block, _NEIGHBOURS),
        out=corrected,
    )
    if strength == 1:
        block[:] = corrected
    else:
        block += (corrected - block) * strength


def apply_detail(
    image: FloatImage, *, grain_reduction: float, sharpening: float
) -> None:
    """Filter in place. Include three extra rows for the two kernel radii.

    Keep just the unmodified rows needed for the next chunk. The crop may
    have arbitrary strides after rotation and mirroring.
    """
    if not (grain_reduction or sharpening):
        return
    radius = 3
    previous = image[:0]
    for start in range(0, len(image), CHUNK_ROWS):
        end = min(start + CHUNK_ROWS, len(image))
        block = np.concatenate((previous, image[start : end + radius]), axis=0)
        first = len(previous)
        previous = image[end - radius : end].copy()
        if grain_reduction:
            _smooth(block, grain_reduction)
        if sharpening:
            _sharpen(block, sharpening)
        image[start:end] = block[first : first + end - start]
