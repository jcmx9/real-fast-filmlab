"""Watch the input folders and run a batch once copying has settled."""

import logging
import shutil
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer
from watchdog.observers.api import BaseObserver

from real_fast_filmlab.config import Config
from real_fast_filmlab.core.analyzer import Film
from real_fast_filmlab.exceptions import FolderError
from real_fast_filmlab.service.batch import (
    BatchResult,
    ensure_folder,
    folder_error,
    is_input,
    list_arrivals,
    recover_claims,
    run_batch,
    technical_reason,
)
from real_fast_filmlab.service.settle import (
    Snapshot,
    snapshot_files,
    wait_until_stable,
)

log = logging.getLogger(__name__)

RESCAN_SECONDS = 60.0  # safety net for dropped filesystem events
MIN_BACKOFF = 5.0
MAX_BACKOFF = 60.0
# after a full disk no new batch starts until space grows or this has passed
DISK_FULL_PAUSE = 600.0
# ... or until at least this much more space is free than at the stop
DISK_FULL_RESUME_BYTES = 1024**3
UNEXPECTED_MESSAGE = (
    "Unerwarteter Fehler bei der automatischen Verarbeitung – die Negative "  # noqa: RUF001  # German typographic dash is intended
    "bleiben liegen, der nächste Versuch folgt von selbst. Bleibt es dabei, "
    "hilft das Protokoll weiter."
)


class _WakeHandler(FileSystemEventHandler):
    def __init__(self, wake: threading.Event) -> None:
        self._wake = wake

    def on_any_event(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._wake.set()


type FileState = tuple[Path, int, int]


def _make_snapshot(
    negative: Path, on_problem: Callable[[str], None] | None = None
) -> Callable[[], Snapshot]:
    """Snapshot callable that treats an unreadable folder as empty.

    The condition is logged and reported once until the folder is readable
    again.
    """
    warned = False

    def snapshot() -> Snapshot:
        nonlocal warned
        try:
            files = list_arrivals(negative)
        except OSError as exc:
            if not warned:
                message = str(folder_error(negative, exc))
                log.warning("%s", message)
                if on_problem is not None:
                    on_problem(message)
                warned = True
            return {}
        warned = False
        return snapshot_files(files)

    return snapshot


def _state(path: Path) -> FileState | None:
    try:
        stat = path.lstat()  # a link replaced by its file has changed
    except OSError:
        return None
    return path, stat.st_size, stat.st_mtime_ns


class _StuckFiles:
    """Files that failed but stayed in place; skipped until they change."""

    def __init__(self) -> None:
        self._states: set[FileState] = set()

    def remember(self, result: BatchResult) -> None:
        """Mark the failed files; not those kept by a stopped batch.

        A full disk or a vanished folder/drive stopped it: those files are
        retried at the next batch (after a full disk: once the pause is over).
        So is a new scan that took the name of one in work.
        """
        retry = set(result.replaced)
        if result.stopped:
            retry.update(result.kept)
        for path, _reason in result.failed:
            if path in retry:
                continue
            state = _state(path)
            if state is not None and state not in self._states:
                self._states.add(state)
                log.warning(
                    "%s could not be processed or moved; skipped until it changes",
                    path.name,
                )

    def filter(self, files: list[Path]) -> list[Path]:
        current = {state for p in files if (state := _state(p)) is not None}
        self._states &= current  # forget files that changed or disappeared
        return [p for p in files if _state(p) not in self._states]


class _Reported:
    """A recurring condition is logged and reported once until it changes."""

    def __init__(self, on_problem: Callable[[str], None] | None) -> None:
        self._on_problem = on_problem
        self._last: str | None = None

    def is_new(self, key: str) -> bool:
        if key == self._last:
            return False
        self._last = key
        return True

    def problem(self, message: str, backoff: float) -> None:
        """Folder problem: log and notify once, then only at debug level."""
        if not self.is_new(message):
            log.debug("Still: %s", message)
            return
        log.error("%s; retrying every %.0f s", message, backoff)
        if self._on_problem is not None:
            self._on_problem(message)

    def unexpected(self, exc: Exception, backoff: float) -> None:
        """Any other failure of a batch: log with traceback and notify once."""
        if not self.is_new(technical_reason(exc)):
            log.debug("Batch failed again: %s", exc)
            return
        log.error("Batch failed; retrying every %.0f s", backoff, exc_info=exc)
        if self._on_problem is not None:
            self._on_problem(UNEXPECTED_MESSAGE)

    def clear(self) -> None:
        self._last = None


def _free_space(path: Path) -> int:
    return shutil.disk_usage(path).free


class _DiskFullPause:
    """No new batch after a full disk until 1 GiB more is free or time is up.

    Free space unknown (unreadable drive) counts as "no more space": then only
    the timer ends the pause.
    """

    def __init__(
        self,
        photos: Path,
        clock: Callable[[], float],
        disk_free: Callable[[Path], int],
    ) -> None:
        self._photos = photos
        self._clock = clock
        self._disk_free = disk_free
        self._since = clock()
        self._free = self._read_free()

    def _read_free(self) -> int | None:
        try:
            return self._disk_free(self._photos)
        except OSError as exc:
            log.debug("Free space of %s unknown: %s", self._photos, exc)
            return None

    def over(self) -> bool:
        if self._clock() - self._since >= DISK_FULL_PAUSE:
            return True
        if self._free is None:
            return False
        free = self._read_free()
        return free is not None and free >= self._free + DISK_FULL_RESUME_BYTES


@dataclass
class _Source:
    """One input folder: what its scans are and what the watch knows of it."""

    film: Film
    folder: Path
    snapshot: Callable[[], Snapshot]
    reported: _Reported
    stuck: _StuckFiles = field(default_factory=_StuckFiles)
    claims_retry: float = float("-inf")  # `clock` time of the next attempt


def _start_observer(
    sources: Sequence[_Source],
    wake: threading.Event,
    stop: threading.Event,
    backoff: float,
) -> BaseObserver | None:
    """Start watching every input; retry with backoff (folder missing, unmounted)."""
    while not stop.is_set():
        observer = Observer()
        ready = True
        for source in sources:
            try:
                ensure_folder(source.folder)
                observer.schedule(
                    _WakeHandler(wake), str(source.folder), recursive=False
                )
            except FolderError as exc:
                source.reported.problem(str(exc), backoff)
                ready = False
            except OSError as exc:
                message = str(folder_error(source.folder, exc))
                source.reported.problem(message, backoff)
                ready = False
            else:
                source.reported.clear()
        if ready:
            try:
                observer.start()
            except OSError as exc:
                first = sources[0]
                first.reported.problem(str(folder_error(first.folder, exc)), backoff)
            else:
                return observer
        stop.wait(backoff)
    return None


def _backoff(settle_seconds: float) -> float:
    """Wait before a new attempt: settle_seconds, limited to 5-60 s."""
    return min(MAX_BACKOFF, max(MIN_BACKOFF, settle_seconds))


def watch(
    cfg: Config,
    *,
    stop: threading.Event | None = None,
    on_batch: Callable[[BatchResult], None] | None = None,
    on_problem: Callable[[str], None] | None = None,
    before_batch: Callable[[], None] | None = None,
    after_batch: Callable[[], None] | None = None,
    current_config: Callable[[], Config] | None = None,
    stop_requested: Callable[[], bool] | None = None,
    clock: Callable[[], float] = time.monotonic,
    disk_free: Callable[[Path], int] = _free_space,
) -> None:
    """Run until `stop` is set (or Ctrl+C); one batch per quiet period.

    `on_batch` gets every batch result except a repeat of the previous
    batch's problem without any success (one notice per condition);
    `on_problem` gets a plain message once when a folder becomes unusable or
    a batch fails for a reason nobody foresaw (it is tried again).
    `before_batch` runs right before each batch (self-check), `after_batch`
    after each batch that was not skipped as busy. `current_config` gives
    the config for each batch and each wait (re-read by the caller): its
    switches and `settle_seconds` apply from the next wait or batch on; the
    folders watched stay those of `cfg` (every input folder, see
    Config.inputs: each has its own batches). `stop_requested` is asked about
    once a second between batches: True ends the watch. A batch running when
    `stop` is set finishes the files in work and starts no further one.

    After a batch stopped by a full disk no new batch starts until the
    photos folder's drive has DISK_FULL_RESUME_BYTES more free space than
    then (`disk_free`) or
    DISK_FULL_PAUSE seconds have passed (`clock`).
    """
    stop = stop or threading.Event()
    wake = threading.Event()
    wake.set()  # process files that are already waiting
    backoff = _backoff(cfg.settle_seconds)
    sources = [
        _Source(film, folder, _make_snapshot(folder, on_problem), _Reported(on_problem))
        for film, folder in cfg.inputs()
    ]
    observer = _start_observer(sources, wake, stop, backoff)
    if observer is None:
        return
    for source in sources:
        log.info("Watching %s", source.folder)
    last_scan = time.monotonic()
    pause: _DiskFullPause | None = None

    def process(source: _Source) -> _DiskFullPause | None:
        """One batch of `source` if files wait there; the pause it calls for."""
        settle = (cfg if current_config is None else current_config()).settle_seconds
        backoff = _backoff(settle)
        reported = source.reported
        try:
            # a claimed file is hidden: without this nothing would ever wait.
            # After a failed attempt not at every event: it may cause its own
            if clock() >= source.claims_retry and not recover_claims(source.folder):
                source.claims_retry = clock() + backoff
            if not source.snapshot():
                return None  # nothing there: no need to wait for it to settle
            settled = wait_until_stable(source.snapshot, settle, stop=stop)
            files = source.stuck.filter([path for path in settled if is_input(path)])
            if not files:
                return None
            if before_batch is not None:
                before_batch()
            batch_cfg = cfg if current_config is None else current_config()
            result = run_batch(batch_cfg, files, stop=stop, film=source.film)
            if result.busy:
                log.info("Folder busy (another run); retrying in %.0f s", backoff)
                stop.wait(backoff)
                wake.set()
                return None
            if after_batch is not None:
                after_batch()
            source.stuck.remember(result)
            full: _DiskFullPause | None = None
            if result.stopped and result.disk_full:
                full = _DiskFullPause(batch_cfg.require_dirs()[2], clock, disk_free)
                log.info(
                    "Disk full: no new batch for up to %.0f s or until space is freed",
                    DISK_FULL_PAUSE,
                )
            if result.problem is None:
                reported.clear()
            elif not result.succeeded and not reported.is_new(result.problem):
                log.debug("Same problem again: %s", result.problem)
                return full
            if on_batch is not None:
                on_batch(result)
            return full
        except FolderError as exc:
            reported.problem(str(exc), backoff)
            stop.wait(backoff)
            wake.set()
        except Exception as exc:
            reported.unexpected(exc, backoff)
            stop.wait(backoff)
            wake.set()
        return None

    try:
        while not stop.is_set():
            woken = wake.wait(timeout=1.0)
            if stop_requested is not None and stop_requested():
                log.info("Stop requested; watching ends")
                break
            if pause is not None:
                if not pause.over():
                    wake.clear()  # file events wait until the pause is over
                    continue
                log.info("Disk-full pause over; looking for files again")
                pause = None
                woken = True
            if not woken and time.monotonic() - last_scan < RESCAN_SECONDS:
                continue
            wake.clear()
            last_scan = time.monotonic()
            for source in sources:
                if stop.is_set():
                    break
                pause = process(source)
                if pause is not None:
                    break  # the other inputs wait as well
    finally:
        observer.stop()
        observer.join()
