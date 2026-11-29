import unittest

from douban_exporter.title_resolver import _abstract_metadata, _display_title


class TitleResolverTest(unittest.TestCase):
    def test_extracts_chinese_name_from_abstract_title(self):
        self.assertEqual(
            "行尸走肉 第七季",
            _display_title(
                "行尸走肉 第七季 The Walking Dead Season 7\u200e (2016)",
                "The Walking Dead",
            ),
        )

    def test_keeps_plain_chinese_title(self):
        self.assertEqual("小姐", _display_title("小姐 (2016)", "아가씨"))

    def test_abstract_metadata_recognizes_tv_and_director(self):
        metadata = _abstract_metadata(
            {
                "title": "行尸走肉 第七季 The Walking Dead Season 7 (2016)",
                "is_tv": True,
                "subtype": "TV",
                "types": ["剧情", "恐怖"],
                "directors": ["格里高利·尼克特洛"],
            },
            "The Walking Dead",
        )
        self.assertEqual("行尸走肉 第七季", metadata["title"])
        self.assertEqual("series", metadata["type"])
        self.assertEqual("格里高利·尼克特洛", metadata["director"])

    def test_animation_series_is_still_series(self):
        metadata = _abstract_metadata(
            {"title": "灵能百分百", "is_tv": True, "types": ["动画"]},
            "モブサイコ100",
        )
        self.assertEqual("series", metadata["type"])


if __name__ == "__main__":
    unittest.main()
