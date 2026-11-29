from datetime import date
from pathlib import Path
import unittest

from douban_exporter.errors import PageParseError
from douban_exporter.parser import parse_collection_page, parse_identity


FIXTURES = Path(__file__).parent / "fixtures"


class ParserTest(unittest.TestCase):
    def test_parse_identity(self):
        html = (FIXTURES / "profile.html").read_text(encoding="utf-8")

        identity = parse_identity(html, "https://www.douban.com/people/test_user/")

        self.assertEqual("test_user", identity.user_id)
        self.assertEqual("测试用户", identity.nickname)

    def test_parse_collection_page(self):
        html = (FIXTURES / "collection_page.html").read_text(encoding="utf-8")
        page_url = (
            "https://movie.douban.com/people/test_user/collect"
            "?start=0&sort=time&rating=all&filter=all&mode=grid"
        )

        page = parse_collection_page(html, page_url)

        self.assertEqual(20, page.total)
        self.assertIn("start=15", page.next_url or "")
        self.assertEqual(2, len(page.records))

        movie = page.records[0]
        self.assertEqual("1292052", movie.douban_subject_id)
        self.assertEqual("肖申克的救赎", movie.title)
        self.assertEqual("movie", movie.type)
        self.assertEqual("弗兰克·德拉邦特", movie.director)
        self.assertEqual(date(2025, 8, 12), movie.marked_date)
        self.assertEqual(5, movie.rating)
        self.assertEqual("很喜欢", movie.remark)

        series = page.records[1]
        self.assertEqual("series", series.type)
        self.assertIsNone(series.rating)

    def test_unknown_page_is_not_silently_exported_as_empty(self):
        with self.assertRaises(PageParseError):
            parse_collection_page(
                "<html><head><title>结构已改变</title></head><body></body></html>",
                "https://movie.douban.com/people/test_user/collect?start=0",
            )

    def test_empty_collection_is_supported(self):
        page = parse_collection_page(
            "<html><body><div>还没有看过任何影视</div></body></html>",
            "https://movie.douban.com/people/test_user/collect?start=0",
        )
        self.assertEqual([], page.records)
        self.assertIsNone(page.next_url)


if __name__ == "__main__":
    unittest.main()
