"""Atomic writes, a short file lock, and a quiet git call for the gate's state files."""

import contextlib
import json
import os
import subprocess
import tempfile
import time


def _refuses_symlink(path):
    """Whether the state file, or any folder from it up to the `.mycelium-extra` state folder, is a symlink.
    A symlink above the state folder (a project root that is a link, a mounted path) is normal and must not
    stop the gate from writing its own state."""
    if os.path.islink(path):
        return True
    folder = os.path.dirname(path)
    links = []
    while True:
        links.append(os.path.islink(folder))
        if os.path.basename(folder) == ".mycelium-extra":
            return any(links)
        parent = os.path.dirname(folder)
        if parent == folder:  # no state folder above: the file's own folder decides
            return links[0]
        folder = parent


def shared_mode():
    """The mode a plain `open()` would give a new file under the current umask, for files meant to be shared."""
    mask = os.umask(0)
    os.umask(mask)
    return 0o666 & ~mask


def atomic(path, text, mode=None):
    """Write `text` (str, or bytes written unchanged) to `path` through a temp file. The file is private (0600)
    unless `mode` is given."""
    parent = os.path.dirname(path)
    if _refuses_symlink(path):
        raise ValueError("refusing a symlinked state target")
    os.makedirs(parent, exist_ok=True)
    if _refuses_symlink(path):
        raise ValueError("refusing a symlinked state target")
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=parent)
    try:
        binary = isinstance(text, bytes)  # bytes are written as they are (a CRLF backup keeps its CRLF); text as UTF-8
        with os.fdopen(fd, "wb" if binary else "w", encoding=None if binary else "utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
            if mode is not None:
                os.fchmod(handle.fileno(), mode)
        os.replace(tmp, path)
        directory_fd = os.open(parent, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def write(path, value):
    atomic(path, json.dumps(value, indent=2, ensure_ascii=False) + "\n")


@contextlib.contextmanager
def locked(path):
    import fcntl
    if _refuses_symlink(path):
        raise ValueError("refusing a symlinked lock")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if _refuses_symlink(path):
        raise ValueError("refusing a symlinked lock")
    fd = os.open(path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        deadline = time.monotonic() + 2
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise ValueError("checkpoint lock busy; retry")
                time.sleep(0.02)
        yield
    finally:
        os.close(fd)


def command(cwd, argv):
    try:
        p = subprocess.run(argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=2, encoding="utf-8", errors="replace")
        return p.stdout.strip() if p.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None
