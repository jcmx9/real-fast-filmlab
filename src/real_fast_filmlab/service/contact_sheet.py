"""Contact sheet: one thumbnail per developed image, regardless of format."""

import io
import logging
import unicodedata
from collections.abc import Collection, Mapping, Sequence
from datetime import datetime
from pathlib import Path

import tifffile
from PIL import Image, ImageCms, ImageDraw, ImageFont

from real_fast_filmlab.fileio.atomic import atomic_write

log = logging.getLogger(__name__)

NAME_PREFIX = "_Kontaktabzug"
COLUMNS = 6
THUMB_SIZE = (320, 240)  # each thumbnail fits into this box
LABEL_HEIGHT = 28
NOTE_HEIGHT = 20  # extra line under the name for pictures worth checking
NOTE_COLOR = (200, 80, 0)
NOTE_FRAME = 3  # width of the coloured frame around such a picture
GAP = 16
MARGIN = 24
FONT_SIZE = 14
QUALITY = 85
# pictures per sheet (50 rows): a larger run gets several sheets "... Teil 2"
SHEET_MAX_PICTURES = COLUMNS * 50
BACKGROUND = (255, 255, 255)
TEXT_COLOR = (0, 0, 0)
ELLIPSIS = "\N{HORIZONTAL ELLIPSIS}"

# Pillow refuses very large pictures as an attack; these are our own files
Image.MAX_IMAGE_PIXELS = None

type Font = ImageFont.FreeTypeFont | ImageFont.ImageFont


def is_contact_sheet(path: Path) -> bool:
    """True for a contact sheet written by this module."""
    return path.name.startswith(NAME_PREFIX + " ")


def sheet_path(photos_dir: Path, now: datetime, part: int | None = None) -> Path:
    """`_Kontaktabzug JJJJ-MM-TT HH-MM.jpg` (with `part`: `... Teil N.jpg`),
    or `..._2.jpg` etc. if taken."""
    stem = f"{NAME_PREFIX} {now:%Y-%m-%d %H-%M}"
    if part is not None:
        stem = f"{stem} Teil {part}"
    candidate = photos_dir / f"{stem}.jpg"
    n = 2
    while candidate.exists():
        candidate = photos_dir / f"{stem}_{n}.jpg"
        n += 1
    return candidate


def _font() -> Font:
    try:
        return ImageFont.load_default(size=FONT_SIZE)
    except TypeError:  # pragma: no cover - Pillow < 10.1 has no sized default
        return ImageFont.load_default()


DIAERESIS = "\N{COMBINING DIAERESIS}"
DOT = 2  # pixels: size of a dot of an umlaut, and its distance to the letter


def _letters(text: str, font: Font) -> tuple[str, list[int]]:
    """`text` in letters the font can draw, and which of them get two dots.

    Pillow's built-in font has no accented letters: an umlaut is drawn as
    its base letter with two dots above (see _draw_text), "ß" as "ss", and
    any other accent is left off. A letter the font has stays as it is.
    """
    missing = font.getmask("\uffff").getbbox(), bytes(font.getmask("\uffff"))
    shown: list[str] = []
    dotted: list[int] = []
    for char in text:
        mask = font.getmask(char)
        if (mask.getbbox(), bytes(mask)) != missing or char.isspace():
            shown.append(char)
            continue
        if char == "\N{EN DASH}":
            shown.append("-")
            continue
        if char == "ß":
            shown.extend("ss")
            continue
        parts = unicodedata.normalize("NFD", char)
        if DIAERESIS in parts[1:]:
            dotted.append(len(shown))
        shown.append(parts[0])
    return "".join(shown), dotted


def _draw_text(
    draw: ImageDraw.ImageDraw,
    position: tuple[int, int],
    text: str,
    font: Font,
    fill: tuple[int, int, int],
) -> None:
    """Draw `text` (as _letters gives it), umlauts with their two dots."""
    shown, dotted = _letters(text, font)
    x, y = position
    draw.text((x, y), shown, fill=fill, font=font)
    for index in dotted:
        left = x + font.getlength(shown[:index])
        box_left, top, box_right, _ = font.getbbox(shown[index])
        width = box_right - box_left
        for share in (0.25, 0.75):
            dot_x = round(left + box_left + share * width - DOT / 2)
            dot_y = y + top - 2 * DOT
            draw.rectangle((dot_x, dot_y, dot_x + DOT - 1, dot_y + DOT - 1), fill=fill)


def _width(text: str, font: Font) -> float:
    return float(font.getlength(_letters(text, font)[0]))


def _label(text: str, font: Font, width: int) -> str:
    """`text`, shortened with an ellipsis until it fits `width` pixels."""
    if _width(text, font) <= width:
        return text
    while text and _width(text + ELLIPSIS, font) > width:
        text = text[:-1]
    return text + ELLIPSIS


def _note_lines(note: str, font: Font, width: int) -> list[str]:
    """Wrap review reasons at word boundaries without losing any of them."""
    lines: list[str] = []
    current = ""
    for word in note.split():
        trial = f"{current} {word}" if current else word
        if current and _width(trial, font) > width:
            lines.append(current)
            current = word
        else:
            current = trial
    if current:
        lines.append(current)
    return lines


def _thumbnail(path: Path) -> Image.Image | None:
    try:
        if path.suffix.lower() == ".dng":
            # Our IFD0 is the cropped sRGB preview, not the linear main image.
            with tifffile.TiffFile(path) as tif:
                thumb = Image.fromarray(tif.pages[0].asarray())
        else:
            with Image.open(path) as image:
                image.draft("RGB", THUMB_SIZE)
                thumb = image.convert("RGB")
                if path.suffix.lower() == ".tif" and image.info.get("icc_profile"):
                    thumb.thumbnail(THUMB_SIZE, Image.Resampling.LANCZOS)
                    profile = ImageCms.ImageCmsProfile(
                        io.BytesIO(image.info["icc_profile"])
                    )
                    ImageCms.profileToProfile(
                        thumb, profile, ImageCms.createProfile("sRGB"), inPlace=True
                    )
    except Exception as exc:  # one bad picture must not cost the sheet
        log.warning("Contact sheet: cannot read %s: %s", path.name, exc)
        return None
    thumb.thumbnail(THUMB_SIZE, Image.Resampling.LANCZOS)
    return thumb


def render_sheet(
    jpegs: Sequence[Path],
    notes: Mapping[Path, str] | None = None,
    plain: Collection[Path] = (),
) -> Image.Image:
    """Fixed grid, sorted by file name; each cell a thumbnail and its name.

    A picture with a note (`notes`: what to check, e.g. an uncertain crop)
    gets a coloured frame and the note under its name; a sheet without any
    note looks as it always did. The note of a picture in `plain` only
    informs: it stands there in the colour of the name, without a frame.
    """
    font = _font()
    ordered = sorted(jpegs, key=lambda p: (p.name.casefold(), p.name))
    columns = min(COLUMNS, max(1, len(ordered)))
    cell_w = THUMB_SIZE[0]
    wrapped = {
        p: _note_lines(notes[p], font, cell_w)
        for p in ordered
        if notes and notes.get(p)
    }
    top: list[int] = []
    height = MARGIN
    for start in range(0, len(ordered), COLUMNS):
        row_paths = ordered[start : start + COLUMNS]
        count = max(len(wrapped.get(p, [])) for p in row_paths)
        top.append(height)
        height += THUMB_SIZE[1] + LABEL_HEIGHT + NOTE_HEIGHT * count + GAP
    height += MARGIN - (GAP if ordered else 0)
    width = 2 * MARGIN + columns * cell_w + (columns - 1) * GAP
    sheet = Image.new("RGB", (width, height), BACKGROUND)
    draw = ImageDraw.Draw(sheet)
    for index, path in enumerate(ordered):
        row, column = divmod(index, COLUMNS)
        x = MARGIN + column * (cell_w + GAP)
        y = top[row]
        thumb = _thumbnail(path)
        if thumb is not None:
            offset = (
                x + (THUMB_SIZE[0] - thumb.width) // 2,
                y + (THUMB_SIZE[1] - thumb.height) // 2,
            )
            sheet.paste(thumb, offset)
        label = _label(path.name, font, cell_w)
        text_x = x + (cell_w - int(_width(label, font))) // 2
        _draw_text(draw, (text_x, y + THUMB_SIZE[1] + 6), label, font, TEXT_COLOR)
        lines = wrapped.get(path)
        if lines:
            marked = path not in plain
            if marked:
                draw.rectangle(
                    (x, y, x + THUMB_SIZE[0] - 1, y + THUMB_SIZE[1] - 1),
                    outline=NOTE_COLOR,
                    width=NOTE_FRAME,
                )
            for i, text in enumerate(lines):
                note_x = x + (cell_w - int(_width(text, font))) // 2
                _draw_text(
                    draw,
                    (note_x, y + THUMB_SIZE[1] + LABEL_HEIGHT + i * NOTE_HEIGHT),
                    text,
                    font,
                    NOTE_COLOR if marked else TEXT_COLOR,
                )
    return sheet


def write_contact_sheet(
    jpegs: Sequence[Path],
    photos_dir: Path,
    now: datetime | None = None,
    written: list[Path] | None = None,
    notes: Mapping[Path, str] | None = None,
    plain: Collection[Path] = (),
) -> list[Path]:
    """Write the contact sheet(s) of `jpegs` into `photos_dir` (atomically).

    Up to SHEET_MAX_PICTURES pictures make one sheet; more are split, in name
    order, into "Teil 1", "Teil 2", ... Each part is appended to `written` as
    soon as it is on disk, so a caller still knows the finished parts when a
    later one fails. `notes` mark pictures worth checking, except those in
    `plain` (see render_sheet).
    """
    ordered = sorted(jpegs, key=lambda p: (p.name.casefold(), p.name))
    chunks = [
        ordered[i : i + SHEET_MAX_PICTURES]
        for i in range(0, len(ordered), SHEET_MAX_PICTURES)
    ]
    stamp = now or datetime.now()
    written = [] if written is None else written
    for number, chunk in enumerate(chunks, start=1):
        sheet = render_sheet(chunk, notes, plain)
        buffer = io.BytesIO()
        sheet.save(buffer, format="JPEG", quality=QUALITY)
        data = buffer.getvalue()
        del sheet, buffer
        part = number if len(chunks) > 1 else None
        target = sheet_path(photos_dir, stamp, part)

        def write(tmp: Path, data: bytes = data) -> None:
            tmp.write_bytes(data)

        atomic_write(target, write, create_parents=False, exclusive=True)
        log.info("Contact sheet: %s (%d pictures)", target.name, len(chunk))
        written.append(target)
    return written
