"""Private, immutable source-object storage primitives for future import ingestion.

The API writes through this service. The Worker opens objects by opaque key only;
Compose mounts the same volume read-only in the Worker. This module deliberately
has no delete operation: retention cleanup requires verified-backup evidence and
coordination with active Worker/backup leases.
"""
from __future__ import annotations

import hashlib
import os
import re
import secrets
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

DEFAULT_PRIVATE_STORAGE_ROOT = Path("/var/lib/idtp/uploads")
_STORAGE_KEY_PATTERN = re.compile(r"[0-9a-f]{32}")
_CHUNK_SIZE = 64 * 1024
_PRIVATE_DIRECTORY_MODE = 0o700
_PRIVATE_FILE_MODE = 0o600


class PrivateFileStorageError(RuntimeError):
    """Raised when private source storage cannot safely complete an operation."""


class UploadTooLargeError(PrivateFileStorageError):
    """Raised when a source stream exceeds its caller-supplied byte limit."""


class InvalidStorageKeyError(PrivateFileStorageError):
    """Raised when a caller supplies anything other than a server-issued opaque key."""


@dataclass(frozen=True, slots=True)
class StoredSourceObject:
    storage_key: str
    sha256: str
    size_bytes: int


def _assert_private_directory(path: Path) -> None:
    try:
        info = path.lstat()
    except OSError as exc:
        raise PrivateFileStorageError("Private storage directory is unavailable.") from exc

    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        raise PrivateFileStorageError("Private storage path must be a real directory.")
    if info.st_uid != os.geteuid():
        raise PrivateFileStorageError("Private storage directory has an unexpected owner.")
    if stat.S_IMODE(info.st_mode) != _PRIVATE_DIRECTORY_MODE:
        raise PrivateFileStorageError("Private storage directory permissions must be 0700.")


def _fsync_directory(path: Path) -> None:
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_CLOEXEC", 0)
    descriptor = os.open(path, flags)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


class PrivateFileStorage:
    """Store immutable source bytes under opaque, server-generated keys."""

    def __init__(self, root: Path = DEFAULT_PRIVATE_STORAGE_ROOT) -> None:
        self.root = Path(root)
        if not self.root.is_absolute():
            raise PrivateFileStorageError("Private storage root must be an absolute path.")
        self.staging = self.root / "staging"
        self.objects = self.root / "objects"
        self._validate_layout()

    def _validate_layout(self) -> None:
        _assert_private_directory(self.root)
        _assert_private_directory(self.staging)
        _assert_private_directory(self.objects)

    @staticmethod
    def _validate_storage_key(storage_key: str) -> None:
        if not isinstance(storage_key, str) or _STORAGE_KEY_PATTERN.fullmatch(storage_key) is None:
            raise InvalidStorageKeyError("Storage key is invalid.")

    def _object_directory(self, storage_key: str, *, create: bool) -> Path:
        self._validate_storage_key(storage_key)
        self._validate_layout()
        directory = self.objects / storage_key[:2]
        if create:
            try:
                directory.mkdir(mode=_PRIVATE_DIRECTORY_MODE)
                _fsync_directory(self.objects)
            except FileExistsError:
                pass
        _assert_private_directory(directory)
        return directory

    def store(self, source: BinaryIO, *, max_bytes: int) -> StoredSourceObject:
        """Stream exact source bytes into staging, hash them, then publish atomically.

        No caller filename or filesystem path is accepted. max_bytes is required
        so an upload endpoint must enforce an application-level size limit.
        """
        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes < 1:
            raise ValueError("max_bytes must be a positive integer.")
        if not callable(getattr(source, "read", None)):
            raise TypeError("source must provide a binary read(size) method.")

        self._validate_layout()
        temporary_path = self.staging / f"upload-{secrets.token_hex(16)}.part"
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
        descriptor = os.open(temporary_path, flags, _PRIVATE_FILE_MODE)
        digest = hashlib.sha256()
        size_bytes = 0
        try:
            with os.fdopen(descriptor, "wb") as destination:
                while True:
                    chunk = source.read(_CHUNK_SIZE)
                    if not isinstance(chunk, (bytes, bytearray, memoryview)):
                        raise PrivateFileStorageError("Source stream did not return binary data.")
                    if not chunk:
                        break
                    if len(chunk) > _CHUNK_SIZE:
                        raise PrivateFileStorageError("Source stream exceeded the requested chunk size.")
                    next_size = size_bytes + len(chunk)
                    if next_size > max_bytes:
                        raise UploadTooLargeError("Source file exceeds the configured byte limit.")
                    data = bytes(chunk)
                    written = destination.write(data)
                    if written != len(data):
                        raise PrivateFileStorageError("Short write while storing source file.")
                    digest.update(data)
                    size_bytes = next_size
                destination.flush()
                os.fsync(destination.fileno())

            storage_key = secrets.token_hex(16)
            object_directory = self._object_directory(storage_key, create=True)
            object_path = object_directory / storage_key
            try:
                # Hard-link publication is atomic and refuses to overwrite an existing object.
                os.link(temporary_path, object_path, follow_symlinks=False)
            except FileExistsError as exc:
                raise PrivateFileStorageError("Opaque storage key collision.") from exc
            temporary_path.unlink()
            _fsync_directory(object_directory)
            _fsync_directory(self.staging)
            return StoredSourceObject(
                storage_key=storage_key,
                sha256=digest.hexdigest(),
                size_bytes=size_bytes,
            )
        finally:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                # A leftover staging object is an orphan for a separately designed cleanup process.
                pass

    def open_source(self, storage_key: str) -> BinaryIO:
        """Open a stored source object for reading by its opaque key only."""
        object_directory = self._object_directory(storage_key, create=False)
        object_path = object_directory / storage_key
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
        try:
            descriptor = os.open(object_path, flags)
        except OSError as exc:
            raise PrivateFileStorageError("Stored source object is unavailable.") from exc

        info = os.fstat(descriptor)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != _PRIVATE_FILE_MODE
        ):
            os.close(descriptor)
            raise PrivateFileStorageError("Stored source object has unsafe file metadata.")
        return os.fdopen(descriptor, "rb")
