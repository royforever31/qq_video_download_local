"""下载历史记录，持久化到 JSON。"""

import json
import logging
import os
import threading

from core.config import BASE_DIR

logger = logging.getLogger(__name__)

HISTORY_PATH = BASE_DIR / "history.json"
_lock = threading.Lock()


def load_all() -> list[dict]:
    try:
        data = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return data if isinstance(data, list) else []


def _save_all(items: list[dict]) -> None:
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    tmp_path = HISTORY_PATH.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_path, HISTORY_PATH)


def append(item: dict) -> None:
    """追加一条下载记录，相同 video_id 只保留最新一条。"""
    with _lock:
        items = load_all()
        items = [i for i in items if i.get("video_id") != item.get("video_id")]
        items.append(item)
        _save_all(items)


def load_page(offset: int, limit: int) -> tuple[list[dict], bool]:
    """按创建时间倒序分页返回记录，以及是否还有更多。"""
    items = load_all()
    items.sort(key=lambda i: i.get("created_at", 0), reverse=True)
    page = items[offset:offset + limit]
    return page, offset + limit < len(items)


def prune_missing() -> int:
    """删除本地文件已不存在的记录，返回删除条数。"""
    with _lock:
        items = load_all()
        kept = [
            i for i in items
            if i.get("file_path") and os.path.exists(i["file_path"])
        ]
        removed = len(items) - len(kept)
        if removed:
            _save_all(kept)
            logger.info("清理了 %s 条文件已丢失的历史记录", removed)
        return removed
