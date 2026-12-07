import json
import os
from pathlib import Path

BASE_DIR = Path(os.path.expanduser("~/.video_downloader"))
CONFIG_PATH = BASE_DIR / "config.json"
DEFAULT_PORT = 9080


def load_port() -> int:
    """读取后端服务端口。配置缺失或非法时返回默认端口。"""
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return DEFAULT_PORT
    port = data.get("port") if isinstance(data, dict) else None
    if isinstance(port, int) and not isinstance(port, bool) and 1 <= port <= 65535:
        return port
    return DEFAULT_PORT


def save_port(port: int) -> None:
    """写入后端服务端口。先写临时文件再替换，避免写一半损坏配置。"""
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    tmp_path = CONFIG_PATH.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps({"port": port}, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_path, CONFIG_PATH)
