import logging
import os
import subprocess
import sys
import threading
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import psutil

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.browser import BrowserManager
from core.config import load_port, save_port
from core.downloader import DOWNLOAD_DIR, DownloadError, download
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


class SettingsUpdate(BaseModel):
    port: int = Field(ge=1, le=65535)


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


@app.post("/api/downloads/open_folder", response_model=SuccessResponse)
def api_open_folder():
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    if sys.platform == "darwin":
        subprocess.run(["open", str(DOWNLOAD_DIR)])
    elif sys.platform == "win32":
        os.startfile(str(DOWNLOAD_DIR))
    else:
        subprocess.run(["xdg-open", str(DOWNLOAD_DIR)])
    return SuccessResponse(success=True)


@app.get("/api/settings", response_model=SettingsResponse)
def api_get_settings():
    return SettingsResponse(port=load_port())


@app.put("/api/settings", response_model=SuccessResponse)
def api_update_settings(req: SettingsUpdate):
    save_port(req.port)
    return SuccessResponse(success=True)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=load_port())
