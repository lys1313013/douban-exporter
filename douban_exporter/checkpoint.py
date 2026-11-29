from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from .errors import CheckpointError
from .models import MovieRecord


CHECKPOINT_VERSION = 1


@dataclass(frozen=True)
class Checkpoint:
    user_id: str
    nickname: str
    next_url: Optional[str]
    page_count: int
    records: List[MovieRecord]


def load_checkpoint(path: Path, expected_user_id: str) -> Optional[Checkpoint]:
    if not path.exists():
        return None

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("version") != CHECKPOINT_VERSION:
            raise CheckpointError("断点文件版本不兼容，请删除 .cache 后重新导出")
        if payload.get("user_id") != expected_user_id:
            raise CheckpointError("断点文件属于其他豆瓣账号")
        records = [MovieRecord.from_checkpoint_dict(item) for item in payload["records"]]
        return Checkpoint(
            user_id=expected_user_id,
            nickname=str(payload.get("nickname") or expected_user_id),
            next_url=payload.get("next_url"),
            page_count=int(payload.get("page_count") or 0),
            records=records,
        )
    except CheckpointError:
        raise
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise CheckpointError("断点文件损坏，请删除 .cache 后重新导出") from exc


def save_checkpoint(path: Path, checkpoint: Checkpoint) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload: Dict[str, Any] = {
        "version": CHECKPOINT_VERSION,
        "user_id": checkpoint.user_id,
        "nickname": checkpoint.nickname,
        "next_url": checkpoint.next_url,
        "page_count": checkpoint.page_count,
        "records": [record.to_checkpoint_dict() for record in checkpoint.records],
    }

    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, separators=(",", ":"))
        os.replace(str(temporary_path), str(path))
    finally:
        if temporary_path.exists():
            temporary_path.unlink()

