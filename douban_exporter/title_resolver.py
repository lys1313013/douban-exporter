from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List

import requests

from .models import MovieRecord


ProgressCallback = Callable[[str], None]
REXXAR_URL = "https://m.douban.com/rexxar/api/v2/{media_type}/{subject_id}"
ABSTRACT_URL = "https://movie.douban.com/j/subject_abstract?subject_id={subject_id}"
HEADERS = {
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "User-Agent": (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) "
        "AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1"
    ),
}


def resolve_chinese_titles(
    records: Iterable[MovieRecord],
    cache_path: Path,
    progress: ProgressCallback,
) -> List[MovieRecord]:
    """补全中文片名、影视类型和导演，不发送用户 Cookie。"""
    source = list(records)
    cache = _load_cache(cache_path)
    session = requests.Session()
    resolved: List[MovieRecord] = []
    changed = False
    try:
        for index, record in enumerate(source, 1):
            metadata = cache.get(record.douban_subject_id, {})
            if not metadata.get("complete"):
                fetched = _fetch_metadata(session, record.douban_subject_id, record.title)
                if fetched:
                    metadata = {**metadata, **fetched, "complete": True}
                    cache[record.douban_subject_id] = metadata
                    changed = True
            resolved.append(_with_metadata(record, metadata))
            if index == len(source) or index % 10 == 0:
                progress(f"条目信息：已处理 {index} / {len(source)} 条")
    finally:
        session.close()
    if changed:
        _save_cache(cache_path, cache)
    return resolved


def _fetch_metadata(
    session: requests.Session, subject_id: str, original_title: str
) -> Dict[str, str]:
    # 摘要接口一次即可取得中文组合标题、TV 标记、题材和导演。
    try:
        response = session.get(
            ABSTRACT_URL.format(subject_id=subject_id),
            headers={**HEADERS, "Referer": "https://movie.douban.com/"},
            timeout=10,
        )
        if response.ok:
            subject = response.json().get("subject") or {}
            if isinstance(subject, dict) and subject.get("title"):
                return _abstract_metadata(subject, original_title)
    except (requests.RequestException, ValueError, AttributeError):
        pass

    # 摘要接口失败时，回退到 AIO Life 使用的 Rexxar movie/tv 接口。
    for media_type in ("movie", "tv"):
        try:
            response = session.get(
                REXXAR_URL.format(media_type=media_type, subject_id=subject_id),
                headers={
                    **HEADERS,
                    "Referer": f"https://m.douban.com/movie/subject/{subject_id}/",
                },
                timeout=10,
            )
            if not response.ok:
                continue
            data = response.json()
            title = data.get("title")
            if isinstance(title, str) and title.strip():
                result = {"title": title.strip()}
                if data.get("episodes_count"):
                    result["type"] = "series"
                return result
        except (requests.RequestException, ValueError, AttributeError):
            continue
    return {}


def _abstract_metadata(subject: Dict[str, Any], original_title: str) -> Dict[str, str]:
    result = {"title": _display_title(str(subject["title"]), original_title)}
    if (
        subject.get("is_tv") is True
        or str(subject.get("subtype") or "").upper() == "TV"
        or bool(subject.get("episodes_count"))
    ):
        result["type"] = "series"
    else:
        result["type"] = "movie"
    directors = subject.get("directors") or []
    if directors:
        result["director"] = str(directors[0]).strip()
    return result


def _display_title(value: str, original_title: str) -> str:
    title = value.replace("\u200e", "").strip()
    title = re.sub(r"\s*\(\d{4}\)\s*$", "", title).strip()
    original = original_title.strip()
    if original:
        position = title.casefold().find(original.casefold())
        if position > 0:
            chinese_title = title[:position].strip(" /·-")
            if chinese_title:
                return chinese_title
    return title


def _with_metadata(record: MovieRecord, metadata: Dict[str, Any]) -> MovieRecord:
    return MovieRecord(
        douban_subject_id=record.douban_subject_id,
        title=str(metadata.get("title") or record.title)[:255],
        type=str(
            metadata.get("type")
            or ("series" if record.type == "series" else "movie")
        ),
        director=str(metadata.get("director") or record.director)[:100],
        url=record.url,
        status=record.status,
        marked_date=record.marked_date,
        rating=record.rating,
        remark=record.remark,
    )


def _load_cache(path: Path) -> Dict[str, Dict[str, Any]]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(value, dict):
            result: Dict[str, Dict[str, Any]] = {}
            for key, metadata in value.items():
                if isinstance(metadata, dict):
                    result[str(key)] = metadata
                elif metadata:
                    # 兼容旧版仅缓存片名的格式；缺失的类型和导演会重新获取。
                    result[str(key)] = {"title": str(metadata)}
            return result
    except (OSError, ValueError, TypeError):
        pass
    return {}


def _save_cache(path: Path, cache: Dict[str, Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=".titles.", suffix=".json", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(cache, handle, ensure_ascii=False, indent=2, sort_keys=True)
        os.replace(temporary_name, path)
    finally:
        temporary_path = Path(temporary_name)
        if temporary_path.exists():
            temporary_path.unlink()
