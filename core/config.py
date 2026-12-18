import json
import os
from pathlib import Path

BASE_DIR = Path(os.path.expanduser("~/.video_downloader"))
CONFIG_PATH = BASE_DIR / "config.json"
DEFAULT_PORT = 9080
DEFAULT_DOWNLOAD_DIR = Path.home() / "Downloads" / "VideoDownloader"


def _load_config() -> dict:
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_config(data: dict) -> None:
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    tmp_path = CONFIG_PATH.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_path, CONFIG_PATH)


def load_port() -> int:
    """读取后端服务端口。配置缺失或非法时返回默认端口。"""
    port = _load_config().get("port")
    if isinstance(port, int) and not isinstance(port, bool) and 1 <= port <= 65535:
        return port
    return DEFAULT_PORT


def load_download_dir() -> Path:
    """读取下载目录。配置缺失或非法时返回默认下载目录。"""
    value = _load_config().get("download_dir")
    if isinstance(value, str) and value.strip():
        return Path(os.path.expanduser(value.strip()))
    return DEFAULT_DOWNLOAD_DIR


def save_settings(port: int, download_dir: Path) -> None:
    """保存端口与下载目录，保留配置中的其它字段。"""
    data = _load_config()
    data["port"] = port
    data["download_dir"] = str(download_dir)
    _save_config(data)
