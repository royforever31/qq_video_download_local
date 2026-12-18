import logging
import os
import subprocess
import sys
import threading
import time
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, Field
import psutil

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import history
from core.browser import BrowserManager
from core.config import load_download_dir, load_port, save_settings
from core.downloader import DownloadError, download
from core.installer import InstallError, install_chrome
from core.platforms import UnsupportedPlatformError, extract_urls, find_platform
from core.platforms import douyin
from core.tasks import task_store

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

PARENT_WATCH_INTERVAL = 2.0
BROWSER_MISSING_MESSAGE = "未检测到 Chrome 或 Edge 浏览器"


def _watch_parent() -> None:
    """Tauri 主进程消失时优雅退出，避免 sidecar 与 Chrome 变成孤儿进程。

    用 psutil.pid_exists 而非 os.kill(pid, 0)：后者在 Windows 上会真的终止目标进程。
    """
    parent_pid = int(os.environ.get("TAURI_PID") or 0)
    if not parent_pid:
        return
    while True:
        time.sleep(PARENT_WATCH_INTERVAL)
        if not psutil.pid_exists(parent_pid):
            logger.info("Tauri 主进程已退出，关闭浏览器并退出")
            BrowserManager.close_all()
            os._exit(0)


@asynccontextmanager
async def lifespan(app: FastAPI):
    threading.Thread(target=_watch_parent, daemon=True).start()
    threading.Thread(target=history.prune_missing, daemon=True).start()
    yield
    BrowserManager.close_all()


app = FastAPI(title="Video Downloader API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class CreateDownloadsRequest(BaseModel):
    text: str


class TaskIdsRequest(BaseModel):
    task_ids: list[int]


class FileRequest(BaseModel):
    file_path: str


class HistoryResponse(BaseModel):
    items: list[dict]
    has_more: bool


class AuthStatusResponse(BaseModel):
    logged_in: bool
    error: str | None = None


class LoginResponse(BaseModel):
    opened: bool


class CreateDownloadsResponse(BaseModel):
    task_ids: list[int]


class SuccessResponse(BaseModel):
    success: bool


class SettingsResponse(BaseModel):
    port: int
    download_dir: str


class SettingsUpdate(BaseModel):
    port: int = Field(ge=1, le=65535)
    download_dir: str


def _process_tasks(task_ids: list[int]) -> None:
    for task_id in task_ids:
        task = task_store.get(task_id)
        if task is None:
            continue

        try:
            platform = find_platform(task.source_url)
        except UnsupportedPlatformError:
            task_store.update(task_id, status="failed", error="暂不支持该平台")
            continue

        task_store.update(task_id, status="parsing", platform=platform.name)
        try:
            media = platform.parse(task.source_url)
        except Exception as e:
            logger.exception("解析失败: %s", task.source_url)
            task_store.update(task_id, status="failed", error=f"解析出错：{e}")
            continue

        if media is None:
            task_store.update(task_id, status="failed", error="解析失败，请确认链接有效且已登录")
            continue

        task_store.update(
            task_id,
            status="downloading",
            progress=0.0,
            platform=media.platform,
            video_id=media.video_id,
            title=media.title,
            author=media.author,
            width=media.width,
            height=media.height,
        )
        try:
            filepath = download(
                media,
                lambda percent, tid=task_id: task_store.update(tid, progress=percent),
            )
        except DownloadError as e:
            task_store.update(task_id, status="failed", error=str(e))
            continue
        except Exception as e:
            logger.exception("下载失败: %s", task.source_url)
            task_store.update(task_id, status="failed", error=f"系统错误：{e}")
            continue

        task_store.update(task_id, status="success", progress=100.0, file_path=str(filepath))
        finished = task_store.get(task_id)
        if finished is not None:
            history.append(asdict(finished))


@app.get("/api/auth/status", response_model=AuthStatusResponse)
def api_auth_status():
    try:
        return AuthStatusResponse(logged_in=douyin.login_status())
    except FileNotFoundError:
        return AuthStatusResponse(logged_in=False, error=BROWSER_MISSING_MESSAGE)
    except Exception as e:
        logger.exception("检查登录态失败")
        return AuthStatusResponse(logged_in=False, error=f"浏览器启动失败：{e}")


@app.post("/api/auth/login", response_model=LoginResponse)
def api_auth_login():
    try:
        return LoginResponse(opened=douyin.start_login())
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail=BROWSER_MISSING_MESSAGE)
    except Exception as e:
        logger.exception("启动登录浏览器失败")
        raise HTTPException(status_code=500, detail=f"浏览器启动失败：{e}")


@app.post("/api/auth/logout", response_model=SuccessResponse)
def api_auth_logout():
    try:
        douyin.logout()
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail=BROWSER_MISSING_MESSAGE)
    except Exception as e:
        logger.exception("退出登录失败")
        raise HTTPException(status_code=500, detail=f"退出登录失败：{e}")
    return SuccessResponse(success=True)


@app.post("/api/browser/install", response_model=SuccessResponse)
def api_install_browser():
    try:
        install_chrome()
    except InstallError as e:
        raise HTTPException(status_code=500, detail=str(e))
    return SuccessResponse(success=True)


@app.post("/api/downloads", response_model=CreateDownloadsResponse)
def api_create_downloads(req: CreateDownloadsRequest):
    urls = extract_urls(req.text)
    if not urls:
        raise HTTPException(status_code=400, detail="未识别到有效链接")
    tasks = task_store.create(urls)
    threading.Thread(
        target=_process_tasks, args=([task.id for task in tasks],), daemon=True
    ).start()
    return CreateDownloadsResponse(task_ids=[task.id for task in tasks])


@app.get("/api/downloads")
def api_get_downloads():
    return task_store.get_all()


@app.delete("/api/downloads", response_model=SuccessResponse)
def api_delete_downloads(req: TaskIdsRequest):
    task_store.remove(req.task_ids)
    return SuccessResponse(success=True)


def _focus_windows_explorer(folder_name: str) -> None:
    """把目标文件夹的资源管理器窗口提到最前。"""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    found: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def enum_proc(hwnd, _lparam):
        class_buf = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, class_buf, len(class_buf))
        if class_buf.value != "CabinetWClass":
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length:
            title_buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, title_buf, length + 1)
            if title_buf.value == folder_name:
                found.append(hwnd)
        return True

    deadline = time.time() + 2.0
    while time.time() < deadline:
        found.clear()
        user32.EnumWindows(enum_proc, 0)
        if found:
            hwnd = found[0]
            user32.ShowWindow(hwnd, 9)
            user32.SetWindowPos(
                hwnd, wintypes.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002
            )
            user32.SetWindowPos(
                hwnd, wintypes.HWND(-2), 0, 0, 0, 0, 0x0001 | 0x0002
            )
            user32.SetForegroundWindow(hwnd)
            return
        time.sleep(0.05)


def _require_local_file(file_path: str) -> str:
    """校验文件在下载目录内或为历史记录文件，防止越权访问。"""
    path = os.path.abspath(file_path)
    download_dir = os.path.abspath(load_download_dir())
    if not path.startswith(download_dir + os.sep):
        history_paths = {
            os.path.abspath(item["file_path"])
            for item in history.load_all()
            if item.get("file_path")
        }
        if path not in history_paths:
            raise HTTPException(status_code=403, detail="只能访问下载目录内的文件")
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="视频文件已被移动或删除")
    return path


@app.post("/api/downloads/reveal", response_model=SuccessResponse)
def api_reveal_file(req: FileRequest):
    path = _require_local_file(req.file_path)
    if sys.platform == "darwin":
        subprocess.run(["open", "-R", path])
    elif sys.platform == "win32":
        subprocess.Popen(["explorer.exe", f"/select,{path}"])
        _focus_windows_explorer(os.path.basename(os.path.dirname(path)))
    else:
        subprocess.run(["xdg-open", os.path.dirname(path)])
    return SuccessResponse(success=True)


@app.get("/api/downloads/video")
def api_get_video(path: str, request: Request):
    file_path = _require_local_file(path)
    file_size = os.path.getsize(file_path)
    headers = {"Accept-Ranges": "bytes", "Content-Type": "video/mp4"}

    range_header = request.headers.get("range")
    if not range_header:
        headers["Content-Length"] = str(file_size)
        return FileResponse(file_path, headers=headers, media_type="video/mp4")

    try:
        start, end = range_header.replace("bytes=", "").split("-")
        start = int(start)
        end = int(end) if end else file_size - 1
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid range header")

    if start >= file_size or end >= file_size:
        headers["Content-Range"] = f"bytes */{file_size}"
        return Response(status_code=416, headers=headers)

    chunk_size = end - start + 1
    headers["Content-Length"] = str(chunk_size)
    headers["Content-Range"] = f"bytes {start}-{end}/{file_size}"

    def file_iterator(offset: int, bytes_to_read: int):
        with open(file_path, "rb") as f:
            f.seek(offset)
            while bytes_to_read > 0:
                data = f.read(min(1024 * 1024, bytes_to_read))
                if not data:
                    break
                bytes_to_read -= len(data)
                yield data

    return StreamingResponse(
        file_iterator(start, chunk_size),
        headers=headers,
        status_code=206,
        media_type="video/mp4",
    )


@app.get("/api/history", response_model=HistoryResponse)
def api_get_history(offset: int = 0, limit: int = 50):
    items, has_more = history.load_page(offset, limit)
    return HistoryResponse(items=items, has_more=has_more)


@app.get("/api/settings", response_model=SettingsResponse)
def api_get_settings():
    return SettingsResponse(
        port=load_port(), download_dir=str(load_download_dir())
    )


@app.put("/api/settings", response_model=SettingsResponse)
def api_update_settings(req: SettingsUpdate):
    raw_dir = req.download_dir.strip()
    if not raw_dir:
        raise HTTPException(status_code=400, detail="下载目录不能为空")
    try:
        download_dir = Path(os.path.expanduser(raw_dir)).resolve()
        download_dir.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise HTTPException(status_code=400, detail=f"无法使用该下载目录：{e}") from e
    if not download_dir.is_dir():
        raise HTTPException(status_code=400, detail="下载目录不是文件夹")
    save_settings(req.port, download_dir)
    return SettingsResponse(port=req.port, download_dir=str(download_dir))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=load_port())
