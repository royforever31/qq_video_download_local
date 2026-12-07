"""下载并静默安装 Chrome。仅在系统既无 Chrome 也无 Edge 时使用。"""

import logging
import subprocess
import sys
import tempfile
from pathlib import Path

import requests

logger = logging.getLogger(__name__)

CHROME_DOWNLOAD_URL = {
    "win32": "https://dl.google.com/chrome/install/ChromeStandaloneSetup64.exe",
    "darwin": "https://dl.google.com/chrome/mac/stable/GoogleChrome.dmg",
}
MACOS_APP_DIR = Path("/Applications")
DOWNLOAD_TIMEOUT = 600


class InstallError(Exception):
    """安装失败，异常信息即面向用户的文案。"""


def _download(url: str, target: Path) -> None:
    try:
        response = requests.get(url, stream=True, timeout=DOWNLOAD_TIMEOUT)
        response.raise_for_status()
    except requests.exceptions.RequestException as e:
        raise InstallError(f"下载 Chrome 安装包失败：{e}") from e

    with open(target, "wb") as f:
        for chunk in response.iter_content(chunk_size=8192):
            if chunk:
                f.write(chunk)


def _install_windows(installer: Path) -> None:
    result = subprocess.run(
        [str(installer), "/silent", "/install"],
        capture_output=True, text=True, timeout=DOWNLOAD_TIMEOUT,
    )
    if result.returncode != 0:
        raise InstallError(f"Chrome 安装失败（退出码 {result.returncode}）")


def _install_macos(installer: Path, work_dir: Path) -> None:
    mount_point = work_dir / "mount"
    mount_point.mkdir()
    try:
        subprocess.run(
            ["hdiutil", "attach", str(installer), "-nobrowse", "-mountpoint", str(mount_point)],
            capture_output=True, text=True, timeout=120, check=True,
        )
        app_source = mount_point / "Google Chrome.app"
        if not app_source.exists():
            raise InstallError("安装包中未找到 Google Chrome.app")
        subprocess.run(
            ["ditto", str(app_source), str(MACOS_APP_DIR / "Google Chrome.app")],
            capture_output=True, text=True, timeout=300, check=True,
        )
    except subprocess.CalledProcessError as e:
        raise InstallError(f"Chrome 安装失败：{e.stderr or e}") from e
    finally:
        subprocess.run(
            ["hdiutil", "detach", str(mount_point)],
            capture_output=True, text=True, timeout=60,
        )


def install_chrome() -> None:
    url = CHROME_DOWNLOAD_URL.get(sys.platform)
    if not url:
        raise InstallError("当前系统不支持自动安装，请手动安装 Chrome")

    suffix = ".exe" if sys.platform == "win32" else ".dmg"
    with tempfile.TemporaryDirectory() as tmp_dir:
        work_dir = Path(tmp_dir)
        installer = work_dir / f"chrome_installer{suffix}"
        _download(url, installer)
        if sys.platform == "win32":
            _install_windows(installer)
        else:
            _install_macos(installer, work_dir)
    logger.info("Chrome 安装完成")
