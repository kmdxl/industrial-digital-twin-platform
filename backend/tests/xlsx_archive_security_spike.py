"""Isolated XLSX/ZIP security spike; not wired into the production importer.

The default limits below are provisional test budgets, not owner-approved
production configuration. They must be calibrated against representative factory
workbooks before any upload API or parser is enabled.
"""
from __future__ import annotations

import posixpath
import re
import stat
import tempfile
import zipfile
from dataclasses import dataclass
from typing import BinaryIO
from urllib.parse import unquote, urlsplit
from xml.etree.ElementTree import ParseError

from defusedxml import ElementTree as SafeElementTree
from defusedxml.common import DefusedXmlException

_CHUNK_SIZE = 64 * 1024
_REQUIRED_MEMBERS = frozenset({"[content_types].xml", "_rels/.rels", "xl/workbook.xml"})
_WORKSHEET_PATTERN = re.compile(r"xl/worksheets/sheet[1-9][0-9]*\.xml\Z", re.IGNORECASE)
_SCHEME_PATTERN = re.compile(r"[a-z][a-z0-9+.-]*:", re.IGNORECASE)
_FORBIDDEN_PREFIXES = (
    "xl/externallinks/",
    "xl/embeddings/",
    "xl/activex/",
    "xl/ctrlprops/",
    "xl/oleobjects/",
    "customui/",
)
_FORBIDDEN_FILES = frozenset(
    {"xl/connections.xml", "xl/vbaproject.bin", "xl/vbaprojectsignature.bin"}
)


class XlsxArchiveError(ValueError):
    """Raised when an XLSX package violates the provisional safety contract."""


@dataclass(frozen=True, slots=True)
class XlsxArchiveLimits:
    max_compressed_bytes: int = 8 * 1024 * 1024
    max_entries: int = 512
    max_entry_uncompressed_bytes: int = 16 * 1024 * 1024
    max_total_uncompressed_bytes: int = 64 * 1024 * 1024
    max_compression_ratio: float = 100.0
    spool_memory_bytes: int = 1024 * 1024

    def __post_init__(self) -> None:
        integer_limits = (
            self.max_compressed_bytes,
            self.max_entries,
            self.max_entry_uncompressed_bytes,
            self.max_total_uncompressed_bytes,
            self.spool_memory_bytes,
        )
        if any(isinstance(value, bool) or not isinstance(value, int) or value < 1 for value in integer_limits):
            raise ValueError("XLSX archive byte and entry limits must be positive integers.")
        if (
            isinstance(self.max_compression_ratio, bool)
            or not isinstance(self.max_compression_ratio, (int, float))
            or self.max_compression_ratio <= 0
        ):
            raise ValueError("XLSX compression ratio limit must be positive.")


@dataclass(frozen=True, slots=True)
class XlsxArchiveSummary:
    compressed_bytes: int
    entry_count: int
    uncompressed_bytes: int
    xml_part_count: int
    largest_entry_uncompressed_bytes: int


def _validate_member_name(name: str) -> str:
    if (
        not isinstance(name, str)
        or not name
        or "\x00" in name
        or "\\" in name
        or name.startswith("/")
        or name.startswith("//")
    ):
        raise XlsxArchiveError("ZIP_MEMBER_PATH_INVALID")

    directory_name = name[:-1] if name.endswith("/") else name
    parts = directory_name.split("/")
    if not directory_name or any(part in {"", ".", ".."} for part in parts):
        raise XlsxArchiveError("ZIP_MEMBER_PATH_INVALID")
    if ":" in parts[0] or any(ord(character) < 32 or ord(character) == 127 for character in name):
        raise XlsxArchiveError("ZIP_MEMBER_PATH_INVALID")
    return name.casefold()


def _validate_zip_info(info: zipfile.ZipInfo, limits: XlsxArchiveLimits) -> str:
    normalized_name = _validate_member_name(info.filename)

    if info.flag_bits & 0x1:
        raise XlsxArchiveError("ZIP_ENCRYPTED_MEMBER")
    if stat.S_IFMT(info.external_attr >> 16) == stat.S_IFLNK:
        raise XlsxArchiveError("ZIP_SYMLINK_MEMBER")
    if info.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}:
        raise XlsxArchiveError("ZIP_COMPRESSION_METHOD_UNSUPPORTED")
    if info.file_size < 0 or info.compress_size < 0:
        raise XlsxArchiveError("ZIP_MEMBER_SIZE_INVALID")
    if info.is_dir() and info.file_size != 0:
        raise XlsxArchiveError("ZIP_DIRECTORY_MEMBER_NONEMPTY")
    if info.file_size > limits.max_entry_uncompressed_bytes:
        raise XlsxArchiveError("ZIP_MEMBER_TOO_LARGE")

    ratio = info.file_size / max(info.compress_size, 1)
    if ratio > limits.max_compression_ratio:
        raise XlsxArchiveError("ZIP_COMPRESSION_RATIO_EXCEEDED")

    if normalized_name in _FORBIDDEN_FILES or any(
        normalized_name.startswith(prefix) for prefix in _FORBIDDEN_PREFIXES
    ):
        raise XlsxArchiveError("XLSX_ACTIVE_OR_EXTERNAL_CONTENT_UNSUPPORTED")
    if normalized_name.endswith("/vbaproject.bin"):
        raise XlsxArchiveError("XLSX_MACRO_CONTENT_UNSUPPORTED")
    return normalized_name


def _relationship_owner_path(relationship_part: str) -> str:
    if relationship_part.casefold() == "_rels/.rels":
        return ""
    marker = "/_rels/"
    if marker not in relationship_part:
        raise XlsxArchiveError("XLSX_RELATIONSHIP_PART_INVALID")
    owner = relationship_part.replace(marker, "/", 1)
    if not owner.casefold().endswith(".rels"):
        raise XlsxArchiveError("XLSX_RELATIONSHIP_PART_INVALID")
    return owner[:-5]


def _validate_xml_part(name: str, payload: bytes, member_names: set[str]) -> None:
    try:
        root = SafeElementTree.fromstring(payload)
    except (DefusedXmlException, ParseError, ValueError) as exc:
        raise XlsxArchiveError("XLSX_XML_UNSAFE_OR_MALFORMED") from exc

    if name.casefold() == "[content_types].xml":
        for element in root.iter():
            content_type = element.attrib.get("ContentType", "").casefold()
            if "macroenabled" in content_type or "vbaproject" in content_type:
                raise XlsxArchiveError("XLSX_MACRO_CONTENT_UNSUPPORTED")

    if name.casefold().endswith(".rels"):
        owner_path = _relationship_owner_path(name)
        owner_directory = posixpath.dirname(owner_path)
        for element in root.iter():
            target_mode = element.attrib.get("TargetMode", "").casefold()
            target = element.attrib.get("Target")
            if target_mode == "external":
                raise XlsxArchiveError("XLSX_EXTERNAL_RELATIONSHIP_UNSUPPORTED")
            if target is None:
                continue
            if not target or re.search(r"%(?![0-9a-fA-F]{2})", target):
                raise XlsxArchiveError("XLSX_RELATIONSHIP_TARGET_INVALID")
            try:
                parsed_target = urlsplit(target)
                decoded_path = unquote(parsed_target.path, errors="strict")
            except (UnicodeDecodeError, ValueError) as exc:
                raise XlsxArchiveError("XLSX_RELATIONSHIP_TARGET_INVALID") from exc
            if (
                parsed_target.scheme
                or parsed_target.netloc
                or parsed_target.query
                or parsed_target.fragment
                or not decoded_path
                or "\\" in decoded_path
                or "\x00" in decoded_path
                or any(ord(character) < 32 or ord(character) == 127 for character in decoded_path)
                or _SCHEME_PATTERN.match(decoded_path.lstrip("/"))
                or decoded_path.startswith("//")
            ):
                raise XlsxArchiveError("XLSX_RELATIONSHIP_TARGET_INVALID")
            if decoded_path.startswith("/"):
                resolved = posixpath.normpath(decoded_path.lstrip("/")).casefold()
            else:
                resolved = posixpath.normpath(posixpath.join(owner_directory, decoded_path)).casefold()
            if resolved in {"", ".", ".."} or resolved.startswith("../") or resolved not in member_names:
                raise XlsxArchiveError("XLSX_RELATIONSHIP_TARGET_INVALID")


def preflight_xlsx_archive(
    source: BinaryIO,
    *,
    limits: XlsxArchiveLimits | None = None,
) -> XlsxArchiveSummary:
    """Bound and inspect an XLSX ZIP package without extracting filesystem paths.

    The source is copied in bounded chunks into a SpooledTemporaryFile. Central
    directory metadata is checked before any member is decompressed. Every file
    member is then streamed through bounded reads so CRC, actual expanded length,
    and XML safety are checked. No archive extraction is performed.
    """
    if not callable(getattr(source, "read", None)):
        raise TypeError("source must provide a binary read(size) method.")
    if limits is None:
        limits = XlsxArchiveLimits()

    compressed_bytes = 0
    total_uncompressed_bytes = 0
    xml_part_count = 0
    largest_entry_bytes = 0

    try:
        with tempfile.SpooledTemporaryFile(max_size=limits.spool_memory_bytes, mode="w+b") as spool:
            while True:
                chunk = source.read(_CHUNK_SIZE)
                if not isinstance(chunk, (bytes, bytearray, memoryview)):
                    raise XlsxArchiveError("UPLOAD_STREAM_NOT_BINARY")
                if not chunk:
                    break
                if len(chunk) > _CHUNK_SIZE:
                    raise XlsxArchiveError("UPLOAD_STREAM_CHUNK_TOO_LARGE")
                compressed_bytes += len(chunk)
                if compressed_bytes > limits.max_compressed_bytes:
                    raise XlsxArchiveError("XLSX_COMPRESSED_SIZE_LIMIT_EXCEEDED")
                written = spool.write(bytes(chunk))
                if written != len(chunk):
                    raise XlsxArchiveError("XLSX_SPOOL_SHORT_WRITE")

            if compressed_bytes == 0:
                raise XlsxArchiveError("XLSX_ARCHIVE_EMPTY")

            spool.seek(0)
            with zipfile.ZipFile(spool, mode="r", allowZip64=True) as archive:
                infos = archive.infolist()
                if not infos or len(infos) > limits.max_entries:
                    raise XlsxArchiveError("XLSX_ENTRY_COUNT_LIMIT_EXCEEDED")

                names: set[str] = set()
                for info in infos:
                    normalized = _validate_zip_info(info, limits)
                    if normalized in names:
                        raise XlsxArchiveError("ZIP_DUPLICATE_MEMBER")
                    names.add(normalized)
                    total_uncompressed_bytes += info.file_size
                    largest_entry_bytes = max(largest_entry_bytes, info.file_size)
                    if total_uncompressed_bytes > limits.max_total_uncompressed_bytes:
                        raise XlsxArchiveError("XLSX_TOTAL_UNCOMPRESSED_SIZE_LIMIT_EXCEEDED")

                if not _REQUIRED_MEMBERS <= names:
                    raise XlsxArchiveError("XLSX_REQUIRED_PART_MISSING")
                if not any(_WORKSHEET_PATTERN.fullmatch(name) for name in names):
                    raise XlsxArchiveError("XLSX_WORKSHEET_MISSING")

                actual_total = 0
                for info in infos:
                    if info.is_dir():
                        continue

                    normalized = info.filename.casefold()
                    is_xml = normalized.endswith(".xml") or normalized.endswith(".rels")
                    xml_payload = bytearray() if is_xml else None
                    actual_entry = 0

                    with archive.open(info, mode="r") as member:
                        while True:
                            chunk = member.read(_CHUNK_SIZE)
                            if not chunk:
                                break
                            actual_entry += len(chunk)
                            actual_total += len(chunk)
                            if actual_entry > limits.max_entry_uncompressed_bytes:
                                raise XlsxArchiveError("XLSX_MEMBER_ACTUAL_SIZE_LIMIT_EXCEEDED")
                            if actual_total > limits.max_total_uncompressed_bytes:
                                raise XlsxArchiveError("XLSX_TOTAL_ACTUAL_SIZE_LIMIT_EXCEEDED")
                            if xml_payload is not None:
                                xml_payload.extend(chunk)

                    if actual_entry != info.file_size:
                        raise XlsxArchiveError("ZIP_MEMBER_SIZE_MISMATCH")
                    if xml_payload is not None:
                        xml_part_count += 1
                        _validate_xml_part(info.filename, bytes(xml_payload), names)

                return XlsxArchiveSummary(
                    compressed_bytes=compressed_bytes,
                    entry_count=len(infos),
                    uncompressed_bytes=actual_total,
                    xml_part_count=xml_part_count,
                    largest_entry_uncompressed_bytes=largest_entry_bytes,
                )
    except XlsxArchiveError:
        raise
    except (
        zipfile.BadZipFile,
        zipfile.LargeZipFile,
        OSError,
        RuntimeError,
        NotImplementedError,
        ValueError,
    ) as exc:
        raise XlsxArchiveError("XLSX_ARCHIVE_INVALID") from exc
