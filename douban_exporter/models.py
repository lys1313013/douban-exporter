from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from typing import Any, Dict, Optional


MOVIE_TYPES = ("movie", "series")
MOVIE_STATUSES = ("not_started", "in_progress", "completed", "on_hold")


@dataclass(frozen=True)
class DoubanIdentity:
    user_id: str
    nickname: str


@dataclass(frozen=True)
class MovieRecord:
    douban_subject_id: str
    title: str
    type: str
    director: str
    url: str
    status: str
    marked_date: Optional[date]
    rating: Optional[int]
    remark: str

    def validation_error(self) -> Optional[str]:
        if not self.douban_subject_id.isdigit():
            return "douban_subject_id 必须是数字"
        if not self.title.strip():
            return "title 不能为空"
        if len(self.title) > 255:
            return "title 不能超过 255 个字符"
        if self.type not in MOVIE_TYPES:
            return "type 不在允许范围内"
        if len(self.director) > 100:
            return "director 不能超过 100 个字符"
        if not self.url.startswith("https://movie.douban.com/subject/"):
            return "url 不是规范的豆瓣影视条目地址"
        if self.status not in MOVIE_STATUSES:
            return "status 不在允许范围内"
        if self.rating is not None and not 1 <= self.rating <= 5:
            return "rating 必须在 1 到 5 之间"
        if len(self.remark) > 1000:
            return "remark 不能超过 1000 个字符"
        return None

    def to_checkpoint_dict(self) -> Dict[str, Any]:
        value = asdict(self)
        value["marked_date"] = self.marked_date.isoformat() if self.marked_date else None
        return value

    @classmethod
    def from_checkpoint_dict(cls, value: Dict[str, Any]) -> "MovieRecord":
        raw_date = value.get("marked_date")
        return cls(
            douban_subject_id=str(value["douban_subject_id"]),
            title=str(value["title"]),
            type=str(value["type"]),
            director=str(value.get("director") or ""),
            url=str(value["url"]),
            status=str(value["status"]),
            marked_date=date.fromisoformat(raw_date) if raw_date else None,
            rating=int(value["rating"]) if value.get("rating") is not None else None,
            remark=str(value.get("remark") or ""),
        )
