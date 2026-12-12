"""Batch orchestration: analyse every file, decide per roll, render, archive."""

import errno
import hashlib
import logging
import os
import re
import secrets
import shutil
import stat
import sys
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import dataclass, field, replace
from datetime import datetime
from functools import partial
from pathlib import Path

from real_fast_filmlab import paths
from real_fast_filmlab.cli_text import CONSOLE_ARGS
from real_fast_filmlab.config import Config
from real_fast_filmlab.core.analyzer import (
    ASPECTS,
    EMPTY_LOOK_SAMPLE,
    Film,
    FrameAnalysis,
    SlideCheck,
    analyze,
)
from real_fast_filmlab.core.crossover import EMPTY_SAMPLE
from real_fast_filmlab.core.geometry import FrameGeometry, given_frame
from real_fast_filmlab.core.metadata import CROP_REASON_MARKER
from real_fast_filmlab.core.rolls import (
    ExposureFinding,
    FrameReview,
    RollDecision,
    decide,
    exposure_findings,
    keystone_finding,
    review_frames,
)
from real_fast_filmlab.exceptions import (
    DevelopedInputError,
    EncodeError,
    FolderError,
    RawLoadError,
    SlideFilmError,
    UnsupportedRawError,
)
from real_fast_filmlab.fileio import crop_file, flatfield, raw_loader
from real_fast_filmlab.fileio.atomic import (
    TEMP_MARKER,
    OutputId,
    candidate_names,
    content_digest,
    handle_digest,
    output_id,
    output_id_of,
    place_exclusive,
    remove_outputs,
    rename_exclusive,
    verified_id,
)
from real_fast_filmlab.fileio.exiftool import ExifTool
from real_fast_filmlab.fileio.lock import folder_lock
from real_fast_filmlab.service import pending
from real_fast_filmlab.service.contact_sheet import write_contact_sheet
from real_fast_filmlab.service.render import OutputPaths, assign_outputs, render
from real_fast_filmlab.service.settle import settled_files
from real_fast_filmlab.system import automatic_workers

log = logging.getLogger(__name__)

ERROR_DIR = "_Fehler"
LOCK_DIR = "locks"  # app data: locks for folders whose drive cannot lock
NAME_ATTEMPTS = 5  # output names tried when others take them meanwhile
STALE_TEMP_SECONDS = 3600.0
# leftovers of interrupted writes, by their exact names: ours
# (`.<name>.tmp.<pid>.<8 hex digits>` with at most one extension: atomic_write
# and the archive copy) and exiftool's -overwrite_original. Anything else
# that only looks temporary may be somebody's original and is never deleted.
STALE_TEMP_NAMES = (
    re.compile(rf"\..+{re.escape(TEMP_MARKER)}[0-9]+\.[0-9a-f]{{8}}(\.[^.]+)?"),
    re.compile(r".+_exiftool_tmp"),
)
# the hidden copy on its way into the archive, `<name>` being the RAW's name
ARCHIVE_TEMP_NAME = re.compile(
    rf"\.(?P<name>.+){re.escape(TEMP_MARKER)}[0-9]+\.[0-9a-f]{{8}}"
)
DISK_FULL_ERRNOS = frozenset({errno.ENOSPC, getattr(errno, "EDQUOT", errno.ENOSPC)})
# copystat refused by file systems without permissions (FAT, some shares)
STAT_UNSUPPORTED_ERRNOS = frozenset(
    {errno.EPERM, errno.ENOTSUP, getattr(errno, "EOPNOTSUPP", errno.ENOTSUP)}
)
# the device behind a folder vanished (unplugged, unmounted): stops the batch
DEVICE_GONE_ERRNOS = frozenset(
    code
    for code in (getattr(errno, "ENXIO", None), getattr(errno, "ENODEV", None))
    if code is not None
)
# a file, folder or drive vanished while the batch ran: not the file's fault;
# a lone ENOENT stops the batch only if a configured folder is gone
DRIVE_GONE_ERRNOS = DEVICE_GONE_ERRNOS | {errno.ENOENT}
# OS errors behind an unreadable RAW that are not the file's fault
READ_ENVIRONMENT_ERRNOS = (
    DISK_FULL_ERRNOS
    | DRIVE_GONE_ERRNOS
    | {
        errno.EIO,
        errno.EACCES,
        errno.EPERM,
        errno.EROFS,
    }
)
DRIVE_GONE_REASON = (
    "Ordner oder Laufwerk nicht mehr erreichbar – "  # noqa: RUF001  # German typographic dash is intended
    "ist das Laufwerk angeschlossen?"
)
EXPOSURE_HINTS: dict[ExposureFinding, str] = {
    "under": (
        "Die Scans sind dunkel belichtet (der Filmrand nutzt weniger als ein "
        "Achtel des Sensorbereichs): länger belichten verringert das Bildrauschen."
    ),
    "over": (
        "Die Scans sind zu hell belichtet (der Filmrand ist übersteuert): "
        "kürzer belichten, sonst stimmen die Farben nicht."
    ),
}
KEYSTONE_HINT = (
    "Gegenüberliegende Bildkanten sind nicht parallel (um etwa {degrees:.1f}°): "
    "Die Kamera steht nicht genau senkrecht über dem Film."
)
FLATFIELD_MISFIT_HINT = (
    "Die Flat-Field-Referenz hat ein anderes Seitenverhältnis als {count} der "
    "Scans (andere Kamera oder Kamera gedreht): Diese Bilder wurden ohne sie "
    "entwickelt."
)
SLIDE_REASON = (
    "Das Bild sieht nach einem Dia aus: Sein Dichteumfang ist größer als der "
    "eines Farbnegativs. Dias werden nicht unterstützt; entwickelt werden nur "
    "Negative. Ist es doch ein Negativ, entwickelt es die Einstellung "
    "slide_reject = false (mit einem Hinweis statt der Abweisung). "
    "Schwarzweiß-Negative gehören in den Ordner für Schwarzweißfilm: Dort "
    "gibt es diese Prüfung nicht."
)
# technical line of the reason file and the console: the measured values
SLIDE_DETAIL = (
    "sieht nach einem Dia aus (Dichteumfang in Rot {red_range}, "
    "Grenze {limit}{mask}); Dias werden nicht unterstützt"
)
SLIDE_HINT = (
    "{names} {verb} nach einem Dia aus (großer Dichteumfang) und {aux} trotzdem "
    "als Negativ entwickelt: bitte prüfen. Dias werden nicht unterstützt."
)
SOURCE_CHANGED_REASON = (
    "Die Datei wurde während des Verschiebens verändert oder durch eine andere "
    "ersetzt. Sie bleibt im Eingangsordner; das zuvor gesicherte Original "
    "liegt im Zielordner."
)
COPY_DIFFERS_REASON = (
    "Die Kopie stimmt nicht mit dem Original überein oder ließ sich nicht "
    "prüfen. Das Original bleibt im Eingangsordner."
)
NOT_SAVED_REASON = (
    "Die Datei wurde beim Verschieben ersetzt oder war nicht mehr lesbar und "
    "ließ sich nicht vollständig sichern. Was jetzt im Eingangsordner liegt, "
    "bleibt unangetastet. Im Zielordner kann eine unvollständige oder "
    "versteckte Kopie liegen: dort nichts löschen, bevor das Original von der "
    "Speicherkarte oder Sicherung neu geholt ist."
)
SLIDE_HINT_NAMES = 3  # file names a hint lists before it counts the rest
# contact sheet: why a picture deserves a look
NOTE_CROP_UNCERTAIN = "Beschnitt unsicher"
NOTE_CROP_FROM_ROLL = "Beschnitt aus der Rolle"
NOTE_FORMAT_UNSURE = "Beschnitt unsicher: {own} erkannt, Rolle hat {roll}"
NOTE_FORMAT_FROM_ROLL = "Beschnitt aus der Rolle: {roll} statt {own}"
NOTE_SIZE_ODD = "Bildgröße anders als die Rolle"
UNSURE_CROP_HINTS = (
    "Bei einem Bild ist der Beschnitt unsicher: bitte prüfen (im Kontaktabzug "
    "orange markiert).",
    "Bei {count} Bildern ist der Beschnitt unsicher: bitte prüfen (im "
    "Kontaktabzug orange markiert).",
)
NOTE_BASE_FROM_ROLL = "Filmbasis aus der Rolle"
NOTE_FILE_CROP = "Zuschnitt aus Datei übernommen"
BAD_CROP_HINTS = (
    "Bei einem Bild war der Zuschnitt aus der Datei unbrauchbar: Es wurde "
    "automatisch zugeschnitten.",
    "Bei {count} Bildern war der Zuschnitt aus der Datei unbrauchbar: Sie "
    "wurden automatisch zugeschnitten.",
)
OWN_OUTPUT_REASON = (
    "Die Datei ist ein Bild, das dieses Programm schon entwickelt hat, kein "
    "Scan eines Negativs."
)
NOTE_SLIDE = "Dia?"
# the folder says what the film is; the picture looks like the other kind
NOTE_LOOKS_COLOUR = "sieht farbig aus"
NOTE_LOOKS_BW = "sieht schwarzweiß aus"
BUSY_MESSAGE = "Der Dienst verarbeitet gerade – bitte später erneut versuchen."  # noqa: RUF001  # German typographic dash is intended


@dataclass
class BatchResult:
    """Outcome of one batch; `busy` = skipped because another batch runs.

    `failed` lists every failure with its plain German reason (the technical
    one is in the log); `kept` the failed files left in Negative
    because the cause was not the file itself (disk full, permissions, memory),
    `problem` the plain German reason of the first of them (of a vanished
    folder/drive, if that stopped the batch) and `stopped` whether a full disk
    or a vanished folder/drive ended the batch early (the rest stays
    untouched); `disk_full` tells a full disk apart. RAWs deleted mid-run are
    skipped and appear in none of the lists.
    `jpegs` are the JPEGs this batch wrote, `contact_sheets` its contact sheet(s).
    `hints` are plain German remarks about the scans as a whole (exposure,
    how many crops are uncertain, pictures that may be slides); `notes` name,
    per JPEG, what the roll, an uncertain crop or the slide check decided, for
    the contact sheet; a note in `plain_notes` only informs (a crop taken
    from the file) and marks nothing to check. `folder` is the name of the
    Negative folder as the messages show it.
    """

    succeeded: list[Path] = field(default_factory=list)
    failed: list[tuple[Path, str]] = field(default_factory=list)
    busy: bool = False
    kept: list[Path] = field(default_factory=list)
    problem: str | None = None
    stopped: bool = False
    disk_full: bool = False
    jpegs: list[Path] = field(default_factory=list)
    contact_sheets: list[Path] = field(default_factory=list)
    hints: list[str] = field(default_factory=list)
    notes: dict[Path, str] = field(default_factory=dict)
    plain_notes: set[Path] = field(default_factory=set)
    folder: str = "Negative"


def merge_results(results: Sequence[BatchResult]) -> BatchResult:
    """The outcome of one run over several input folders, as one result.

    `busy` only if a folder was skipped as busy and no folder did anything;
    `folder` is the first one with a failure (its `_Fehler` is the one to
    look into), else the first.
    """
    merged = BatchResult()
    if not results:
        return merged
    for result in results:
        merged.succeeded += result.succeeded
        merged.failed += result.failed
        merged.kept += result.kept
        merged.jpegs += result.jpegs
        merged.contact_sheets += result.contact_sheets
        merged.hints += [hint for hint in result.hints if hint not in merged.hints]
        merged.notes.update(result.notes)
        merged.plain_notes |= result.plain_notes
        merged.problem = merged.problem or result.problem
        merged.stopped = merged.stopped or result.stopped
        merged.disk_full = merged.disk_full or result.disk_full
    merged.busy = any(r.busy for r in results) and not (
        merged.succeeded or merged.failed
    )
    with_failure = next((r for r in results if r.failed), results[0])
    merged.folder = with_failure.folder
    return merged


def problem_message(result: BatchResult) -> str | None:
    """Plain German text about failures that were not the files' fault."""
    if result.problem is None:
        return None
    done = len(result.succeeded)
    photos = "Foto" if done == 1 else "Fotos"
    if result.stopped:
        return (
            f"{result.problem} Verarbeitung angehalten: {done} {photos} fertig, "
            f"die übrigen Negative bleiben im Ordner „{result.folder}“."
        )
    count = len(result.kept)
    noun = "Negativ bleibt" if count == 1 else "Negative bleiben"
    return (
        f"{result.problem} {count} {noun} unverändert im Ordner „{result.folder}“; "
        f"{done} {photos} fertig."
    )


def list_inputs(negative_dir: Path) -> list[Path]:
    """RAW files directly in `negative_dir`; hidden/AppleDouble files ignored."""
    return sorted(
        p
        for p in negative_dir.iterdir()
        if p.is_file() and not p.name.startswith(".") and is_input(p)
    )


def is_input(path: Path) -> bool:
    """True for a file with the name of a RAW."""
    return path.suffix.lower() in raw_loader.RAW_EXTENSIONS


def list_arrivals(negative_dir: Path) -> list[Path]:
    """The RAW files and their sidecars: what has to be complete before a run.

    A sidecar is copied into the folder along with its RAW; a run that
    starts between the two would miss the crop it holds.
    """
    inputs = list_inputs(negative_dir)
    sidecars = (crop_file.sidecar(path) for path in inputs)
    return sorted({*inputs, *(s for s in sidecars if s is not None)})


def move_sidecar(raw: Path, moved: Path) -> None:
    """Send the sidecar of `raw` after it: next to `moved`, under its name.

    The sidecar belongs to the RAW; a failure to move it is logged and
    changes nothing else.
    """
    beside = crop_file.sidecar(raw)
    if beside is None:
        return
    try:
        move_exclusive(beside, moved.parent, moved.stem + beside.suffix)
    except OSError as exc:
        log.warning("Sidecar %s could not be moved: %s", beside.name, exc)


def unique_destination(directory: Path, name: str) -> Path:
    """`directory/name`, or `stem_2.ext`, `stem_3.ext`, ... if taken.

    Only a look: the name is not reserved (see move_exclusive).
    """
    for candidate in candidate_names(directory, name):
        if not candidate.exists():
            return candidate
    raise AssertionError("unreachable")  # pragma: no cover


def technical_reason(exc: BaseException) -> str:
    """Exception text for logs and the technical line of the reason file."""
    return str(exc) or type(exc).__name__


def _cause_chain(exc: BaseException) -> Iterator[BaseException]:
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        yield current
        current = current.__cause__ or current.__context__


def plain_reason(exc: BaseException) -> str:
    """Plain German explanation of a failure (cause chain included)."""
    for current in _cause_chain(exc):
        if isinstance(current, UnsupportedRawError):
            return (
                "Die Datei stammt von einer Kamera ohne Farbfilter "
                "(Monochrom-Sensor); solche RAW-Dateien werden nicht unterstützt."
            )
        if isinstance(current, SlideFilmError):
            return SLIDE_REASON
        if isinstance(current, DevelopedInputError):
            return OWN_OUTPUT_REASON
        if isinstance(current, RawLoadError) and environment_failure(current) is None:
            return "Die Datei ist keine lesbare RAW-Datei oder beschädigt."
        if isinstance(current, MemoryError):
            return "Nicht genug Arbeitsspeicher frei."
        if isinstance(current, SourceChangedError):
            return SOURCE_CHANGED_REASON
        if isinstance(current, NotSavedError):
            return NOT_SAVED_REASON
        if isinstance(current, CopyDiffersError):
            return COPY_DIFFERS_REASON
        if isinstance(current, OSError):
            if current.errno in DISK_FULL_ERRNOS:
                return "Kein Speicherplatz mehr frei."
            if isinstance(current, PermissionError) or current.errno in (
                errno.EACCES,
                errno.EPERM,
            ):
                return "Keine Berechtigung zum Schreiben/Lesen."
            if current.errno == errno.EROFS:
                return "Der Ordner ist schreibgeschützt."
            if current.errno in DEVICE_GONE_ERRNOS:
                return DRIVE_GONE_REASON
            if current.errno == errno.EIO:
                return "Lese- oder Schreibfehler – ist das Laufwerk noch angeschlossen?"  # noqa: RUF001  # German typographic dash is intended
    return "Unerwarteter Fehler."


def environment_failure(exc: BaseException) -> BaseException | None:
    """The cause of a failure that is not the file's fault, else None.

    The file's fault (it goes to _Fehler/): a RAW that cannot be decoded, an
    image that cannot be encoded, a failed analysis. Not the file's fault
    (it stays in Negative): running out of memory and OS errors such as disk
    full, no permission, a read-only, failing or vanished volume - also when
    they are the reason a RAW could not be read (EIO, EACCES, EPERM, EROFS,
    ENOSPC, ENOENT, ENXIO, ENODEV).
    """
    for current in _cause_chain(exc):
        if isinstance(current, EncodeError):
            return None
        if isinstance(current, RawLoadError):
            cause = current.__cause__
            if isinstance(cause, MemoryError) or (
                isinstance(cause, OSError) and cause.errno in READ_ENVIRONMENT_ERRNOS
            ):
                return cause
            return None
        if isinstance(current, OSError | MemoryError):
            return current
    return None


def folder_error(path: Path, exc: OSError) -> FolderError:
    """Plain German error for a folder the batch cannot use.

    The question comes before the (possibly long) path, so a notification
    that cuts the text still shows it. The technical detail goes to the log.
    """
    log.debug("Folder %s unusable: %s", path, technical_reason(exc))
    if exc.errno in DISK_FULL_ERRNOS:
        text = f"Kein Speicherplatz mehr frei: {path}"
    elif isinstance(exc, PermissionError) or exc.errno in (errno.EACCES, errno.EPERM):
        text = f"Keine Berechtigung für den Ordner: {path}"
    elif exc.errno == errno.EROFS:
        text = f"Der Ordner ist schreibgeschützt: {path}"
    else:
        text = (
            "Ordner nicht erreichbar – ist das Laufwerk angeschlossen? "  # noqa: RUF001  # German typographic dash is intended
            f"({path})"
        )
    return FolderError(text)


def ensure_folder(path: Path) -> None:
    """Create a missing configured folder, but never missing parent folders.

    A parent that does not exist usually means an unmounted drive: creating
    the tree would put the pictures on the system disk instead.
    """
    try:
        if path.is_dir():
            return
        if not path.parent.is_dir():
            raise FileNotFoundError(
                errno.ENOENT, "parent folder does not exist", str(path.parent)
            )
        path.mkdir(exist_ok=True)
    except OSError as exc:
        raise folder_error(path, exc) from exc


def quarantine(path: Path, negative_dir: Path, exc: BaseException) -> Path:
    """Move a failed file to _Fehler/ with a plain-language reason file.

    The file is moved as into the archive (see move_exclusive). A vanished
    Negative folder is never re-created (FileNotFoundError).
    """
    error_dir = negative_dir / ERROR_DIR
    error_dir.mkdir(exist_ok=True)
    # under a free name, taken exclusively: a file that appears there in the
    # meantime is never replaced
    destination = move_exclusive(path, error_dir)
    move_sidecar(path, destination)
    _write_new(
        error_dir,
        destination.name + ".txt",
        f"{path.name} konnte nicht verarbeitet werden.\n"
        f"Grund: {plain_reason(exc)}\n"
        f"Technisch: {technical_reason(exc)}\n"
        f"Zeitpunkt: {datetime.now():%Y-%m-%d %H:%M}\n",
    )
    return destination


def _write_new(directory: Path, name: str, text: str) -> None:
    """Write `text` to a new file `name`, or `stem_2.ext`, ...: never over one."""
    for candidate in candidate_names(directory, name):
        try:
            stream = candidate.open("x", encoding="utf-8")
        except FileExistsError:
            continue
        with stream:
            stream.write(text)
        return


def remove_stale_temp_files(
    directory: Path, max_age: float = STALE_TEMP_SECONDS
) -> None:
    """Delete leftovers of interrupted writes older than `max_age`.

    Only regular files whose whole name is one of STALE_TEMP_NAMES:
    `.<name>.tmp.<pid>.<token>` with at most one extension (our temp files)
    and `<name>_exiftool_tmp` (exiftool killed while rewriting a file). A
    file that merely contains `.tmp.`, and a link, stay.
    """
    cutoff = time.time() - max_age
    try:
        entries = sorted(directory.iterdir())
    except OSError as exc:
        log.warning("Cannot remove leftover temp file %s: %s", directory.name, exc)
        return
    for path in entries:
        if not any(name.fullmatch(path.name) for name in STALE_TEMP_NAMES):
            continue
        try:
            status = path.lstat()
            if stat.S_ISREG(status.st_mode) and status.st_mtime < cutoff:
                path.unlink()
                log.info("Removed leftover temp file %s", path.name)
        except OSError as exc:
            log.warning("Cannot remove leftover temp file %s: %s", path.name, exc)


def remove_stale_archive_copies(
    archive: Path, inputs: Sequence[Path], max_age: float = STALE_TEMP_SECONDS
) -> None:
    """Delete half-made copies in the archive that lose nothing by going.

    The archive holds originals, so content decides, not name or age: a
    leftover `.<name>.tmp.<pid>.<token>` older than `max_age` goes only while
    `<name>` still waits in one of `inputs` and begins with exactly its bytes.
    Everything else stays, in particular every file named like a RAW.
    """
    cutoff = time.time() - max_age
    try:
        entries = sorted(archive.iterdir())
    except OSError as exc:
        log.warning("Cannot remove leftover temp file %s: %s", archive.name, exc)
        return
    for path in entries:
        match = ARCHIVE_TEMP_NAME.fullmatch(path.name)
        if match is None or is_input(path):
            continue
        try:
            status = path.lstat()
            if not stat.S_ISREG(status.st_mode) or status.st_mtime >= cutoff:
                continue
            if any(_is_prefix(path, folder / match["name"]) for folder in inputs):
                path.unlink()
                log.info("Removed leftover temp file %s", path.name)
        except OSError as exc:
            log.warning("Cannot remove leftover temp file %s: %s", path.name, exc)


def _is_prefix(part: Path, whole: Path) -> bool:
    """True if the file `whole` begins with all bytes of `part`; False in doubt."""
    try:
        if not whole.is_file():
            return False
        with part.open("rb") as first, whole.open("rb") as second:
            while chunk := first.read(1 << 20):
                if second.read(len(chunk)) != chunk:
                    return False
    except OSError:
        return False
    return True


class SourceChangedError(OSError):
    """The file to move is no longer the one that was secured."""


class CopyDiffersError(OSError):
    """A copy is not the original, or that cannot be told."""


class NotSavedError(OSError):
    """An original lost its name and no complete copy of it could be made."""


def move_to_archive(source: Path, archive: Path) -> Path:
    """Move `source` into `archive` under a free name; returns the new path."""
    return move_exclusive(source, archive)


def move_exclusive(source: Path, directory: Path, name: str | None = None) -> Path:
    """Move `source` into `directory` under a free name; returns the new path.

    The name is `name` (default: that of `source`) or its next free variant.

    The original is never lost and no other file is replaced or removed:

    - The name is taken exclusively, so a file somebody else puts there at
      the same moment under the same name stays. Within one drive the file
      gets a second name there (hard link) and then loses its old one;
      without hard links (exFAT, some shares) the name is reserved by an
      empty file, which the renamed original replaces.
    - Across drives the file is copied to a hidden temp name in
      `directory`, flushed and compared with the original content by
      content; only a copy that equals it gets a name (CopyDiffersError
      otherwise, the original stays where it is).
    - The old name is only removed while the new one provably holds the
      original (CopyDiffersError otherwise) and while the old one still
      names the file that was secured. If another file has it by then (a
      new scan of the same name), or the file was changed, it stays and the
      move fails with SourceChangedError; what was secured before stays in
      `directory`.
    - An original that lost its name while it was copied is saved from the
      open file under a free visible RAW name, which is never removed.
    - After a failure the new name is only given back while the original
      still has its old one. An error or interruption right after the old
      name was removed, or after the rename, therefore leaves the file in
      `directory`.
    """
    name = name or source.name
    for candidate in candidate_names(directory, name):
        try:
            os.link(source, candidate)
        except FileExistsError:
            continue  # taken: the next name
        except FileNotFoundError:
            raise  # the file or the folder is gone
        except OSError:
            break  # no hard links here, or another drive
        _release(
            source,
            still_original=partial(_same_file, source, candidate),
            undo=partial(_remove_file, candidate),
        )
        return candidate
    for candidate in candidate_names(directory, name):
        try:
            rename_exclusive(source, candidate)  # same drive: done in one step
        except FileExistsError:
            continue
        except FileNotFoundError:
            raise
        except OSError:
            break  # another drive: copy instead
        return candidate
    return _copy_exclusive(source, directory, name)


def _release(
    source: Path,
    still_original: Callable[[], bool],
    undo: Callable[[], None],
    secured: Callable[[], bool] = lambda: True,
) -> None:
    """Remove the old name `source` of a file that is secured elsewhere.

    Only while `secured()` (the new file holds the original, else
    CopyDiffersError) and `still_original()`: otherwise SourceChangedError,
    and what was secured stays. If the removal fails, `undo` gives the new name
    back, but only while the original still has its old name: after an
    interruption that came when `source` was already gone, the secured
    file is the only one and stays.
    """
    try:
        # the slow proof first: the look at `source` stays right before the removal
        if not secured():
            raise _copy_differs(source)
        if not still_original():
            raise SourceChangedError(
                errno.ESTALE,
                "changed or replaced while it was moved; left in place",
                str(source),
            )
        _remove_file(source)
    except BaseException:
        if still_original():
            undo()
        raise


def _same_file(first: Path, second: Path) -> bool:
    """True if both names provably stand for one file, or for equal content."""
    one, other = output_id(first), output_id(second)
    if one is not None and other is not None:
        return one[:2] == other[:2]
    digest = content_digest(first)  # no inode numbers here
    return digest is not None and digest == content_digest(second)


def _copy_exclusive(source: Path, directory: Path, name: str) -> Path:
    """Copy `source` into `directory`, verify the copy, then drop `source`.

    The original is held open from the start: whatever fails while another
    file has taken its name, it is saved from that handle.
    """
    token = f"{os.getpid()}.{secrets.token_hex(4)}"
    tmp = directory / f".{source.name}{TEMP_MARKER}{token}"
    handle = os.open(source, os.O_RDONLY | getattr(os, "O_BINARY", 0))
    try:
        original = output_id_of(os.fstat(handle))
        digest: bytes | None = None

        def still_original() -> bool:
            current = output_id(source)
            if original is not None and current is not None:
                return current == original
            # no inode numbers here
            return digest is not None and content_digest(source) == digest

        try:
            digest = _copy_verified(source, handle, tmp)
            if still_original():
                _copy_stat(source, tmp)
            for candidate in candidate_names(directory, name):
                try:
                    place_exclusive(tmp, candidate)
                except FileExistsError:
                    continue
                destination = candidate
                break
        except BaseException as exc:
            lost = _lost_name(source, original, handle)
            saved = _rescue(handle, source, directory, name) if lost else None
            # a temp file only goes while its bytes are still at the source
            elsewhere = (source,) if saved is None else (source, saved)
            if still_original() or any(_is_prefix(tmp, other) for other in elsewhere):
                _remove_file(tmp)  # our own name: a random token nobody else uses
            if lost and saved is None and isinstance(exc, Exception):
                raise _not_saved(source, exc) from exc
            if saved is not None and isinstance(exc, CopyDiffersError):
                raise SourceChangedError(
                    errno.ESTALE,
                    f"replaced while it was copied; saved as {saved.name}",
                    str(source),
                ) from exc
            raise
    finally:
        os.close(handle)
    # the copy as it got its name: only that file is ever taken back
    published = verified_id(destination, digest)
    _release(
        source,
        still_original,
        undo=lambda: remove_outputs({destination: published}),
        secured=lambda: content_digest(destination) == digest,
    )
    return destination


def _copy_open(handle: int, target: Path) -> None:
    """Write the file open as `handle` to the new file `target`, contents only.

    Never by name: from here on the original is on disk in `target`, whatever
    takes its name meanwhile.
    """
    with target.open("xb") as copy, open(handle, "rb", closefd=False) as original:
        original.seek(0)
        shutil.copyfileobj(original, copy, 1 << 20)


def _copy_verified(source: Path, handle: int, tmp: Path) -> bytes:
    """Copy the original open as `handle` to `tmp`; its digest.

    CopyDiffersError if the copy is not that content or the comparison is
    not possible.
    """
    _copy_open(handle, tmp)
    _sync(tmp)
    digest = handle_digest(handle)
    if digest is None or content_digest(tmp) != digest:
        raise _copy_differs(source)
    return digest


def _lost_name(source: Path, original: OutputId | None, handle: int) -> bool:
    """True if the open original may no longer be the file named `source`.

    False while its folder is gone too: the drive vanished, not the name.
    """
    if not source.parent.is_dir():
        return False
    current = output_id(source)
    if original is not None and current is not None:
        return current[:2] != original[:2]
    try:  # no inode numbers here: the content tells
        with source.open("rb") as named:
            digest = hashlib.file_digest(named, "blake2b").digest()
    except OSError:
        return True
    return digest != handle_digest(handle)


def _rescue(handle: int, source: Path, directory: Path, name: str) -> Path | None:
    """Save the open original under a free visible name; the name if complete.

    The file is its own from the first byte and is never removed: it may be
    the only copy left, even when it is incomplete. A failure is logged and
    not raised, another error is already on its way.
    """
    log.warning("%s was replaced while it was copied; saving it", source.name)
    try:
        for candidate in candidate_names(directory, name):
            try:
                copy = candidate.open("xb")
            except FileExistsError:
                continue
            with copy, open(handle, "rb", closefd=False) as original:
                original.seek(0)
                shutil.copyfileobj(original, copy)
                copy.flush()
                os.fsync(copy.fileno())
            expected = handle_digest(handle)
            if expected is not None and content_digest(candidate) == expected:
                return candidate
            log.error("Saved copy %s could not be checked; kept", candidate.name)
            return None
    except OSError as exc:
        log.error("Saving %s failed: %s; what was written is kept", source.name, exc)
    return None


def _not_saved(source: Path, cause: Exception) -> NotSavedError:
    """The failure to report; the errno of `cause` still stops a batch."""
    code = cause.errno if isinstance(cause, OSError) else None
    return NotSavedError(
        code or errno.EIO,
        "replaced while it was copied and not saved completely",
        str(source),
    )


def _copy_differs(source: Path) -> CopyDiffersError:
    return CopyDiffersError(
        errno.EIO, "the copy is not the original; left in place", str(source)
    )


def _sync(path: Path) -> None:
    """Force the file's data to the disk."""
    with path.open("rb+") as handle:
        os.fsync(handle.fileno())


def _copy_stat(source: Path, target: Path) -> None:
    """Copy times and mode (read-only included) where the file system can.

    File systems without permissions (FAT, some network shares) refuse
    chmod; the copy is still complete, so that is only logged.
    """
    try:
        shutil.copystat(source, target)
    except OSError as exc:
        if exc.errno not in STAT_UNSUPPORTED_ERRNOS:
            raise
        log.debug("Times/permissions not copied to %s: %s", target.name, exc)


def _remove_file(path: Path) -> None:
    """Delete `path` if it exists, also when it is read-only on Windows.

    Windows refuses to delete a read-only file: the attribute is cleared
    only if it is set, and restored if the file still cannot be deleted.
    """
    try:
        path.unlink(missing_ok=True)
    except PermissionError:
        if sys.platform != "win32":
            raise
        mode = path.stat().st_mode
        if mode & stat.S_IWRITE:
            raise  # not read-only: something else holds the file
        path.chmod(mode | stat.S_IWRITE)
        try:
            path.unlink()
        except BaseException:
            path.chmod(mode)  # leave the file as it was
            raise


def worker_count(requested: int, n_files: int) -> int:
    """Explicit request, else min(CPUs, half the RAM / 4 GiB, files)."""
    if requested > 0:
        return max(1, min(requested, n_files))
    return max(1, min(automatic_workers(), n_files))


def run_batch(
    cfg: Config,
    files: Sequence[Path] | None = None,
    *,
    stop: threading.Event | None = None,
    film: Film = "color",
) -> BatchResult:
    """Process `files` (default: everything in the input folder) in two passes.

    `film` names the input folder and what its scans are (Config.inputs):
    colour negatives or black-and-white negatives. The folder decides how
    they are developed; nothing is guessed from the pictures.
    Only one batch per Negative folder runs at a time (lock file); a second
    one returns at once with `busy=True` and touches nothing.
    Without `files` the batch takes the complete files only: while files are
    still being copied it waits until nothing has changed for
    `settle_seconds`. Outputs left by an interrupted run are removed first.
    Once `stop` is set no further file is started; the files in work are
    finished and the rest stays untouched in Negative.
    Raises FolderError when a folder is missing (and cannot be created
    without creating its parents), unreachable or not writable.
    """
    _colour, archive, photos = cfg.require_dirs()
    negative = cfg.input_dir(film)
    for directory in (negative, archive, photos):
        ensure_folder(directory)
    with ExitStack() as stack:
        try:
            acquired = stack.enter_context(
                folder_lock(negative, fallback_dir=paths.data_dir() / LOCK_DIR)
            )
        except OSError as exc:
            raise folder_error(negative, exc) from exc
        if not acquired:
            log.info("Another batch is processing %s; skipped", negative)
            return BatchResult(busy=True)
        remove_stale_temp_files(photos)
        remove_stale_archive_copies(archive, [folder for _, folder in cfg.inputs()])
        pending.recover(negative, photos)
        try:
            # files listed before the lock was taken may be gone (another
            # batch's work)
            todo = (
                [
                    path
                    for path in settled_files(
                        lambda: list_arrivals(negative), cfg.settle_seconds, stop=stop
                    )
                    if is_input(path)
                ]
                if files is None
                else [p for p in files if p.exists()]
            )
        except OSError as exc:
            raise folder_error(negative, exc) from exc
        result = _run_locked(cfg, negative, archive, photos, todo, stop, film)
        result.folder = negative.name
        if cfg.contact_sheet and result.jpegs:
            try:
                write_contact_sheet(
                    result.jpegs,
                    photos,
                    written=result.contact_sheets,
                    notes=result.notes,
                    plain=result.plain_notes,
                )
            except Exception:  # the pictures are done; the sheet is an extra
                log.warning("Contact sheet could not be written", exc_info=True)
        return result
    raise AssertionError("unreachable")  # pragma: no cover


def _run_locked(
    cfg: Config,
    negative: Path,
    archive: Path,
    photos: Path,
    todo: list[Path],
    external_stop: threading.Event | None = None,
    film: Film = "color",
) -> BatchResult:
    result = BatchResult()
    if not todo:
        return result
    exiftool = ExifTool.locate(cfg.exiftool_path)
    if not exiftool.available:
        log.warning("exiftool not found - outputs will carry no camera metadata")
    workers = worker_count(cfg.parallel_jobs, len(todo))
    settings = cfg.analyzer_settings(film)
    folders = (negative, archive, photos)
    log.info("Analysing %d file(s) with %d worker(s)", len(todo), workers)
    # set when a full disk or a vanished folder ends the batch: the files not
    # started yet stay untouched in Negative
    stop = threading.Event()

    def halted() -> bool:
        return stop.is_set() or (external_stop is not None and external_stop.is_set())

    frames: dict[Path, FrameGeometry] = {}  # the roll's frame replaces the own

    misfits: set[Path] = set()  # scans the flat field does not fit
    # the crop that came with the file (None: none), and the files whose
    # crop gives no picture
    given: dict[Path, FrameGeometry | None] = {}
    bad_crops: set[Path] = set()

    def analyse(path: Path) -> FrameAnalysis | None:
        if halted():
            return None
        if crop_file.own_output(path):
            raise DevelopedInputError(f"{path.name} was developed by this program")
        raw = raw_loader.load(path, half_size=True)
        if not flatfield.fits(cfg.flatfield, raw.rgb.shape):
            misfits.add(path)
        flatfield.apply(raw, cfg.flatfield)
        if path not in given:
            given[path] = _given_frame(
                path, raw.rgb.shape[:2], settings.aspect_tol, bad_crops
            )
        analysis = analyze(
            raw.rgb,
            settings,
            raw.xyz_to_cam,
            raw.exposure,
            frame=frames.get(path) or given.get(path),
        )
        if analysis.positive and cfg.slide_reject:
            raise SlideFilmError(_slide_detail(analysis.slide, settings.slide_range))
        return analysis

    analyses: dict[Path, FrameAnalysis] = {}

    def analyse_all(paths: Sequence[Path]) -> None:
        for path, outcome in _parallel(workers, analyse, paths):
            if isinstance(outcome, Exception):
                analyses.pop(path, None)
                _record_failure(result, path, folders, outcome)
                if result.stopped:
                    stop.set()
            elif outcome is not None:
                analyses[path] = outcome

    analyse_all(todo)
    if result.stopped or halted():
        return _finish_log(result)
    ordered = [p for p in todo if p in analyses]
    roll_settings = cfg.roll_settings()
    # what the roll says about each frame's own crop
    reviews: dict[Path, FrameReview] = dict(
        zip(
            ordered,
            review_frames([analyses[p] for p in ordered], roll_settings),
            strict=True,
        )
    )
    frames.update((p, r.geometry) for p, r in reviews.items() if r.geometry)
    if frames:
        # white point, colour/BW, crossover and look belong to the final crop
        log.info("Measuring %d file(s) again in the roll's frame", len(frames))
        analyse_all(list(frames))
        if result.stopped or halted():
            return _finish_log(result)
        ordered = [p for p in ordered if p in analyses]
    decisions = dict(
        zip(
            ordered,
            decide(
                [analyses[p] for p in ordered],
                roll_settings,
                [frames.get(p) for p in ordered],
            ),
            strict=True,
        )
    )
    result.hints = [
        EXPOSURE_HINTS[finding]
        for finding in exposure_findings(
            [analyses[p] for p in ordered], [decisions[p] for p in ordered]
        )
    ]
    keystone = keystone_finding([analyses[p] for p in ordered])
    if keystone is not None:
        result.hints.append(KEYSTONE_HINT.format(degrees=keystone))
    if misfits:
        result.hints.append(FLATFIELD_MISFIT_HINT.format(count=len(misfits)))
    unusable = len(bad_crops & set(ordered))
    if unusable:
        result.hints.append(BAD_CROP_HINTS[unusable > 1].format(count=unusable))
    slide_hint = _slide_hint(
        [p.name for p in ordered if analyses[p].slide.verdict != "negative"]
    )
    if slide_hint is not None:
        result.hints.append(slide_hint)
    for hint in result.hints:
        log.warning("%s", hint)
    # the crossover and look samples are only needed by decide
    analyses = {
        p: replace(a, density_sample=EMPTY_SAMPLE, look_sample=EMPTY_LOOK_SAMPLE)
        for p, a in analyses.items()
    }
    taken_names: set[str] = set()
    names_lock = threading.Lock()  # a file in work may need another name
    outputs = dict(
        zip(
            ordered,
            assign_outputs(
                [p.stem for p in ordered], photos, cfg.dng, cfg.tiff, taken_names
            ),
            strict=True,
        )
    )

    def finish(path: Path) -> str | None:
        if halted():
            return None  # left untouched in Negative
        # writing into a vanished folder would recreate it (on the system
        # disk instead of the unplugged drive)
        for folder in folders:
            if not folder.is_dir():
                raise FileNotFoundError(
                    errno.ENOENT, "folder or drive gone", str(folder)
                )
        for attempt in range(NAME_ATTEMPTS):
            targets = outputs[path]
            written: dict[Path, OutputId | None] = {}

            def wrote(
                output: Path,
                identity: OutputId | None,
                written: dict[Path, OutputId | None] = written,
            ) -> None:
                written[output] = identity
                if identity is not None:  # without it the file is never removed
                    pending.add(path, output, identity)

            pending.mark(path)
            try:
                description = render(
                    path, analyses[path], decisions[path], cfg, targets, exiftool, wrote
                )
                try:
                    archived = move_to_archive(path, archive)
                except BaseException:
                    remove_outputs(written)  # only what still is ours
                    raise
                move_sidecar(path, archived)
            except FileExistsError:
                # render removed what it wrote and still was its own; a
                # target that exists now is somebody else's
                pending.clear(path)
                if attempt + 1 == NAME_ATTEMPTS or not _outputs_left(targets):
                    raise
                log.info("%s: output name taken meanwhile; another one", path.name)
                with names_lock:
                    [outputs[path]] = assign_outputs(
                        [path.stem], photos, cfg.dng, cfg.tiff, taken=taken_names
                    )
                continue
            except BaseException:
                if not any(_exists(output) for output in written):
                    pending.clear(path)  # nothing left a later run must remove
                raise
            pending.clear(path)
            return description
        raise AssertionError("unreachable")  # pragma: no cover

    unsure = 0  # pictures written with a crop that is not confident
    for path, rendered in _parallel(workers, finish, ordered):
        if isinstance(rendered, Exception):
            _record_failure(result, path, folders, rendered)
            if result.stopped:
                stop.set()
        elif rendered is not None:
            result.succeeded.append(path)
            result.jpegs.append(outputs[path].jpeg)
            note = _review_note(analyses[path], decisions[path], reviews[path])
            if note:
                result.notes[outputs[path].jpeg] = note
                if note == NOTE_FILE_CROP:
                    result.plain_notes.add(outputs[path].jpeg)
            line = rendered.split(CROP_REASON_MARKER)[0]
            if _crop_unsure(analyses[path], decisions[path]):
                unsure += 1
                # developed, but not "OK": somebody has to look at the crop
                log.warning("CHECK %s - %s", path.name, line)
            else:
                log.info("OK %s - %s", path.name, line)
    if unsure:
        hint = UNSURE_CROP_HINTS[unsure > 1].format(count=unsure)
        result.hints.append(hint)
        log.warning("%s", hint)
    return _finish_log(result)


def _crop_unsure(analysis: FrameAnalysis, decision: RollDecision) -> bool:
    """True if the crop finally used is not a confident one."""
    return not (decision.geometry or analysis.geometry).confident


def _review_note(
    analysis: FrameAnalysis, decision: RollDecision, review: FrameReview
) -> str:
    """What the contact sheet says under a picture worth checking, or "".

    `review`: what the roll found about the frame's own crop.
    """
    parts: list[str] = []
    formats = {"own": review.own_format, "roll": review.roll_format}
    if review.finding == "format unsure":
        parts.append(NOTE_FORMAT_UNSURE.format(**formats))
    elif _crop_unsure(analysis, decision):
        parts.append(NOTE_CROP_UNCERTAIN)
    elif review.finding == "roll format":
        parts.append(NOTE_FORMAT_FROM_ROLL.format(**formats))
    elif decision.geometry is not None:
        parts.append(NOTE_CROP_FROM_ROLL)
    elif review.finding == "size differs":
        parts.append(NOTE_SIZE_ODD)
    if (decision.geometry or analysis.geometry).given:
        parts.append(NOTE_FILE_CROP)
    if decision.fallback_applied:
        parts.append(NOTE_BASE_FROM_ROLL)
    if analysis.slide.verdict != "negative":
        parts.append(NOTE_SLIDE)
    if analysis.is_bw and analysis.tint == "colour":
        parts.append(NOTE_LOOKS_COLOUR)
    elif not analysis.is_bw and analysis.tint == "none":
        parts.append(NOTE_LOOKS_BW)
    return ", ".join(parts)


def _given_frame(
    path: Path, shape: tuple[int, int], tolerance: float, unusable: set[Path]
) -> FrameGeometry | None:
    """The frame of the crop that came with `path`, for an image of `shape`.

    None if the file brings no crop, or one that gives no picture (empty,
    outside the image, no numbers): that is logged, the file is added to
    `unusable`, and the picture is cropped automatically.
    """
    frame = None
    try:
        crop = crop_file.read(path)
    except crop_file.CropUnusableError as exc:
        log.debug("%s: %s", path.name, exc)
    else:
        if crop is None:
            return None
        corners = (crop.top, crop.left, crop.bottom, crop.right)
        frame = given_frame(corners, crop.angle, shape, ASPECTS, tolerance)
    if frame is None:
        unusable.add(path)
        log.warning(
            "%s: the crop stored with the file is not usable; cropped automatically",
            path.name,
        )
        return None
    log.info("%s: crop taken from the file", path.name)
    return frame


def _slide_detail(check: SlideCheck, limit: float) -> str:
    """The measured values behind a rejected slide, in German."""
    mask = "" if check.mask is None else f", Orangemaske {_german(check.mask)}"
    return SLIDE_DETAIL.format(
        red_range=_german(check.red_range), limit=_german(limit), mask=mask
    )


def _german(value: float) -> str:
    """A density with two decimals and a decimal comma."""
    return f"{value:.2f}".replace(".", ",")


def _slide_hint(names: Sequence[str]) -> str | None:
    """Plain German remark naming the pictures developed despite a doubt."""
    if not names:
        return None
    listed = ", ".join(names[:SLIDE_HINT_NAMES])
    more = len(names) - SLIDE_HINT_NAMES
    if more > 0:
        listed += f" und {more} weitere"
    one = len(names) == 1
    return SLIDE_HINT.format(
        names=listed,
        verb="sieht" if one else "sehen",
        aux="wurde" if one else "wurden",
    )


def _finish_log(result: BatchResult) -> BatchResult:
    if result.stopped:
        log.error("Batch stopped: %s", result.problem)
    log.info(
        "Batch finished: %d developed, %d failed",
        len(result.succeeded),
        len(result.failed),
    )
    return result


def _parallel[T, R](
    workers: int, fn: Callable[[T], R], items: Sequence[T]
) -> Iterator[tuple[T, R | Exception]]:
    def safe(item: T) -> R | Exception:
        try:
            return fn(item)
        except Exception as exc:  # isolate per-file failures; logged by the caller
            log.debug("failure while processing %s", item, exc_info=True)
            return exc

    if workers <= 1:
        for item in items:
            yield item, safe(item)
        return
    with ThreadPoolExecutor(max_workers=workers) as pool:
        yield from zip(items, pool.map(safe, items), strict=True)


def _record_failure(
    result: BatchResult, path: Path, folders: Sequence[Path], exc: Exception
) -> None:
    """Quarantine a bad file; leave it in place if the cause lies elsewhere.

    `folders` are negative, archive and photos. A full disk, a vanished
    device (ENXIO, ENODEV) or a configured folder that is no longer a
    directory stops the batch (a vanished folder or device: with the drive
    message as `problem`). A RAW that no longer exists while all folders are
    there (deleted mid-run) is skipped: neither failed nor kept.
    """
    negative = folders[0]
    reason, plain = technical_reason(exc), plain_reason(exc)
    folder_gone = _folder_gone(folders)
    cause = environment_failure(exc)
    if cause is None and folder_gone:
        # whatever failed, it failed while a folder or drive was gone: not the
        # file's fault, and _Fehler must not be created in place of the drive
        cause = exc
    errno_ = cause.errno if isinstance(cause, OSError) else None
    if errno_ == errno.ENOENT and not folder_gone and not path.exists():
        log.info("SKIPPED %s - no longer in %s", path.name, negative)
        return
    result.failed.append((path, plain))
    if cause is not None:
        result.kept.append(path)
        if result.stopped:
            pass  # the first stop cause wins: problem and disk_full stay
        elif errno_ in DISK_FULL_ERRNOS:
            result.stopped = result.disk_full = True
        elif errno_ in DEVICE_GONE_ERRNOS or folder_gone:
            result.stopped = True
            result.problem = DRIVE_GONE_REASON  # the reason the batch stopped
        if result.problem is None:
            result.problem = plain
        log.error(
            "FAILED %s - %s (left in %s)",
            path.name,
            reason,
            negative,
            extra={CONSOLE_ARGS: (path.name, plain, negative)},
        )
        return
    log.error(
        "FAILED %s - %s", path.name, reason, extra={CONSOLE_ARGS: (path.name, plain)}
    )
    try:
        quarantine(path, negative, exc)
    except Exception:  # one bad file must never stop the batch
        log.error("could not move %s to %s", path.name, ERROR_DIR, exc_info=True)


def _folder_gone(folders: Sequence[Path]) -> bool:
    """True if one of the configured folders is no longer a directory."""
    return any(not folder.is_dir() for folder in folders)


def _output_files(outputs: OutputPaths) -> list[Path]:
    return [
        target
        for target in (outputs.dng, outputs.tiff, outputs.jpeg)
        if target is not None
    ]


def _exists(path: Path) -> bool:
    """True if `path` exists, or that cannot be told (drive gone)."""
    try:
        return path.exists()
    except OSError:
        return True


def _outputs_left(outputs: OutputPaths) -> bool:
    """True if a file has one of the output names (ours or somebody's)."""
    return any(_exists(target) for target in _output_files(outputs))
