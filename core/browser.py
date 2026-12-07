import logging
import os
import subprocess
import sys
import threading
from pathlib import Path

from DrissionPage import ChromiumOptions, ChromiumPage

logger = logging.getLogger(__name__)

BASE_DIR = Path(os.path.expanduser("~/.video_downloader"))
PROFILE_DIR = BASE_DIR / "data" / "profile"
DEBUG_PORT = 9333

STEALTH_INIT_JS = "Object.defineProperty(navigator, 'webdriver', { get: () => undefined });"

BROWSER_CANDIDATES = {
    "darwin": [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    ],
    "win32": [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ],
}


def find_browser() -> str | None:
    """按 Chrome → Edge 顺序查找可用浏览器。"""
    for path in BROWSER_CANDIDATES.get(sys.platform, []):
        if Path(path).exists():
            return path
    return None


class BrowserManager:
    """管理本机 Chrome。同一 profile 同一时间只能存在一个实例。

    登录用可见模式（用户需在窗口内扫码与身份验证），解析下载用静默模式。
    两种模式共用 PROFILE_DIR，因此登录态共享。
    """

    _lock = threading.Lock()
    _instance: "BrowserManager | None" = None
    _headless = True

    def __init__(self, headless: bool):
        PROFILE_DIR.mkdir(parents=True, exist_ok=True)
        if not self._find_port_pids(DEBUG_PORT):
            self._clean_stale_locks(str(PROFILE_DIR))

        co = ChromiumOptions()
        co.headless(headless)
        co.set_argument("--disable-blink-features=AutomationControlled")
        co.set_argument("--excludeSwitches=enable-automation")
        co.set_argument("--disable-infobars")
        co.set_argument("--window-size=1280,900")
        co.set_load_mode("eager")
        co.set_local_port(DEBUG_PORT)
        co.set_user_data_path(str(PROFILE_DIR))

        browser_path = find_browser()
        if browser_path:
            co.set_browser_path(browser_path)

        self.page = ChromiumPage(co)
        self.page.add_init_js(STEALTH_INIT_JS)

    @classmethod
    def current(cls) -> "BrowserManager | None":
        with cls._lock:
            return cls._instance

    @classmethod
    def get(cls, headless: bool = True) -> "BrowserManager":
        with cls._lock:
            if cls._instance is not None and cls._headless == headless:
                return cls._instance
            if cls._instance is not None:
                cls._instance.close()
                cls._instance = None
            cls._instance = cls(headless)
            cls._headless = headless
            return cls._instance

    def close(self) -> None:
        try:
            self.page.quit()
        except Exception as e:
            logger.warning("关闭浏览器失败: %s", e)

    @classmethod
    def close_all(cls) -> None:
        with cls._lock:
            instance = cls._instance
            cls._instance = None
        if instance is not None:
            instance.close()

    @staticmethod
    def _find_port_pids(port: int) -> list[int]:
        try:
            if sys.platform == "win32":
                out = subprocess.run(
                    ["netstat", "-ano", "-p", "tcp"],
                    capture_output=True, text=True, timeout=10,
                ).stdout
                pids = set()
                for line in out.splitlines():
                    parts = line.split()
                    if len(parts) >= 5 and parts[1].endswith(f":{port}") and parts[3] == "LISTENING":
                        pids.add(int(parts[4]))
                return sorted(pids)

            out = subprocess.run(
                ["lsof", "-ti", f":{port}", "-sTCP:LISTEN"],
                capture_output=True, text=True, timeout=10,
            ).stdout
            return [int(p) for p in out.split() if p.strip()]
        except Exception as e:
            logger.warning("查询端口 %s 占用失败: %s", port, e)
            return []

    @staticmethod
    def _clean_stale_locks(user_data: str) -> None:
        """清理 Chrome 异常退出残留的单例锁文件。"""
        for name in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
            path = os.path.join(user_data, name)
            try:
                if os.path.islink(path) or os.path.exists(path):
                    os.remove(path)
            except OSError as e:
                logger.warning("清理残留锁 %s 失败: %s", path, e)
