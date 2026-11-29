import unittest

from douban_exporter.client import DoubanClient, normalize_cookie
from douban_exporter.errors import CookieInvalidError, ExporterError


class ClientTest(unittest.TestCase):
    def test_normalize_cookie_accepts_header_prefix(self):
        self.assertEqual("a=1; b=2", normalize_cookie("Cookie: a=1; b=2"))

    def test_normalize_cookie_rejects_newline(self):
        with self.assertRaises(CookieInvalidError):
            normalize_cookie("a=1\nb=2")

    def test_collection_url_is_fixed_to_movie_douban(self):
        client = DoubanClient("a=1")
        try:
            self.assertEqual(
                "https://movie.douban.com/people/test_user/collect"
                "?start=0&sort=time&rating=all&filter=all&mode=grid",
                client.collection_url("test_user"),
            )
        finally:
            client.close()

    def test_rejects_external_pagination_url(self):
        with self.assertRaises(ExporterError):
            DoubanClient._validate_collection_url(
                "https://example.com/people/test_user/collect?start=15", "test_user"
            )


if __name__ == "__main__":
    unittest.main()

