from __future__ import annotations

import io
import os
import stat
import warnings
import zipfile

import pytest
from openpyxl import Workbook
from xlsx_archive_security_spike import (
    XlsxArchiveError,
    XlsxArchiveLimits,
    preflight_xlsx_archive,
)


def _valid_xlsx_bytes() -> bytes:
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "production_records"
    worksheet.append(["machine_code", "product_code", "period_start", "period_end", "total_count"])
    worksheet.append(["M-01", "P-01", "2026-01-01T08:00:00Z", "2026-01-01T09:00:00Z", 0])
    target = io.BytesIO()
    workbook.save(target)
    return target.getvalue()


def _rewrite_zip(
    source: bytes,
    *,
    replacements: dict[str, bytes] | None = None,
    additions: list[tuple[str, bytes, int, int | None]] | None = None,
    duplicate: str | None = None,
) -> bytes:
    replacements = replacements or {}
    additions = additions or []
    output = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(source), "r") as original:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with zipfile.ZipFile(output, "w", allowZip64=True) as rewritten:
                for info in original.infolist():
                    payload = replacements.get(info.filename)
                    if payload is None:
                        payload = original.read(info)
                    rewritten.writestr(info, payload)
                for name, payload, compression, external_attr in additions:
                    info = zipfile.ZipInfo(name)
                    info.compress_type = compression
                    if external_attr is not None:
                        info.external_attr = external_attr
                    rewritten.writestr(info, payload)
                if duplicate is not None:
                    rewritten.writestr(duplicate, b"duplicate member")
    return output.getvalue()


def test_valid_openpyxl_workbook_passes_bounded_zip_and_xml_preflight() -> None:
    source = _valid_xlsx_bytes()
    summary = preflight_xlsx_archive(io.BytesIO(source))

    assert summary.compressed_bytes == len(source)
    assert summary.entry_count >= 5
    assert summary.uncompressed_bytes > 0
    assert summary.xml_part_count >= 3


def test_compressed_upload_limit_is_enforced_before_zip_open() -> None:
    source = _valid_xlsx_bytes()
    limits = XlsxArchiveLimits(max_compressed_bytes=len(source) - 1)

    with pytest.raises(XlsxArchiveError, match="XLSX_COMPRESSED_SIZE_LIMIT_EXCEEDED"):
        preflight_xlsx_archive(io.BytesIO(source), limits=limits)


def test_entry_count_limit_rejects_archive_with_too_many_members() -> None:
    source = _valid_xlsx_bytes()
    summary = preflight_xlsx_archive(io.BytesIO(source))
    additions = [
        (f"custom/item-{index}.bin", os.urandom(16), zipfile.ZIP_STORED, None)
        for index in range(3)
    ]
    oversized = _rewrite_zip(source, additions=additions)
    limits = XlsxArchiveLimits(max_entries=summary.entry_count + 2)

    with pytest.raises(XlsxArchiveError, match="XLSX_ENTRY_COUNT_LIMIT_EXCEEDED"):
        preflight_xlsx_archive(io.BytesIO(oversized), limits=limits)


def test_per_entry_uncompressed_size_limit_rejects_large_member() -> None:
    source = _valid_xlsx_bytes()
    summary = preflight_xlsx_archive(io.BytesIO(source))
    payload = os.urandom(summary.largest_entry_uncompressed_bytes + 128)
    oversized = _rewrite_zip(
        source,
        additions=[("custom/large.bin", payload, zipfile.ZIP_STORED, None)],
    )
    limits = XlsxArchiveLimits(
        max_entry_uncompressed_bytes=summary.largest_entry_uncompressed_bytes + 64,
        max_total_uncompressed_bytes=64 * 1024 * 1024,
    )

    with pytest.raises(XlsxArchiveError, match="ZIP_MEMBER_TOO_LARGE"):
        preflight_xlsx_archive(io.BytesIO(oversized), limits=limits)


def test_total_uncompressed_size_limit_rejects_combined_member_sizes() -> None:
    source = _valid_xlsx_bytes()
    summary = preflight_xlsx_archive(io.BytesIO(source))
    payload = os.urandom(2048)
    oversized = _rewrite_zip(
        source,
        additions=[("custom/extra.bin", payload, zipfile.ZIP_STORED, None)],
    )
    limits = XlsxArchiveLimits(
        max_total_uncompressed_bytes=summary.uncompressed_bytes + 1024,
        max_entry_uncompressed_bytes=16 * 1024 * 1024,
    )

    with pytest.raises(XlsxArchiveError, match="XLSX_TOTAL_UNCOMPRESSED_SIZE_LIMIT_EXCEEDED"):
        preflight_xlsx_archive(io.BytesIO(oversized), limits=limits)


def test_high_compression_ratio_is_rejected() -> None:
    source = _valid_xlsx_bytes()
    payload = b"A" * (256 * 1024)
    oversized = _rewrite_zip(
        source,
        additions=[("custom/repetitive.txt", payload, zipfile.ZIP_DEFLATED, None)],
    )

    with pytest.raises(XlsxArchiveError, match="ZIP_COMPRESSION_RATIO_EXCEEDED"):
        preflight_xlsx_archive(io.BytesIO(oversized))


@pytest.mark.parametrize("member_name", ["../escape.xml", "/absolute.xml", r"xl\..\escape.xml", "xl//empty.xml"])
def test_unsafe_member_paths_are_rejected(member_name: str) -> None:
    source = _valid_xlsx_bytes()
    archive = _rewrite_zip(
        source,
        additions=[(member_name, b"unsafe", zipfile.ZIP_STORED, None)],
    )

    with pytest.raises(XlsxArchiveError, match="ZIP_MEMBER_PATH_INVALID"):
        preflight_xlsx_archive(io.BytesIO(archive))


def test_duplicate_member_names_are_rejected() -> None:
    source = _valid_xlsx_bytes()
    archive = _rewrite_zip(source, duplicate="xl/workbook.xml")

    with pytest.raises(XlsxArchiveError, match="ZIP_DUPLICATE_MEMBER"):
        preflight_xlsx_archive(io.BytesIO(archive))


def test_symbolic_link_member_is_rejected() -> None:
    source = _valid_xlsx_bytes()
    symlink_attr = (stat.S_IFLNK | 0o777) << 16
    archive = _rewrite_zip(
        source,
        additions=[("custom/link", b"target", zipfile.ZIP_STORED, symlink_attr)],
    )

    with pytest.raises(XlsxArchiveError, match="ZIP_SYMLINK_MEMBER"):
        preflight_xlsx_archive(io.BytesIO(archive))


@pytest.mark.parametrize(
    "member",
    [
        "xl/vbaProject.bin",
        "xl/externalLinks/externalLink1.xml",
        "xl/embeddings/oleObject1.bin",
        "xl/activeX/activeX1.bin",
    ],
)
def test_macro_external_link_and_embedded_active_content_are_rejected(member: str) -> None:
    source = _valid_xlsx_bytes()
    archive = _rewrite_zip(
        source,
        additions=[(member, b"active-content", zipfile.ZIP_STORED, None)],
    )

    with pytest.raises(
        XlsxArchiveError,
        match="XLSX_ACTIVE_OR_EXTERNAL_CONTENT_UNSUPPORTED|XLSX_MACRO_CONTENT_UNSUPPORTED",
    ):
        preflight_xlsx_archive(io.BytesIO(archive))


@pytest.mark.parametrize(
    "target",
    [
        "../../../../../outside.xml",
        "%2e%2e/%2e%2e/outside.xml",
        "https://example.invalid/book.xlsx",
        "//example.invalid/book.xlsx",
        r"..\\..\\outside.xml",
    ],
)
def test_unsafe_internal_relationship_targets_are_rejected(target: str) -> None:
    source = _valid_xlsx_bytes()
    with zipfile.ZipFile(io.BytesIO(source), "r") as original:
        rels = original.read("xl/_rels/workbook.xml.rels")
    relationship = (
        b'<Relationship Id="rIdUnsafe" '
        b'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        + f'Target="{target}"'.encode()
        + b"/>"
    )
    root = rels.replace(b"</Relationships>", relationship + b"</Relationships>")
    archive = _rewrite_zip(source, replacements={"xl/_rels/workbook.xml.rels": root})

    with pytest.raises(XlsxArchiveError, match="XLSX_RELATIONSHIP_TARGET_INVALID"):
        preflight_xlsx_archive(io.BytesIO(archive))


def test_relationship_target_mode_external_is_rejected() -> None:
    source = _valid_xlsx_bytes()
    with zipfile.ZipFile(io.BytesIO(source), "r") as original:
        rels = original.read("_rels/.rels")
    external_relationship = (
        b'<Relationship Id="rIdExternal" '
        b'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        b'Target="https://example.invalid/book.xlsx" TargetMode="External"/>'
    )
    root = rels.replace(b"</Relationships>", external_relationship + b"</Relationships>")
    archive = _rewrite_zip(source, replacements={"_rels/.rels": root})

    with pytest.raises(XlsxArchiveError, match="XLSX_EXTERNAL_RELATIONSHIP_UNSUPPORTED"):
        preflight_xlsx_archive(io.BytesIO(archive))


def test_xml_doctype_and_entity_payload_is_rejected_by_defusedxml() -> None:
    source = _valid_xlsx_bytes()
    malicious = (
        b'<!DOCTYPE workbook [<!ENTITY xxe "unsafe">]>'
        b'<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        b'<sheets><sheet name="&xxe;" sheetId="1"/></sheets></workbook>'
    )
    archive = _rewrite_zip(source, replacements={"xl/workbook.xml": malicious})

    with pytest.raises(XlsxArchiveError, match="XLSX_XML_UNSAFE_OR_MALFORMED"):
        preflight_xlsx_archive(io.BytesIO(archive))


def test_missing_required_workbook_part_is_rejected() -> None:
    source = _valid_xlsx_bytes()
    output = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(source), "r") as original:
        with zipfile.ZipFile(output, "w") as rewritten:
            for info in original.infolist():
                if info.filename != "xl/workbook.xml":
                    rewritten.writestr(info, original.read(info))

    with pytest.raises(XlsxArchiveError, match="XLSX_REQUIRED_PART_MISSING"):
        preflight_xlsx_archive(io.BytesIO(output.getvalue()))


def test_binary_member_actual_crc_and_length_are_checked() -> None:
    source = _valid_xlsx_bytes()
    archive = _rewrite_zip(
        source,
        additions=[("custom/payload.bin", os.urandom(4096), zipfile.ZIP_DEFLATED, None)],
    )
    summary = preflight_xlsx_archive(io.BytesIO(archive))

    assert summary.uncompressed_bytes >= 4096
