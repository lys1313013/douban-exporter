from __future__ import annotations

import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Iterable, List, Tuple

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table, TableStyleInfo

from .models import DoubanIdentity, MOVIE_STATUSES, MOVIE_TYPES, MovieRecord


MOVIE_HEADERS = (
    "douban_subject_id",
    "title",
    "type",
    "director",
    "url",
    "status",
    "marked_date",
    "rating",
    "remark",
)

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FONT = Font(color="FFFFFF", bold=True)
META_KEY_FILL = PatternFill("solid", fgColor="D9EAF7")


def write_workbook(
    output_path: Path,
    identity: DoubanIdentity,
    records: Iterable[MovieRecord],
    exported_at: datetime,
) -> Path:
    movie_records = list(records)
    for record in movie_records:
        error = record.validation_error()
        if error is not None:
            raise ValueError(f"条目 {record.douban_subject_id} 无法写入 Excel：{error}")

    workbook = Workbook()
    movie_sheet = workbook.active
    movie_sheet.title = "Movies"
    meta_sheet = workbook.create_sheet("_Meta")

    _write_movie_sheet(movie_sheet, movie_records)
    _write_meta_sheet(meta_sheet, identity, len(movie_records), exported_at)

    workbook.properties.title = "AIO Life 豆瓣观影导入文件"
    workbook.properties.subject = "豆瓣看过记录"
    workbook.properties.creator = "douban-exporter"
    workbook.properties.created = exported_at.replace(tzinfo=None)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{output_path.stem}.", suffix=".xlsx", dir=str(output_path.parent)
    )
    os.close(descriptor)
    temporary_path = Path(temporary_name)
    try:
        workbook.save(temporary_path)
        os.replace(str(temporary_path), str(output_path))
    finally:
        workbook.close()
        if temporary_path.exists():
            temporary_path.unlink()
    return output_path


def _write_movie_sheet(sheet, records: List[MovieRecord]) -> None:
    sheet.append(MOVIE_HEADERS)
    _style_header(sheet[1])

    for record in records:
        sheet.append(
            (
                record.douban_subject_id,
                record.title,
                record.type,
                record.director,
                record.url,
                record.status,
                record.marked_date,
                record.rating,
                record.remark,
            )
        )
        row = sheet.max_row
        for column in (1, 2, 3, 4, 5, 6, 9):
            _set_text(sheet.cell(row=row, column=column), str(sheet.cell(row=row, column=column).value or ""))
        sheet.cell(row=row, column=1).number_format = "@"
        sheet.cell(row=row, column=5).hyperlink = record.url
        sheet.cell(row=row, column=5).style = "Hyperlink"
        if record.marked_date is not None:
            sheet.cell(row=row, column=7).number_format = "yyyy-mm-dd"
        sheet.cell(row=row, column=9).alignment = Alignment(wrap_text=True, vertical="top")

    _finish_movie_layout(sheet)

    validation_end_row = max(1001, sheet.max_row)
    type_validation = DataValidation(
        type="list", formula1='"' + ",".join(MOVIE_TYPES) + '"', allow_blank=False
    )
    status_validation = DataValidation(
        type="list", formula1='"' + ",".join(MOVIE_STATUSES) + '"', allow_blank=False
    )
    rating_validation = DataValidation(
        type="whole", operator="between", formula1="1", formula2="5", allow_blank=True
    )
    sheet.add_data_validation(type_validation)
    sheet.add_data_validation(status_validation)
    sheet.add_data_validation(rating_validation)
    type_validation.add(f"C2:C{validation_end_row}")
    status_validation.add(f"F2:F{validation_end_row}")
    rating_validation.add(f"H2:H{validation_end_row}")

    if records:
        table = Table(displayName="MoviesTable", ref=f"A1:I{sheet.max_row}")
        table.tableStyleInfo = TableStyleInfo(
            name="TableStyleMedium2",
            showFirstColumn=False,
            showLastColumn=False,
            showRowStripes=True,
            showColumnStripes=False,
        )
        sheet.add_table(table)


def _write_meta_sheet(sheet, identity: DoubanIdentity, record_count: int, exported_at: datetime) -> None:
    rows: List[Tuple[str, object]] = [
        ("format", "aio-life-movie-import"),
        ("version", 1),
        ("source", "douban"),
        ("douban_user_id", identity.user_id),
        ("douban_nickname", identity.nickname),
        ("exported_at", exported_at.isoformat(timespec="seconds")),
        ("record_count", record_count),
    ]
    sheet.append(("key", "value"))
    _style_header(sheet[1])

    for key, value in rows:
        sheet.append((key, value))
        row = sheet.max_row
        sheet.cell(row=row, column=1).fill = META_KEY_FILL
        sheet.cell(row=row, column=1).font = Font(bold=True)
        if isinstance(value, str):
            _set_text(sheet.cell(row=row, column=2), value)

    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:B{sheet.max_row}"
    sheet.column_dimensions["A"].width = 22
    sheet.column_dimensions["B"].width = 42


def _finish_movie_layout(sheet) -> None:
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:I{max(1, sheet.max_row)}"
    sheet.row_dimensions[1].height = 24

    widths = {
        "A": 20,
        "B": 34,
        "C": 16,
        "D": 26,
        "E": 50,
        "F": 18,
        "G": 16,
        "H": 12,
        "I": 45,
    }
    for column, width in widths.items():
        sheet.column_dimensions[column].width = width


def _style_header(cells) -> None:
    for cell in cells:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")


def _set_text(cell, value: str) -> None:
    cell.value = value
    cell.data_type = "s"
