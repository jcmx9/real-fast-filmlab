"""Batch orchestration: analyse every file, decide per roll, render, archive."""

import contextlib
import errno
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
from pathlib import Path
from typing import Literal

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
from real_fast_filmlab.core.negatives import same_negatives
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
    LinkedInputError,
    RawLoadError,
    SlideFilmError,
    UnsupportedRawError,
)
from real_fast_filmlab.fileio import crop_file, raw_loader
from real_fast_filmlab.fileio.atomic import (
    TEMP_MARKER,
    FileProof,
    OutputId,
    candidate_names,
    content_digest,
    file_proof,
    handle_digest,
    is_proven,
    output_id,
    output_id_of,
    place_exclusive,
    remove_outputs,
    rename_exclusive,
    sync_folder,
    sync_to_disk,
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
# the hidden copy on its way into the archive, `<name>` being the RAW's name
ARCHIVE_TEMP_NAME = re.compile(
    rf"\.(?P<name>.+){re.escape(TEMP_MARKER)}[0-9]+\.[0-9a-f]{{8}}"
)
# the hidden name an original has while it is copied to another drive,
# `.<name>.claim.<pid>.<8 hex digits>`: it matches none of the clean-up names
CLAIM_MARKER = ".claim."
CLAIM_NAME = re.compile(
    rf"\.(?P<name>.+){re.escape(CLAIM_MARKER)}(?P<token>[0-9]+\.[0-9a-f]{{8}})"
)
APPLE_DOUBLE_MAGIC = bytes.fromhex("00051607")
RESTORED_AS = "restored_as"  # on an exception: the RAW's name after the restore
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
INPUT_REPLACED_REASON = (
    "Die Datei wurde während der Entwicklung verändert oder durch einen neuen "
    "Scan ersetzt. Sie wird beim nächsten Lauf entwickelt."
)
COPY_DIFFERS_REASON = (
    "Die Kopie stimmt nicht mit dem Original überein oder ließ sich nicht "
    "prüfen. Das Original bleibt im Eingangsordner."
)
RENAMED_NOTE = (
    " Der bisherige Name war inzwischen belegt: Das Original heißt jetzt „{name}“."
)
LINKED_INPUT_REASON = (
    "„{name}“ ist nur eine Verknüpfung, keine Datei. Bitte die Datei selbst in "
    "den Ordner kopieren."
)
SLIDE_HINT_NAMES = 3  # file names a hint lists before it counts the rest
# contact sheet: why a picture deserves a look
NOTE_CROP_UNCERTAIN = "Beschnitt prüfen \N{EN DASH} Bildgrenzen nicht sicher erkennbar"
EDGE_LABELS = {"left": "linke", "top": "obere", "right": "rechte", "bottom": "untere"}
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
    untouched); `disk_full` tells a full disk apart. `replaced` are the kept
    files that took the name of a scan in work: the next run develops them.
    RAWs deleted mid-run are skipped and appear in none of the lists.
    `jpegs` are the JPEGs this batch wrote, `contact_sheets` its contact sheet(s).
    `hints` are plain German remarks about the scans as a whole (exposure,
    how many crops are uncertain, pictures that may be slides); `notes` name,
    per sheet source, what the roll, an uncertain crop or the slide check decided, for
    the contact sheet; a note in `plain_notes` only informs (a crop taken
    from the file) and marks nothing to check. `folder` is the name of the
    Negative folder as the messages show it.
    """

    succeeded: list[Path] = field(default_factory=list)
    failed: list[tuple[Path, str]] = field(default_factory=list)
    busy: bool = False
    kept: list[Path] = field(default_factory=list)
    replaced: list[Path] = field(default_factory=list)
    problem: str | None = None
    stopped: bool = False
    disk_full: bool = False
    jpegs: list[Path] = field(default_factory=list)
    sheet_sources: list[Path] = field(default_factory=list)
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
        merged.replaced += result.replaced
        merged.jpegs += result.jpegs
        merged.sheet_sources += result.sheet_sources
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
        if isinstance(current, LinkedInputError):
            return LINKED_INPUT_REASON.format(name=current.args[0])
        if isinstance(current, DevelopedInputError):
            return OWN_OUTPUT_REASON
        if isinstance(current, RawLoadError) and environment_failure(current) is None:
            return "Die Datei ist keine lesbare RAW-Datei oder beschädigt."
        if isinstance(current, MemoryError):
            return "Nicht genug Arbeitsspeicher frei."
        if isinstance(current, InputReplacedError):
            return INPUT_REPLACED_REASON
        if isinstance(current, SourceChangedError):
            return SOURCE_CHANGED_REASON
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
            if current.errno == errno.ENAMETOOLONG:
                return "Der Dateiname ist zu lang. Bitte die Datei kürzer benennen."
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


def quarantine(
    path: Path,
    negative_dir: Path,
    exc: BaseException,
    proof: FileProof | None = None,
) -> Path:
    """Move a failed file to _Fehler/ with a plain-language reason file.

    The file is moved as into the archive (see move_exclusive). A vanished
    Negative folder is never re-created (FileNotFoundError).
    """
    error_dir = negative_dir / ERROR_DIR
    error_dir.mkdir(exist_ok=True)
    # under a free name, taken exclusively: a file that appears there in the
    # meantime is never replaced
    destination = move_exclusive(path, error_dir, proof)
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


class InputReplacedError(OSError):
    """The input is no longer the scan that was developed."""

    def __init__(self, path: Path) -> None:
        text = "changed or replaced while it was developed; left in place"
        super().__init__(errno.ESTALE, text, str(path))


class CopyDiffersError(OSError):
    """A copy is not the original, or that cannot be told."""


def move_to_archive(
    source: Path, archive: Path, proof: FileProof | None = None
) -> Path:
    """Move the RAW `source` and its sidecar into `archive`; the new RAW path."""
    return move_exclusive(source, archive, proof)


_CLAIMING = threading.Lock()  # see move_exclusive


def move_exclusive(
    source: Path, directory: Path, proof: FileProof | None = None
) -> Path:
    """Move a RAW and its sidecar into `directory`; returns the new RAW path.

    No original is lost and no other file is replaced or removed:

    - RAW and sidecar are one pair. Both first get a hidden claim name in
      their folder (one token), so whatever takes or overwrites their names
      from then on is another file. If one cannot be renamed, nothing moves.
    - With `proof` the claimed RAW must be that file (InputReplacedError
      otherwise): a new scan under the name is not the one that was developed.
    - Several RAWs of one stem share a sidecar. It goes with the last of
      them, so that none loses its crop before it is developed.
    - In `directory` they get the first stem at which both names are free:
      the RAW's own name or `stem_2`, `stem_3`, ... A RAW without a sidecar
      never takes a stem that has somebody else's.
    - Within one drive a claimed file gets its new name by a hard link, or
      without hard links (exFAT, some shares) by a rename onto a reserved
      name. Across drives it is copied to a hidden temp name, flushed and
      compared by content; only a copy that equals it gets the name
      (CopyDiffersError otherwise).
    - A claimed file is only removed once both files are in `directory`, a
      copy and its name are flushed to the disk, and while the new one
      provably holds it (CopyDiffersError otherwise). A file that was changed
      meanwhile stays (SourceChangedError).
    - A symbolic link is never moved (LinkedInputError): the new place would
      hold only a link, not the picture.
    - After any error or interruption the pair gets its names back, or the
      next free stem (the exception then carries the RAW's new path as
      `restored_as`). What a killed process leaves claimed is brought back by
      restore_claims.
    """
    token = _token()

    def claim_name(path: Path) -> Path:
        return path.with_name(f".{path.name}{CLAIM_MARKER}{token}")

    claims = [(claim_name(source), source)]
    try:
        with _CLAIMING:  # one after the other: who is the last of its stem?
            beside = crop_file.sidecar(source)
            if beside is not None and not _shares(beside, source):
                claims.append((claim_name(beside), beside))
            # the sidecar first: a claimed RAW never has a visible one of its own
            for claimed, original in reversed(claims):
                os.rename(original, claimed)
        # looked at after claiming: nothing can take the claimed name any more
        for claimed, original in claims:
            if claimed.is_symlink():
                raise LinkedInputError(original.name)
        if proof is not None and not is_proven(claims[0][0], proof):
            raise InputReplacedError(source)
        destination = _move_claimed(claims, directory)
    except BaseException as exc:
        restored = _restore(claims)
        if restored is not None and restored != source:
            setattr(exc, RESTORED_AS, restored)
        raise
    _restore(claims)  # a sidecar that could not be removed gets its name back
    return destination


def _shares(beside: Path, source: Path) -> bool:
    """True if another RAW in the folder of `source` has the sidecar `beside`."""
    return any(
        path.stem == source.stem
        and path.name != source.name
        and crop_file.sidecar(path) == beside
        for path in list_inputs(source.parent)
    )


def _move_claimed(claims: Sequence[tuple[Path, Path]], directory: Path) -> Path:
    """Move the claimed pair `claims`, the RAW first, into `directory`."""
    transfers = [_Transfer(claimed, path, directory) for claimed, path in claims]
    try:
        destination = _place_together(transfers, directory)
        try:
            if any(transfer.copied for transfer in transfers):
                sync_folder(directory)
            for transfer in reversed(transfers):  # the RAW last, before its drop
                transfer.check()
        except BaseException:
            _undo(transfers)
            raise
        try:
            transfers[0].drop()
        except BaseException:
            # once the RAW is gone, the pair in `directory` is the only one
            if os.path.lexists(transfers[0].claimed):
                _undo(transfers)
            raise
        for transfer in transfers[1:]:  # the RAW is moved: this cannot fail it
            try:
                transfer.check()
                transfer.drop()
            except OSError as exc:
                log.warning(
                    "Sidecar %s could not be moved: %s", transfer.original.name, exc
                )
        return destination
    finally:
        for transfer in transfers:
            transfer.close()


def _place_together(transfers: Sequence["_Transfer"], directory: Path) -> Path:
    """Put all `transfers` under one free stem; the path of the first (the RAW)."""
    raw = transfers[0].original
    for candidate in candidate_names(directory, raw.name):
        targets = [candidate] + [
            candidate.with_suffix(t.original.suffix) for t in transfers[1:]
        ]
        if _taken_stem(candidate, targets):
            continue
        placed: list[_Transfer] = []
        try:
            for transfer, target in zip(transfers, targets, strict=True):
                transfer.place(target)
                placed.append(transfer)
        except FileExistsError:  # taken meanwhile: the next stem for both
            _undo(placed)
            continue
        except BaseException:
            _undo(placed)
            raise
        return candidate
    raise AssertionError("unreachable")  # pragma: no cover


def _taken_stem(raw: Path, targets: Sequence[Path]) -> bool:
    """True if one of `targets` exists, or a sidecar that `raw` would adopt."""
    sidecars = (
        []
        if raw.suffix.lower() in (".dng", ".xmp")  # they adopt none
        else [raw.with_suffix(suffix) for suffix in crop_file.SIDECAR_SUFFIXES]
    )
    return any(os.path.lexists(path) for path in (*targets, *sidecars))


def _undo(transfers: Sequence["_Transfer"]) -> None:
    """Take back what `transfers` placed; what cannot be taken back stays."""
    for transfer in reversed(transfers):
        try:
            transfer.undo()
        except OSError as exc:
            log.warning("Cannot take back %s: %s", transfer.target.name, exc)


class _Transfer:
    """One claimed file on its way into a folder: place, check, drop or undo."""

    def __init__(self, claimed: Path, original: Path, directory: Path) -> None:
        self.claimed = claimed
        self.original = original
        self.target = claimed  # until placed
        self._tmp = directory / f".{original.name}{TEMP_MARKER}{_token()}"
        self._mode: Literal["", "link", "rename", "copy"] = ""
        self._digest: bytes | None = None
        self._identity: OutputId | None = None  # the claimed file as copied
        self._published: OutputId | None = None
        self._moved: OutputId | None = None

    @property
    def copied(self) -> bool:
        return self._mode == "copy"

    def place(self, target: Path) -> None:
        """Give the file the name `target`, never over a file (FileExistsError)."""
        if os.path.lexists(self._tmp):
            self._publish(target)  # copied, and the name was taken
        else:
            self._place_first(target)  # also after a published copy was undone
        self.target = target

    def _place_first(self, target: Path) -> None:
        """Link, else rename, else (another drive) copy."""
        try:
            os.link(self.claimed, target)
        except (FileExistsError, FileNotFoundError):
            raise
        except OSError:
            pass
        else:
            self._mode = "link"
            return
        try:
            rename_exclusive(self.claimed, target)  # same drive: done in one step
        except (FileExistsError, FileNotFoundError):
            raise
        except OSError:
            self._copy()
            self._publish(target)
        else:
            self._mode = "rename"
            self._moved = output_id(target)

    def _copy(self) -> None:
        """Copy the claimed file to the temp name and verify the copy."""
        handle = os.open(self.claimed, os.O_RDONLY | getattr(os, "O_BINARY", 0))
        try:
            self._identity = output_id_of(os.fstat(handle))
            digest = _copy_verified(self.original, handle, self._tmp)
        finally:
            os.close(handle)  # Windows cannot delete an open file
        self._digest = digest
        self._mode = "copy"
        if self._unchanged():
            _copy_stat(self.claimed, self._tmp)

    def _publish(self, target: Path) -> None:
        # the temp file may be read-only by now: see _remove_file
        place_exclusive(self._tmp, target, remove=_remove_file)
        assert self._digest is not None
        # the copy as it got its name: only that file is ever taken back
        self._published = verified_id(target, self._digest)

    def _unchanged(self) -> bool:
        """True while the claimed file is still the one that was copied."""
        current = output_id(self.claimed)
        if self._identity is not None and current is not None:
            return current == self._identity
        # no inode numbers here
        return self._digest is not None and (
            content_digest(self.claimed) == self._digest
        )

    def check(self) -> None:
        """Raise unless the new name provably holds the claimed file."""
        if self._mode == "rename":
            return
        secured, unchanged = True, True
        # the slow proof first: the look at the source stays right before the drop
        if self._mode == "copy":
            secured = content_digest(self.target) == self._digest
            unchanged = self._unchanged()
        else:
            unchanged = _same_file(self.claimed, self.target)
        if not secured:
            raise _copy_differs(self.original)
        if not unchanged:
            raise SourceChangedError(
                errno.ESTALE,
                "changed or replaced while it was moved; left in place",
                str(self.original),
            )

    def drop(self) -> None:
        """Remove the claimed file (check first)."""
        if self._mode != "rename":
            _remove_file(self.claimed)

    def undo(self) -> None:
        """Take the new name back, only while the file keeps its claim name."""
        if self._mode == "rename":
            # only the file that was moved there goes back
            current = output_id(self.target)
            moved = self._moved
            if moved and current and current[2:4] == moved[2:4]:  # size and time
                rename_exclusive(self.target, self.claimed)
        elif self._mode == "link":
            if _same_file(self.claimed, self.target):
                _remove_file(self.target)
        elif self._mode == "copy":
            if (
                self._published is not None
                and self._unchanged()
                and output_id(self.target) == self._published
            ):
                _remove_file(self.target)

    def close(self) -> None:
        """Remove the temp file, only while its bytes are still in the source."""
        if self._digest is None and not os.path.lexists(self._tmp):
            return
        try:
            if self._unchanged() or _is_prefix(self._tmp, self.claimed):
                _remove_file(self._tmp)  # a random token nobody else uses
        except OSError as exc:
            log.warning("Cannot remove leftover temp file %s: %s", self._tmp.name, exc)


def _same_file(first: Path, second: Path) -> bool:
    """True if both names provably stand for one file, or for equal content."""
    one, other = output_id(first), output_id(second)
    if one is not None and other is not None:
        return one[:2] == other[:2]
    digest = content_digest(first)  # no inode numbers here
    return digest is not None and digest == content_digest(second)


def _token() -> str:
    """Pid and a random part: a name nobody else uses."""
    return f"{os.getpid()}.{secrets.token_hex(4)}"


def _give_name(source: Path, target: Path) -> None:
    """Rename within one folder, never over a file (FileExistsError)."""
    if source.is_symlink():
        rename_exclusive(source, target)  # the link itself, never its file
    else:
        place_exclusive(source, target, remove=_remove_file)


def _give_names(claims: Sequence[tuple[Path, Path]], targets: Sequence[Path]) -> bool:
    """Name all claimed files; False, with none named, if a name got taken."""
    named: list[tuple[Path, Path]] = []
    for (claimed, _original), target in zip(claims, targets, strict=True):
        try:
            _give_name(claimed, target)
        except FileExistsError:
            for earlier, name in named:
                _give_name(name, earlier)
            return False
        named.append((claimed, target))
    return True


def _restore(claims: Sequence[tuple[Path, Path]]) -> Path | None:
    """Give claimed files their names back, or those of the next free stem.

    `claims` are (claimed, original), the RAW first. Nothing is ever replaced
    or lost. Returns the RAW's name if it was restored; None if it was not
    claimed, or has to keep the claim name (logged, not raised: another error
    may be on its way).
    """
    present = [(c, o) for c, o in claims if os.path.lexists(c)]
    if not present:
        return None  # moved, never claimed, or gone with its drive
    first = present[0][1]
    try:
        for candidate in candidate_names(first.parent, first.name):
            targets = [candidate] + [
                candidate.with_suffix(o.suffix) for _c, o in present[1:]
            ]
            if _taken_stem(candidate, targets) or not _give_names(present, targets):
                continue
            if candidate != first:
                log.warning(
                    "%s is taken by another file; the original is now %s",
                    first.name,
                    candidate.name,
                )
            return candidate if first == claims[0][1] else None
    except OSError as exc:
        log.error("%s could not get its name back: %s", present[0][0].name, exc)
    return None


def _claim_files(folder: Path) -> Iterator[tuple[Path, re.Match[str]]]:
    """The claimed files in `folder`.

    On drives without extended attributes macOS keeps those of a claimed file
    in a `._` file, whose name looks like a claim of its own: told by its
    content, as a camera's `_DSC...` name begins the same way.
    """
    for path in sorted(folder.iterdir()):
        match = CLAIM_NAME.fullmatch(path.name)
        if match is None or not (path.is_file() or path.is_symlink()):
            continue
        if not _is_apple_double(path):
            yield path, match


def _is_apple_double(path: Path) -> bool:
    """True if the regular file `path` provably is an AppleDouble file."""
    if path.is_symlink():
        return False
    try:
        with path.open("rb") as handle:
            return handle.read(len(APPLE_DOUBLE_MAGIC)) == APPLE_DOUBLE_MAGIC
    except OSError:
        return False


def restore_claims(folder: Path) -> bool:
    """Give originals a killed move left under a claim name their names back.

    Only under the lock of `folder`: a claim there may otherwise belong to a
    move in progress. Nothing is deleted or replaced. False if the folder
    cannot be listed or a claim has to stay.
    """
    pairs: dict[tuple[str, str], list[tuple[Path, Path]]] = {}
    try:
        for path, match in _claim_files(folder):
            original = folder / match["name"]
            pair = pairs.setdefault((match["token"], original.stem), [])
            pair.append((path, original))
    except OSError as exc:
        log.warning("Cannot restore claimed files in %s: %s", folder, exc)
        return False
    restored = True
    for pair in pairs.values():
        pair.sort(key=lambda claim: claim[1].suffix.lower() == ".xmp")  # RAW first
        _restore(pair)
        restored &= not any(os.path.lexists(claimed) for claimed, _ in pair)
    return restored


def recover_claims(folder: Path) -> bool:
    """restore_claims for a caller that does not hold the lock of `folder`.

    False if claims remain (the folder is busy, or a name cannot be given
    back). A folder without claims is not locked at all, nor is one that
    cannot be listed: whoever lists it next reports that. FolderError if the
    lock cannot be taken.
    """
    try:
        if not any(_claim_files(folder)):
            return True
    except OSError:
        return True
    try:
        with folder_lock(folder, fallback_dir=paths.data_dir() / LOCK_DIR) as acquired:
            return acquired and restore_claims(folder)
    except OSError as exc:
        raise folder_error(folder, exc) from exc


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


def _copy_differs(source: Path) -> CopyDiffersError:
    return CopyDiffersError(
        errno.EIO, "the copy is not the original; left in place", str(source)
    )


def _sync(path: Path) -> None:
    """Force the file's data to the disk."""
    with path.open("rb+") as handle:
        sync_to_disk(handle.fileno())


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
        if sys.platform != "win32" or path.is_symlink():
            raise  # a link: its file is never touched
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
        # first: an own leftover in the archive is only matched to a named file
        restore_claims(negative)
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
        if cfg.contact_sheet:
            finish_contact_sheet(photos, result)
        return result
    raise AssertionError("unreachable")  # pragma: no cover


def finish_contact_sheet(photos: Path, result: BatchResult) -> None:
    """One source and any review notes per successful scan in this run."""
    if not result.sheet_sources:
        return
    try:
        write_contact_sheet(
            result.sheet_sources,
            photos,
            written=result.contact_sheets,
            notes=result.notes,
            plain=result.plain_notes,
        )
    except Exception:  # The positives and their originals are already safe.
        log.warning("Contact sheet could not be written", exc_info=True)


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
        log.warning("exiftool not found - only basic camera metadata available")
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

    stems: dict[Path, datetime | str] = {}
    # the crop that came with the file (None: none), and the files whose
    # crop gives no picture
    given: dict[Path, FrameGeometry | None] = {}
    proofs: dict[Path, FileProof] = {}  # the scans as they were first read
    bad_crops: set[Path] = set()

    def analyse(path: Path) -> FrameAnalysis | None:
        if halted():
            return None
        for file in (path, crop_file.sidecar(path)):
            if file is not None and file.is_symlink():
                raise LinkedInputError(file.name)
        if path not in proofs:  # not anew when it is measured again
            with contextlib.suppress(OSError):  # the decoder reports it
                proofs[path] = file_proof(path)
        if crop_file.own_output(path):
            raise DevelopedInputError(f"{path.name} was developed by this program")
        raw = raw_loader.load(path, half_size=True)
        stems[path] = raw.capture.timestamp or path.stem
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
                _record_failure(result, path, folders, outcome, proofs.get(path))
                if result.stopped:
                    stop.set()
            elif outcome is not None:
                analyses[path] = outcome

    analyse_all(todo)
    if result.stopped or halted():
        return _finish_log(result)
    ordered = [p for p in todo if p in analyses]
    roll_settings = cfg.roll_settings()
    # several scans of one negative confirm nothing: found once for all steps
    scans = same_negatives([analyses[p] for p in ordered])
    negatives = dict(zip(ordered, scans, strict=True))
    # what the roll says about each frame's own crop
    reviews: dict[Path, FrameReview] = dict(
        zip(
            ordered,
            review_frames(
                [analyses[p] for p in ordered], roll_settings, negatives=scans
            ),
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
                first_groups=[reviews[p].group_id for p in ordered],
                negatives=[negatives[p] for p in ordered],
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
    keystone = keystone_finding(
        [analyses[p] for p in ordered], [negatives[p] for p in ordered]
    )
    if keystone is not None:
        result.hints.append(KEYSTONE_HINT.format(degrees=keystone))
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
                [stems[p] for p in ordered],
                photos,
                cfg.dng,
                cfg.tiff,
                taken_names,
                with_jpeg=cfg.jpeg,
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

            temps: list[Path] = []

            def begin(tmp: Path, temps: list[Path] = temps) -> None:
                temps.append(tmp)
                pending.add_temp(path, tmp)

            pending.mark(path)
            try:
                description = render(
                    path,
                    analyses[path],
                    decisions[path],
                    cfg,
                    targets,
                    exiftool,
                    wrote,
                    begin,
                )
                try:
                    move_to_archive(path, archive, proofs.get(path))
                except BaseException:
                    remove_outputs(written)  # only what still is ours
                    raise
            except FileExistsError:
                # render removed what it wrote and still was its own; a
                # target that exists now is somebody else's
                pending.clear(path)
                if attempt + 1 == NAME_ATTEMPTS or not _outputs_left(targets):
                    raise
                log.info("%s: output name taken meanwhile; another one", path.name)
                with names_lock:
                    [outputs[path]] = assign_outputs(
                        [stems[path]],
                        photos,
                        cfg.dng,
                        cfg.tiff,
                        taken=taken_names,
                        with_jpeg=cfg.jpeg,
                    )
                continue
            except BaseException:
                if not any(_exists(file) for file in (*written, *temps)):
                    pending.clear(path)  # nothing left a later run must remove
                raise
            pending.clear(path)
            return description
        raise AssertionError("unreachable")  # pragma: no cover

    unsure = 0  # pictures written with a crop that is not confident
    for path, rendered in _parallel(workers, finish, ordered):
        if isinstance(rendered, Exception):
            _record_failure(result, path, folders, rendered, proofs.get(path))
            if result.stopped:
                stop.set()
        elif rendered is not None:
            result.succeeded.append(path)
            targets = outputs[path]
            if targets.jpeg is not None:
                result.jpegs.append(targets.jpeg)
            representative = targets.sheet_source
            result.sheet_sources.append(representative)
            note = _review_note(
                analyses[path],
                decisions[path],
                reviews[path],
                perspective=cfg.perspective,
            )
            if note:
                result.notes[representative] = note
                if note == NOTE_FILE_CROP:
                    result.plain_notes.add(representative)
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
    return decision.frame_for(analysis).needs_review


def _review_note(
    analysis: FrameAnalysis,
    decision: RollDecision,
    review: FrameReview,
    *,
    perspective: bool = False,
) -> str:
    """What the contact sheet says under a picture worth checking, or "".

    `review`: what the roll found about the frame's own crop.
    """
    frame = decision.frame_for(analysis)
    parts: list[str] = []
    formats = {"own": review.own_format, "roll": review.roll_format}
    if review.finding == "format unsure":
        parts.append(NOTE_FORMAT_UNSURE.format(**formats))
    elif frame.needs_review:
        if decision.geometry is not None:
            parts.append(NOTE_CROP_FROM_ROLL)
        if 0 < len(frame.missing_edges) < len(EDGE_LABELS):
            edges = ", ".join(
                f"{EDGE_LABELS[side]} Bildkante unsicher"
                for side in frame.missing_edges
            )
            parts.append(f"Beschnitt prüfen \N{EN DASH} {edges}")
        else:
            parts.append(NOTE_CROP_UNCERTAIN)
    elif review.finding == "roll format":
        parts.append(NOTE_FORMAT_FROM_ROLL.format(**formats))
    elif decision.geometry is not None:
        parts.append(NOTE_CROP_FROM_ROLL)
    elif review.finding == "size differs":
        parts.append(NOTE_SIZE_ODD)
    if perspective and frame.needs_review and not frame.given:
        parts.append("Perspektive unverändert")
    if frame.given:
        parts.append(NOTE_FILE_CROP)
    if decision.fallback_applied:
        parts.append(NOTE_BASE_FROM_ROLL)
    elif not analysis.base_measured:
        parts.append("Filmbasis am Rand geschätzt")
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
    result: BatchResult,
    path: Path,
    folders: Sequence[Path],
    exc: Exception,
    proof: FileProof | None = None,
) -> None:
    """Quarantine a bad file; leave it in place if the cause lies elsewhere.

    `folders` are negative, archive and photos. A full disk, a vanished
    device (ENXIO, ENODEV) or a configured folder that is no longer a
    directory stops the batch (a vanished folder or device: with the drive
    message as `problem`). A RAW that no longer exists while all folders are
    there (deleted mid-run) is skipped: neither failed nor kept. A file that
    no longer is the one of `proof` is not to blame: it waits for the next run.
    """
    negative = folders[0]
    if proof is not None and not isinstance(exc, InputReplacedError):
        now = getattr(exc, RESTORED_AS, path)
        if not _stops_batch(exc, folders) and _replaced(now, proof):
            path, exc = now, InputReplacedError(now)
    reason, plain = technical_reason(exc), plain_reason(exc)
    restored: Path | None = getattr(exc, RESTORED_AS, None)
    if restored is not None:  # the old name is another file's now
        path = restored
        plain += RENAMED_NOTE.format(name=restored.name)
    folder_gone = _folder_gone(folders)
    cause = environment_failure(exc)
    if cause is None and isinstance(exc, LinkedInputError):
        cause = exc  # the link stays where its owner put it
    if cause is None and folder_gone:
        # whatever failed, it failed while a folder or drive was gone: not the
        # file's fault, and _Fehler must not be created in place of the drive
        cause = exc
    errno_ = cause.errno if isinstance(cause, OSError) else None
    if errno_ == errno.ENOENT and not folder_gone and not path.exists():
        log.info("SKIPPED %s - no longer in %s", path.name, negative)
        return
    not_moved: Exception | None = None
    if cause is None:
        try:
            quarantine(path, negative, exc, proof)
        except InputReplacedError as replaced:  # at the last moment
            return _record_failure(result, path, folders, replaced)
        except Exception as error:  # one bad file must never stop the batch
            not_moved = error
    result.failed.append((path, plain))
    if cause is not None:
        result.kept.append(path)
        if isinstance(exc, InputReplacedError):
            result.replaced.append(path)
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
    if not_moved is not None:
        log.error("could not move %s to %s", path.name, ERROR_DIR, exc_info=not_moved)


def _stops_batch(exc: Exception, folders: Sequence[Path]) -> bool:
    """True for a full disk, a vanished device or a vanished folder."""
    cause = environment_failure(exc)
    code = cause.errno if isinstance(cause, OSError) else None
    return code in DISK_FULL_ERRNOS | DEVICE_GONE_ERRNOS or _folder_gone(folders)


def _replaced(path: Path, proof: FileProof) -> bool:
    """True if `path` provably is another file than the one of `proof`."""
    try:
        return not is_proven(path, proof)
    except OSError:
        return False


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
