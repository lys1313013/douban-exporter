from datetime import date, datetime, timezone
from pathlib import Path
import tempfile
import unittest

from openpyxl import load_workbook

from douban_exporter.models import DoubanIdentity, MovieRecord
from douban_exporter.workbook import MOVIE_HEADERS, write_workbook


class WorkbookTest(unittest.TestCase):
    def test_write_contract_workbook(self):
        record = MovieRecord(
            douban_subject_id="1292052",
            title="=不应成为公式",
            type="movie",
            director="弗兰克·德拉邦特",
            url="https://movie.douban.com/subject/1292052/",
            status="completed",
            marked_date=date(2025, 8, 12),
            rating=5,
            remark="很喜欢",
        )

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "movies.xlsx"
            write_workbook(
                path,
                DoubanIdentity(user_id="test_user", nickname="测试用户"),
                [record],
                datetime(2026, 9, 8, 12, 30, tzinfo=timezone.utc),
            )
            workbook = load_workbook(path, data_only=False)

            self.assertEqual(["Movies", "_Meta"], workbook.sheetnames)
            movie_sheet = workbook["Movies"]
            self.assertEqual(list(MOVIE_HEADERS), [cell.value for cell in movie_sheet[1]])
            self.assertEqual("movie", movie_sheet["C2"].value)
            self.assertEqual("completed", movie_sheet["F2"].value)
            self.assertEqual("=不应成为公式", movie_sheet["B2"].value)
            self.assertEqual("s", movie_sheet["B2"].data_type)
            self.assertEqual("1292052", movie_sheet["A2"].value)
            self.assertEqual(datetime(2025, 8, 12), movie_sheet["G2"].value)
            self.assertEqual(5, movie_sheet["H2"].value)

            meta_values = {
                row[0].value: row[1].value for row in workbook["_Meta"].iter_rows(min_row=2)
            }
            self.assertEqual("aio-life-movie-import", meta_values["format"])
            self.assertEqual(1, meta_values["version"])
            self.assertEqual("test_user", meta_values["douban_user_id"])
            self.assertEqual(1, meta_values["record_count"])
            workbook.close()


if __name__ == "__main__":
    unittest.main()
