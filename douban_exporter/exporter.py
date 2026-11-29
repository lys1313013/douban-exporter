from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional

from .checkpoint import Checkpoint, load_checkpoint, save_checkpoint
from .client import DoubanClient
from .errors import ExporterError
from .models import DoubanIdentity, MovieRecord
from .title_resolver import resolve_chinese_titles
from .workbook import write_workbook


ProgressCallback = Callable[[str], None]


def export_watched_movies(
    client: DoubanClient,
    output_dir: Path,
    cache_dir: Path,
    resume: bool = True,
    max_pages: int = 1000,
    max_records: int = 10000,
    page_limit: Optional[int] = None,
    enrich_titles: bool = True,
    progress: Optional[ProgressCallback] = None,
) -> Path:
    notify = progress or (lambda _: None)
    identity = client.resolve_identity()
    notify(f"已识别豆瓣账号：{identity.nickname}（{identity.user_id}）")

    checkpoint_path = cache_dir / f"douban-{identity.user_id}.json"
    checkpoint = load_checkpoint(checkpoint_path, identity.user_id) if resume else None

    if checkpoint is not None:
        records = checkpoint.records
        next_url = checkpoint.next_url
        page_count = checkpoint.page_count
        notify(f"从断点继续：已读取 {len(records)} 条、{page_count} 页")
    else:
        records = []
        next_url = client.collection_url(identity.user_id)
        page_count = 0

    records_by_id: Dict[str, MovieRecord] = {
        record.douban_subject_id: record for record in records
    }
    seen_urls = set()

    while next_url is not None:
        if next_url in seen_urls:
            raise ExporterError("豆瓣分页地址出现循环，已停止导出")
        if page_count >= max_pages:
            raise ExporterError(f"分页数量超过安全上限 {max_pages}")
        seen_urls.add(next_url)

        page = client.fetch_collection_page(next_url, identity.user_id)
        page_count += 1
        for record in page.records:
            records_by_id.setdefault(record.douban_subject_id, record)

        if len(records_by_id) > max_records:
            raise ExporterError(f"记录数量超过安全上限 {max_records}")

        records = list(records_by_id.values())
        next_url = page.next_url
        save_checkpoint(
            checkpoint_path,
            Checkpoint(
                user_id=identity.user_id,
                nickname=identity.nickname,
                next_url=next_url,
                page_count=page_count,
                records=records,
            ),
        )
        total_text = str(page.total) if page.total is not None else "未知"
        notify(f"第 {page_count} 页完成：已读取 {len(records)} / {total_text} 条")
        if page_limit is not None and page_count >= page_limit:
            notify(f"已达到页数限制：仅导出前 {page_limit} 页")
            next_url = None
            break

    if enrich_titles:
        records = resolve_chinese_titles(
            records,
            cache_dir / "douban-title-cache.json",
            notify,
        )
    exported_at = datetime.now().astimezone()
    filename = (
        f"douban-movies-{identity.user_id}-"
        f"{exported_at.strftime('%Y%m%d%H%M%S')}.xlsx"
    )
    output_path = write_workbook(
        output_dir / filename,
        DoubanIdentity(user_id=identity.user_id, nickname=identity.nickname),
        records,
        exported_at,
    )

    if checkpoint_path.exists():
        checkpoint_path.unlink()
    notify(f"导出完成：{len(records)} 条")
    return output_path
