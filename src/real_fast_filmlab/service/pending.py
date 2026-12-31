"""Markers for frames in work, so an interrupted run leaves no duplicates.

Outputs get their final names before the RAW is archived. If the process is
killed in between (update, logout, power loss), the RAW is still in Negative
and the next run would develop it again under a second name. A marker in the
app data folder names the outputs of each frame in work, each with the
identity of the file that was written; the next batch removes those outputs
of every marked frame whose RAW is still waiting that still are these files.
A file that has the name of an output but not its identity is somebody's
picture and stays. The marker also names the temp files, each noted before it
is created under its random name: only such a file is a leftover of ours.
"""

import hashlib
import json
import logging
import re
import stat
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from real_fast_filmlab import paths
from real_fast_filmlab.fileio.atomic import (
    TEMP_MARKER,
    OutputId,
    as_output_id,
    file_status,
    output_id,
    output_id_of,
)
from real_fast_filmlab.fileio.exiftool import EXIFTOOL_TEMP

# `.<name>.tmp.<pid>.<8 hex digits>` and the extension (atomic_write)
TEMP_NAME = re.compile(rf"\..+{re.escape(TEMP_MARKER)}[0-9]+\.[0-9a-f]{{8}}(\.[^.]+)?")

log = logging.getLogger(__name__)

PENDING_DIR_NAME = "pending"


def pending_dir() -> Path:
    return paths.data_dir() / PENDING_DIR_NAME


def _marker(source: Path) -> Path:
    digest = hashlib.sha256(str(source).encode("utf-8", "surrogatepass")).hexdigest()
    return pending_dir() / f"{digest[:24]}.json"


def _identity(source: Path) -> tuple[int, int] | None:
    """Size and modification time: tells a file from another of its name."""
    try:
        info = source.stat()
    except OSError:
        return None
    return info.st_size, info.st_mtime_ns


def mark(source: Path, outputs: Iterable[Path] = ()) -> None:
    """Record that `source` is in work; `outputs` are files the caller wrote.

    The marker keeps the size and modification time of `source`: a later
    file of the same name is another picture, whose outputs are not ours.
    """
    identity = _identity(source)
    data: dict[str, object] = {
        "source": str(source),
        "outputs": {str(p): output_id(p) for p in outputs},
    }
    if identity is not None:
        data["size"], data["mtime_ns"] = identity
    _write(source, data)


def add(source: Path, output: Path, identity: OutputId | None = None) -> None:
    """Record that `output` was written for the marked `source`.

    `identity` is the one the file got when it was published; without it
    the file is taken as it is now, which only its writer may claim.
    """
    proof = identity if identity is not None else output_id(output)
    _amend(source, lambda data: data["outputs"].update({str(output): proof}))


def add_temp(source: Path, tmp: Path) -> None:
    """Record the temp file `tmp`, which is about to be created for `source`."""
    _amend(source, lambda data: data.setdefault("temps", []).append(str(tmp)))


def _amend(source: Path, change: Callable[[dict[str, Any]], None]) -> None:
    try:
        data = json.loads(_marker(source).read_text(encoding="utf-8"))
        change(data)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        log.debug("Cannot read the in-work marker for %s: %s", source.name, exc)
        return
    _write(source, data)


def _write(source: Path, data: dict[str, object]) -> None:
    marker = _marker(source)
    try:
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(json.dumps(data), encoding="utf-8")
    except OSError as exc:  # only a safety net: the frame is developed anyway
        log.debug("Cannot write the in-work marker for %s: %s", source.name, exc)


def clear(source: Path) -> None:
    """Forget the marker of `source` (frame finished, or its outputs removed)."""
    try:
        _marker(source).unlink(missing_ok=True)
    except OSError as exc:
        log.debug("Cannot remove the in-work marker for %s: %s", source.name, exc)


def recover(negative: Path, photos: Path) -> list[Path]:
    """Remove the outputs of interrupted frames of `negative`; returns them.

    Only markers of RAWs directly in `negative` are handled; a marker of
    another folder is left as it is. Only a regular file directly in
    `photos` that still has the identity recorded for it is deleted: a file
    that was replaced or rewritten, a link, and a file whose marker carries
    no complete identity (a list of paths only, a damaged entry) stay. A
    marker whose RAW is gone (it was archived before the marker could be
    removed) is just forgotten, and so is one whose RAW is no longer the
    file it was written for (another size or modification time): the
    outputs then belong to another picture.

    Where the state of an output cannot be read or its deletion is refused,
    the file stays and so does the marker: the next run compares again.
    Temp files never became outputs: they go whatever happened to the RAW.
    """
    removed: list[Path] = []
    try:
        markers = sorted(pending_dir().glob("*.json"))
    except OSError:
        return removed
    for marker in markers:
        try:
            data = json.loads(marker.read_text(encoding="utf-8"))
            source = Path(data["source"])
        except (OSError, ValueError, KeyError, TypeError):
            log.debug("Unreadable in-work marker %s removed", marker.name)
            _forget(marker)
            continue
        if source.parent != negative:
            continue  # another Negative folder: its own batch handles it
        saved = data.get("outputs")
        # a marker that lists paths only proves nothing about the files
        outputs = saved if isinstance(saved, dict) else {}
        temps = data.get("temps")
        settled = all(
            [_remove_temp(name, photos) for name in temps]
            if isinstance(temps, list)
            else []
        )
        if _still_waiting(source, (data.get("size"), data.get("mtime_ns"))):
            for name, proof in outputs.items():
                output = Path(name)
                if output.parent != photos:
                    continue
                state = _remove_if_ours(output, as_output_id(proof))
                if state is None:
                    settled = False
                elif state:
                    removed.append(output)
                    log.info(
                        "Removed %s of an interrupted run; %s is developed again",
                        output.name,
                        source.name,
                    )
        if settled:
            _forget(marker)
    return removed


def _still_waiting(source: Path, identity: tuple[object, object]) -> bool:
    """True if `source` is still the file the marker was written for."""
    try:
        return source.is_file() and _identity(source) == identity
    except OSError:
        return False


def _remove_temp(name: object, photos: Path) -> bool:
    """Delete the recorded temp file `name` and exiftool's beside it.

    Only regular files directly in `photos` with the form of our temp names.
    False if a deletion was refused.
    """
    tmp = Path(str(name))
    if tmp.parent != photos or not TEMP_NAME.fullmatch(tmp.name):
        return True
    settled = True
    for path in (tmp, tmp.with_name(f"{tmp.name}{EXIFTOOL_TEMP}")):
        try:
            if stat.S_ISREG(path.lstat().st_mode):
                path.unlink()
                log.info("Removed leftover temp file %s", path.name)
        except FileNotFoundError:
            continue
        except OSError as exc:
            log.warning("Cannot remove leftover temp file %s: %s", path.name, exc)
            settled = False
    return settled


def _remove_if_ours(output: Path, proof: OutputId | None) -> bool | None:
    """Delete `output` if it is the file of `proof`: True, False if it stays.

    None if that could not be settled (state unreadable, deletion refused):
    the file stays, and the question is asked again by the next run.
    """
    try:
        info = file_status(output)
    except FileNotFoundError:
        return False
    except OSError as exc:
        log.warning(
            "Cannot clean up after an interrupted run: %s", f"{output.name}: {exc}"
        )
        return None
    if proof is None or output_id_of(info) != proof:
        return False
    try:
        output.unlink()
    except FileNotFoundError:
        return False
    except OSError as exc:
        log.warning(
            "Cannot clean up after an interrupted run: %s", f"{output.name}: {exc}"
        )
        return None
    return True


def _forget(marker: Path) -> None:
    try:
        marker.unlink(missing_ok=True)
    except OSError as exc:
        log.debug("Cannot remove the in-work marker %s: %s", marker.name, exc)
