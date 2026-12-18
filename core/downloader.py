import re
from pathlib import Path
from typing import Callable

import requests

from core.config import load_download_dir
from core.models import MediaInfo

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
CHUNK_SIZE = 8192
PROGRESS_STEP = 5.0
MAX_NAME_LENGTH = 80


class DownloadError(Exception):
    """下载失败，异常信息即面向用户的文案。"""


def sanitize_filename(name: str) -> str:
    return re.sub(r'[\\/*?:"<>|]', "", str(name or "")).strip()


def _build_filepath(media: MediaInfo, download_dir: Path) -> Path:
    author = sanitize_filename(media.author)[:MAX_NAME_LENGTH] or "Unknown_Author"
    title = sanitize_filename(media.title)[:MAX_NAME_LENGTH] or "Unknown_Title"
    return download_dir / f"{author}_{title}_{media.video_id}.mp4"


def _http_error_message(error: requests.exceptions.HTTPError) -> str:
    status_code = error.response.status_code if error.response is not None else "未知"
    if status_code in (401, 403):
        return "下载认证失败，无法访问视频"
    if status_code == 404:
        return "视频不存在或已删除 (404)"
    if status_code in (500, 502, 503, 504):
        return f"平台服务器异常 ({status_code})"
    return f"下载请求失败，状态码: {status_code}"


def download(media: MediaInfo, on_progress: Callable[[float], None]) -> Path:
    download_dir = load_download_dir()
    download_dir.mkdir(parents=True, exist_ok=True)
    filepath = _build_filepath(media, download_dir)
    headers = {"User-Agent": USER_AGENT, "Referer": media.referer}

    try:
        response = requests.get(
            media.play_url, headers=headers, stream=True, timeout=30, allow_redirects=True
        )
        response.raise_for_status()
    except requests.exceptions.HTTPError as e:
        raise DownloadError(_http_error_message(e)) from e
    except requests.exceptions.ConnectionError as e:
        raise DownloadError("网络连接失败，请检查网络状态或代理设置") from e
    except requests.exceptions.Timeout as e:
        raise DownloadError("下载超时，请稍后重试") from e

    total = int(response.headers.get("content-length", 0))
    downloaded = 0
    reported = 0.0
    with open(filepath, "wb") as f:
        for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
            if not chunk:
                continue
            f.write(chunk)
            downloaded += len(chunk)
            if total > 0:
                percent = downloaded / total * 100
                if percent - reported >= PROGRESS_STEP or percent >= 100:
                    reported = percent
                    on_progress(percent)
    return filepath
