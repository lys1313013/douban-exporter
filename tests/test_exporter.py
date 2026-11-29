from datetime import date
from pathlib import Path
import tempfile
import unittest

from openpyxl import load_workbook

from douban_exporter.exporter import export_watched_movies
from douban_exporter.models import DoubanIdentity, MovieRecord
from douban_exporter.parser import ParsedCollectionPage


class FakeClient:
    def __init__(self):
        self.calls = []

    def resolve_identity(self):
        return DoubanIdentity(user_id="test_user", nickname="测试用户")

    def collection_url(self, user_id):
        return f"https://movie.douban.com/people/{user_id}/collect?start=0"

    def fetch_collection_page(self, url, user_id):
        self.calls.append(url)
        record = MovieRecord(
            douban_subject_id="1292052",
            title="肖申克的救赎",
            type="movie",
            director="弗兰克·德拉邦特",
            url="https://movie.douban.com/subject/1292052/",
            status="completed",
            marked_date=date(2025, 8, 12),
            rating=5,
            remark="很喜欢",
        )
        return ParsedCollectionPage(records=[record], next_url=None, total=1)


class ExporterTest(unittest.TestCase):
    def test_export_flow_writes_excel_and_removes_checkpoint(self):
        client = FakeClient()
        messages = []

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output_path = export_watched_movies(
                client=client,
                output_dir=root / "output",
                cache_dir=root / ".cache",
                enrich_titles=False,
                progress=messages.append,
            )

            self.assertTrue(output_path.exists())
            self.assertEqual(1, len(client.calls))
            self.assertFalse((root / ".cache" / "douban-test_user.json").exists())

            workbook = load_workbook(output_path, read_only=True)
            self.assertEqual(["Movies", "_Meta"], workbook.sheetnames)
            self.assertEqual("1292052", workbook["Movies"]["A2"].value)
            workbook.close()

        self.assertTrue(any("导出完成：1 条" in message for message in messages))


if __name__ == "__main__":
    unittest.main()
