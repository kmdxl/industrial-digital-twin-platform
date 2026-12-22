from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.xml import DEFUSEDXML
from python_calamine import CalamineWorkbook


def _write_formula_workbook(path: Path) -> None:
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "production_records"
    worksheet.append(["total_count"])
    worksheet["A2"] = "=SUM(1, 2)"
    workbook.save(path)


def test_openpyxl_detects_formula_cells_in_read_only_mode(tmp_path: Path) -> None:
    source = tmp_path / "formula.xlsx"
    _write_formula_workbook(source)

    workbook = load_workbook(
        source,
        read_only=True,
        data_only=False,
        keep_links=False,
    )
    try:
        worksheet = workbook["production_records"]
        formula_coordinates = [
            cell.coordinate
            for row in worksheet.iter_rows()
            for cell in row
            if cell.data_type == "f"
        ]
    finally:
        workbook.close()

    assert formula_coordinates == ["A2"]


def test_openpyxl_uses_defusedxml_when_installed() -> None:
    # The parser flag is selected by openpyxl at import time.
    assert DEFUSEDXML is True


def test_python_calamine_does_not_expose_formula_text_api(tmp_path: Path) -> None:
    source = tmp_path / "formula.xlsx"
    _write_formula_workbook(source)

    workbook = CalamineWorkbook.from_path(str(source))
    worksheet = workbook.get_sheet_by_name("production_records")
    values = worksheet.to_python(skip_empty_area=False)

    assert not callable(getattr(worksheet, "iter_formulas", None))
    assert not any(
        isinstance(value, str) and value.startswith("=")
        for row in values
        for value in row
    )
