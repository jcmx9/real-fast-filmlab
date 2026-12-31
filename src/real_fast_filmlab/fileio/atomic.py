"""Atomic file writes and names that are taken exclusively, never replaced."""

import contextlib
import errno
import hashlib
import logging
import os
import secrets
import stat
import sys
from collections.abc import Callable, Iterator, Mapping
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

TEMP_MARKER = ".tmp."

# What tells a file from any other that later has its name: device, inode,
# size, modification time and status-change time, the times in nanoseconds.
type OutputId = tuple[int, int, int, int, int]


@dataclass(frozen=True)
class _Publications:
    collected: dict[Path, OutputId | None]
    begin: Callable[[Path], None] | None
    finish: Callable[[Path], None] | None


_published: ContextVar[_Publications | None] = ContextVar("published", default=None)


def output_id_of(info: os.stat_result) -> OutputId | None:
    """The identity in `info`; None for a link, a folder or no inode number."""
    if not stat.S_ISREG(info.st_mode) or not info.st_ino:
        return None
    return (
        info.st_dev,
        info.st_ino,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def file_status(path: Path) -> os.stat_result:
    """The state of `path`, links not followed, comparable with os.fstat.

    Windows answers a look by name with the creation time in st_ctime, a look
    at the open file with the time of the last change. Only the latter tells
    an edited file, so a regular file is opened for the look there.
    """
    info = path.lstat()
    if sys.platform != "win32" or not stat.S_ISREG(info.st_mode):
        return info
    handle = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0))
    try:
        return os.fstat(handle)
    finally:
        os.close(handle)


def output_id(path: Path) -> OutputId | None:
    """The identity of the regular file `path`, links not followed.

    None if it cannot be told (no such file, a link, a folder, no access, a
    file system without inode numbers): such a file is never taken for ours.
    """
    try:
        return output_id_of(file_status(path))
    except OSError:
        return None


def as_output_id(value: object) -> OutputId | None:
    """`value` as an identity if it is a complete one (as read from a file)."""
    if not isinstance(value, list | tuple) or len(value) != 5:
        return None
    if any(type(part) is not int or part < 0 for part in value):
        return None
    device, inode, size, modified, changed = value
    return (device, inode, size, modified, changed) if inode else None


@contextlib.contextmanager
def publications(
    begin: Callable[[Path], None] | None = None,
    finish: Callable[[Path], None] | None = None,
) -> Iterator[dict[Path, OutputId | None]]:
    """Collect the identity of every file `atomic_write` names in the block.

    `begin` is told each temp name before the file exists; `finish` may still
    change the complete temp file before it gets its name and identity.

    The identity belongs to the file this code wrote: inode, size,
    modification time and content are those of the temp file before it got
    its name, not those of whatever has the name afterwards. None if that
    could not be established (replaced or edited right away, unreadable).
    Per thread (context): writers of other threads are not collected.
    """
    collected: dict[Path, OutputId | None] = {}
    token = _published.set(_Publications(collected, begin, finish))
    try:
        yield collected
    finally:
        _published.reset(token)


def remove_outputs(written: Mapping[Path, OutputId | None]) -> None:
    """Delete those of `written` that still are the files we published.

    A path alone proves nothing: a file without identity, or whose identity
    is no longer the recorded one (replaced, rewritten, a link), stays. A
    deletion that fails is logged and never raised: this runs while another
    error is on its way.
    """
    for path, identity in written.items():
        if identity is None or output_id(path) != identity:
            continue
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            log.debug("Cannot remove the unfinished %s: %s", path.name, exc)


def candidate_names(directory: Path, name: str) -> Iterator[Path]:
    """`directory/name`, then `stem_2.ext`, `stem_3.ext`, ..."""
    yield directory / name
    stem, suffix = Path(name).stem, Path(name).suffix
    n = 2
    while True:
        yield directory / f"{stem}_{n}{suffix}"
        n += 1


def _reserve(path: Path) -> os.stat_result | None:
    """Create `path` as an empty file; its state, or None if the name is taken."""
    try:
        handle = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    except FileExistsError:
        return None
    try:
        return os.fstat(handle)
    finally:
        os.close(handle)


def place_exclusive(
    source: Path,
    target: Path,
    remove: Callable[[Path], None] = Path.unlink,
) -> None:
    """Give the finished file `source` the name `target`, never replacing one.

    FileExistsError if `target` exists; `source` then stays. A hard link is
    exclusive by itself; where the file system has none (exFAT, some
    shares), the name is reserved first and the reservation replaced.
    `remove` drops the old name after a hard link. Both files must be on one
    drive.
    """
    try:
        os.link(source, target)
    except FileExistsError:
        raise
    except OSError:
        rename_exclusive(source, target)
        return
    remove(source)


def rename_exclusive(source: Path, target: Path) -> None:
    """Rename `source` to `target` on a drive without hard links.

    FileExistsError if `target` exists; `source` then stays. The name is
    reserved by an empty file, which the renamed file replaces. A
    reservation that somebody replaced by a file of their own is neither
    overwritten (FileExistsError) nor removed when the rename fails. What
    remains is the moment between this look and the rename itself.
    """
    reserved = _reserve(target)
    if reserved is None:
        raise _taken(target)
    ours = output_id_of(reserved)
    try:
        if ours is not None and output_id(target) != ours:
            raise _taken(target)
        os.replace(source, target)
    except BaseException:
        # give the reserved name back, unless somebody's file has it now:
        # theirs, or `source` itself if the rename did happen
        remove_outputs({target: ours})
        raise


def _taken(target: Path) -> FileExistsError:
    return FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST), str(target))


def atomic_write(
    path: Path,
    write: Callable[[Path], None],
    *,
    create_parents: bool = True,
    exclusive: bool = False,
) -> None:
    """Call `write(tmp)` and move the result to `path`; never leave partial files.

    The temp name carries pid and a random token, so concurrent writers never
    share a temp file: `.<stem>.tmp.<pid>.<token><suffix>`. The temp file is
    flushed to the disk before it gets its name: after a power failure the
    name never stands for an empty file. With `create_parents=False` a
    missing folder is never created (outputs: a vanished folder or drive
    must not reappear on another disk); the write then fails with
    FileNotFoundError. With `exclusive` an existing `path` is never replaced
    (FileExistsError), whoever created it in the meantime.
    """
    if create_parents:
        path.parent.mkdir(parents=True, exist_ok=True)
    token = f"{os.getpid()}.{secrets.token_hex(4)}"
    tmp = path.with_name(f".{path.stem}{TEMP_MARKER}{token}{path.suffix}")
    context = _published.get()
    if context is not None and context.begin is not None:
        context.begin(tmp)
    try:
        write(tmp)
        if context is not None and context.finish is not None:
            context.finish(tmp)
        _flush(tmp)
        ours = _written(tmp) if context is not None else None
        if exclusive:
            place_exclusive(tmp, path)
        else:
            os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    if context is not None:
        context.collected[path] = _published_id(path, ours)


# What is known of a file before it gets its name: device, inode, size and
# modification time, and a digest of its content.
type _Written = tuple[tuple[int, int, int, int], bytes]


def _digest(path: Path) -> bytes | None:
    """A digest of the content of the regular file `path`, links not followed.

    None if it cannot be read, or if the file read is not the one `path`
    names before and after the reading.
    """
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        before = output_id(path)
        handle = os.open(path, flags)
    except OSError:
        return None
    try:
        with open(handle, "rb", closefd=False) as stream:
            digest = hashlib.file_digest(stream, "blake2b").digest()
        read = output_id_of(os.fstat(handle))
    except OSError:
        return None
    finally:
        os.close(handle)
    return digest if before is not None and read == before else None


def content_digest(path: Path) -> bytes | None:
    """A digest of the content of the regular file `path`; None in any doubt.

    Links are not followed, and the file read must be the one `path` names
    before and after the reading.
    """
    return _digest(path)


def handle_digest(handle: int) -> bytes | None:
    """A digest of the whole content of the open file `handle`; None on error."""
    try:
        os.lseek(handle, 0, os.SEEK_SET)
        with open(handle, "rb", closefd=False) as stream:
            return hashlib.file_digest(stream, "blake2b").digest()
    except OSError:
        return None


@dataclass(frozen=True)
class FileProof:
    """What a file was: device, inode, size, modification time, and content."""

    state: tuple[int, int, int, int]
    digest: bytes | None


def file_proof(path: Path) -> FileProof:
    """The proof of the file `path` as it is now."""
    with path.open("rb") as stream:
        info = os.fstat(stream.fileno())
        return FileProof(_state(info), handle_digest(stream.fileno()))


def is_proven(path: Path, proof: FileProof) -> bool:
    """True if `path` still is the file of `proof`, or holds the same content.

    The name and the status-change time do not count: a rename keeps the
    rest. Some drives number a renamed file anew; there the content decides.
    """
    state = _state(path.lstat())
    if state == proof.state and state[1]:
        return True
    return proof.digest is not None and file_proof(path).digest == proof.digest


def _state(info: os.stat_result) -> tuple[int, int, int, int]:
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def verified_id(path: Path, digest: bytes) -> OutputId | None:
    """The identity of `path` if its content has `digest`, else None.

    The identity is the state seen before the reading and again after it,
    so it stands for exactly the content that was read.
    """
    identity = output_id(path)
    if identity is None or _digest(path) != digest or output_id(path) != identity:
        return None
    return identity


def _written(tmp: Path) -> _Written | None:
    """State and content of the finished temp file; None if not to be told."""
    identity = output_id(tmp)
    digest = _digest(tmp)
    if identity is None or digest is None or output_id(tmp) != identity:
        return None
    return identity[:4], digest


def _published_id(path: Path, ours: _Written | None) -> OutputId | None:
    """The identity of `path` if it provably still is the file written.

    Link and rename keep inode, size, modification time and content; they
    may change the status-change time, which is therefore only taken now.
    A file with another inode was put there by somebody else; one of
    another size or modification time was edited in place. An edit that
    kept both shows in the content, which is read back. The identity is
    the state seen before the reading and again after it: what changes
    later no longer has it. In any doubt None: the file is never removed.
    """
    if ours is None:
        return None
    identity = output_id(path)
    if identity is None or identity[:4] != ours[0]:
        return None
    if _digest(path) != ours[1] or output_id(path) != identity:
        return None
    return identity


def _flush(path: Path) -> None:
    """Force the file's data to the disk."""
    with path.open("rb+") as handle:
        os.fsync(handle.fileno())


# what a drive answers that does not know the request; anything else is an error
_SYNC_UNSUPPORTED = frozenset(
    {errno.EINVAL, errno.ENOTSUP, errno.EOPNOTSUPP, errno.ENOSYS, errno.ENOTTY}
)


def sync_to_disk(handle: int) -> None:
    """Force the open file or folder to the disk, on macOS through the drive's
    own cache, which fsync alone leaves out there."""
    os.fsync(handle)
    if sys.platform == "darwin":
        import fcntl

        try:
            fcntl.fcntl(handle, fcntl.F_FULLFSYNC)
        except OSError as exc:
            if exc.errno not in _SYNC_UNSUPPORTED:
                raise


def sync_folder(folder: Path) -> None:
    """Force the names in `folder` to the disk, where the system can do that.

    Windows has no such request, and some drives refuse it: only a real
    error is raised.
    """
    if sys.platform == "win32":
        return
    try:
        handle = os.open(folder, os.O_RDONLY)
    except PermissionError:
        return  # writable but not readable: there is no way to ask
    try:
        sync_to_disk(handle)
    except OSError as exc:
        if exc.errno not in _SYNC_UNSUPPORTED:
            raise
    finally:
        os.close(handle)
