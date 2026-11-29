from datetime import date
from pathlib import Path
import tempfile
import unittest

from douban_exporter.checkpoint import Checkpoint, load_checkpoint, save_checkpoint
from douban_exporter.models import MovieRecord


class CheckpointTest(unittest.TestCase):
    def test_round_trip_does_not_contain_cookie(self):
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
        checkpoint = Checkpoint(
            user_id="test_user",
            nickname="测试用户",
            next_url=None,
            page_count=1,
            records=[record],
        )

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "checkpoint.json"
            save_checkpoint(path, checkpoint)
            raw = path.read_text(encoding="utf-8")
            restored = load_checkpoint(path, "test_user")

        self.assertNotIn("cookie", raw.lower())
        self.assertIsNotNone(restored)
        assert restored is not None
        self.assertEqual(record, restored.records[0])


if __name__ == "__main__":
    unittest.main()

