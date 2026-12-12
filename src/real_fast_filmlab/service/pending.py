"""Markers for frames in work, so an interrupted run leaves no duplicates.

Outputs get their final names before the RAW is archived. If the process is
killed in between (update, logout, power loss), the RAW is still in Negative
and the next run would develop it again under a second name. A marker in the
app data folder names the outputs of each frame in work, each with the
identity of the file that was written; the next batch removes those outputs
of every marked frame whose RAW is still waiting that still are these files.
A file that has the name of an output but not its identity is somebody's
picture and stays.
"""

import hashlib
import json
import logging
from collections.abc import Iterable
from pathlib import Path

from real_fast_filmlab import paths
from real_fast_filmlab.fileio.atomic import (
    OutputId,
    as_output_id,
    output_id,
    output_id_of,
)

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
        stat = source.stat()
    except OSError:
        return None
    return stat.st_size, stat.st_mtime_ns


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
    marker = _marker(source)
    proof = identity if identity is not None else output_id(output)
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
        data["outputs"][str(output)] = proof
    except (OSError, ValueError, KeyError, TypeError) as exc:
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
        settled = True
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


def _remove_if_ours(output: Path, proof: OutputId | None) -> bool | None:
    """Delete `output` if it is the file of `proof`: True, False if it stays.

    None if that could not be settled (state unreadable, deletion refused):
    the file stays, and the question is asked again by the next run.
    """
    try:
        info = output.lstat()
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
