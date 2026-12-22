from __future__ import annotations

import hashlib
import stat
from io import BytesIO
from pathlib import Path

import pytest

from app.services.private_file_storage import (
    InvalidStorageKeyError,
    PrivateFileStorage,
    PrivateFileStorageError,
    UploadTooLargeError,
)


def _storage(root: Path) -> PrivateFileStorage:
    root.mkdir(mode=0o700)
    (root / "staging").mkdir(mode=0o700)
    (root / "objects").mkdir(mode=0o700)
    return PrivateFileStorage(root)


def test_store_preserves_exact_bytes_and_returns_opaque_key_and_digest(tmp_path: Path) -> None:
    storage = _storage(tmp_path / "uploads")
    payload = b"source-bytes\x00\r\nnot-normalized"
    stored = storage.store(BytesIO(payload), max_bytes=1024)

    assert len(stored.storage_key) == 32
    assert all(character in "0123456789abcdef" for character in stored.storage_key)
    assert stored.sha256 == hashlib.sha256(payload).hexdigest()
    assert stored.size_bytes == len(payload)

    object_directory = storage.objects / stored.storage_key[:2]
    object_path = object_directory / stored.storage_key
    assert stat.S_IMODE(object_path.stat().st_mode) == 0o600
    assert stat.S_IMODE(object_directory.stat().st_mode) == 0o700
    assert list(storage.staging.iterdir()) == []

    with storage.open_source(stored.storage_key) as source:
        assert source.read() == payload


def test_store_accepts_empty_source_as_an_immutable_zero_byte_object(tmp_path: Path) -> None:
    storage = _storage(tmp_path / "uploads")
    stored = storage.store(BytesIO(b""), max_bytes=1)

    assert stored.size_bytes == 0
    assert stored.sha256 == hashlib.sha256(b"").hexdigest()
    with storage.open_source(stored.storage_key) as source:
        assert source.read() == b""


def test_store_rejects_oversized_stream_and_removes_partial_staging_file(tmp_path: Path) -> None:
    storage = _storage(tmp_path / "uploads")

    with pytest.raises(UploadTooLargeError):
        storage.store(BytesIO(b"123456"), max_bytes=5)

    assert list(storage.staging.iterdir()) == []
    assert list(storage.objects.iterdir()) == []


def test_store_requires_a_positive_explicit_limit(tmp_path: Path) -> None:
    storage = _storage(tmp_path / "uploads")
    for invalid_limit in (0, -1, True, 1.5):
        with pytest.raises(ValueError):
            storage.store(BytesIO(b"x"), max_bytes=invalid_limit)  # type: ignore[arg-type]


def test_store_rejects_non_binary_stream_data_and_cleans_staging(tmp_path: Path) -> None:
    storage = _storage(tmp_path / "uploads")

    class TextStream:
        def read(self, _size: int) -> str:
            return "not binary"

    with pytest.raises(PrivateFileStorageError):
        storage.store(TextStream(), max_bytes=10)  # type: ignore[arg-type]
    assert list(storage.staging.iterdir()) == []


def test_store_cleans_staging_when_source_stream_raises(tmp_path: Path) -> None:
    storage = _storage(tmp_path / "uploads")

    class FailingStream:
        def __init__(self) -> None:
            self.calls = 0

        def read(self, _size: int) -> bytes:
            self.calls += 1
            if self.calls == 1:
                return b"partial"
            raise OSError("simulated source read failure")

    with pytest.raises(OSError):
        storage.store(FailingStream(), max_bytes=100)  # type: ignore[arg-type]
    assert list(storage.staging.iterdir()) == []
    assert list(storage.objects.iterdir()) == []


@pytest.mark.parametrize("storage_key", ["", "../secret", "a" * 31, "A" * 32, "a" * 32 + "/x"])
def test_open_source_rejects_malformed_storage_keys(tmp_path: Path, storage_key: str) -> None:
    storage = _storage(tmp_path / "uploads")

    with pytest.raises(InvalidStorageKeyError):
        storage.open_source(storage_key)


def test_open_source_rejects_symlinked_object_shard(tmp_path: Path) -> None:
    storage = _storage(tmp_path / "uploads")
    outside = tmp_path / "outside"
    outside.mkdir(mode=0o700)
    key = "ab" + "1" * 30
    (storage.objects / key[:2]).symlink_to(outside, target_is_directory=True)

    with pytest.raises(PrivateFileStorageError):
        storage.open_source(key)


def test_storage_rejects_group_or_other_access_on_private_directories(tmp_path: Path) -> None:
    root = tmp_path / "uploads"
    root.mkdir(mode=0o700)
    (root / "staging").mkdir(mode=0o700)
    (root / "objects").mkdir(mode=0o700)
    (root / "objects").chmod(0o750)

    with pytest.raises(PrivateFileStorageError):
        PrivateFileStorage(root)


def test_storage_rejects_symlink_as_root(tmp_path: Path) -> None:
    target = tmp_path / "target"
    target.mkdir(mode=0o700)
    (target / "staging").mkdir(mode=0o700)
    (target / "objects").mkdir(mode=0o700)
    link = tmp_path / "uploads-link"
    link.symlink_to(target, target_is_directory=True)

    with pytest.raises(PrivateFileStorageError):
        PrivateFileStorage(link)
