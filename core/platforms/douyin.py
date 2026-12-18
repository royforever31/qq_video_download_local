import json
import logging
import time
from urllib.parse import parse_qs, urlparse

from core.browser import BrowserManager
from core.models import MediaInfo

logger = logging.getLogger(__name__)

NAME = "douyin"
REFERER = "https://www.douyin.com/"
DETAIL_API = "aweme/v1/web/aweme/detail"
LOGIN_CARRIER_URL = "https://www.douyin.com/video/1"
LOGIN_COOKIE = "sessionid"
PAGE_LOAD_TIMEOUT = 60
LISTEN_SECONDS = 20
CARRIER_SETTLE_SECONDS = 3

_login_tab = None


class DouyinParser:
    name = NAME

    def match(self, url: str) -> bool:
        host = urlparse(url).netloc.lower()
        return "douyin.com" in host or "iesdouyin.com" in host

    def parse(self, url: str) -> MediaInfo | None:
        browser = BrowserManager.get(headless=True)
        tab = browser.page.new_tab()
        tab.listen.start(DETAIL_API)
        try:
            try:
                tab.get(_normalize(url), timeout=PAGE_LOAD_TIMEOUT)
            except Exception as e:
                logger.debug("页面加载异常: %s", e)

            detail = _wait_aweme_detail(tab)
            if not detail:
                return None
            return _to_media_info(detail)
        finally:
            tab.close()


def _normalize(url: str) -> str:
    """把带 modal_id 的链接归一为视频详情页。"""
    try:
        params = parse_qs(urlparse(url).query)
        if "modal_id" in params:
            return f"https://www.douyin.com/video/{params['modal_id'][0]}"
    except Exception:
        pass
    return url


def _wait_aweme_detail(tab) -> dict | None:
    deadline = time.time() + LISTEN_SECONDS
    while time.time() < deadline:
        packet = tab.listen.wait(timeout=2.0)
        if not packet:
            continue
        try:
            body = packet.response.body
            data = json.loads(body) if isinstance(body, str) else body
        except Exception as e:
            logger.debug("读取响应失败: %s", e)
            continue
        if not isinstance(data, dict):
            continue
        detail = data.get("aweme_detail")
        if isinstance(detail, dict) and detail.get("aweme_id"):
            return detail
    return None


def _to_media_info(detail: dict) -> MediaInfo | None:
    video = detail.get("video") or {}
    play_addr = video.get("playAddr") or video.get("play_addr") or {}
    src_list = play_addr.get("src") or play_addr.get("url_list") or []
    if not src_list:
        return None

    play_url = src_list[-1]
    if play_url.startswith("//"):
        play_url = "https:" + play_url
    play_url = play_url.replace("playwm", "play")

    return MediaInfo(
        platform=NAME,
        video_id=str(detail.get("aweme_id")),
        title=detail.get("desc") or "",
        author=(detail.get("author") or {}).get("nickname") or "",
        play_url=play_url,
        referer=REFERER,
        width=int(video.get("width") or 0),
        height=int(video.get("height") or 0),
    )


def _has_session_cookie(tab) -> bool:
    try:
        return any(c["name"] == LOGIN_COOKIE for c in tab.cookies(all_domains=True))
    except Exception as e:
        logger.warning("读取 cookie 失败: %s", e)
        return False


def _click_login_entry(tab) -> bool:
    for ele in tab.eles("text:登录"):
        try:
            if ele.rect.size and ele.text.strip() == "登录":
                ele.click()
                return True
        except Exception as e:
            logger.debug("点击登录入口失败: %s", e)
    return False


def start_login() -> bool:
    """启动可见浏览器并打开登录弹窗，用户在窗口内完成扫码与身份验证。

    返回 True 表示已打开登录窗口，False 表示已登录无需登录。
    """
    global _login_tab
    browser = BrowserManager.get(headless=False)
    tab = browser.page.new_tab()
    try:
        tab.get(LOGIN_CARRIER_URL, timeout=PAGE_LOAD_TIMEOUT)
    except Exception as e:
        logger.debug("页面加载异常: %s", e)
    time.sleep(CARRIER_SETTLE_SECONDS)

    if _has_session_cookie(tab):
        tab.close()
        return False

    _click_login_entry(tab)
    _login_tab = tab
    return True


def login_status() -> bool:
    """检查登录态。登录流程中复用登录标签页，避免打断用户操作。

    登录成功后关闭整个可见浏览器实例，登录态由 profile 持久化。
    """
    global _login_tab
    if _login_tab is not None:
        if _has_session_cookie(_login_tab):
            _login_tab.close()
            _login_tab = None
            BrowserManager.close_all()
            return True
        return False

    browser = BrowserManager.current() or BrowserManager.get(headless=True)
    tab = browser.page.new_tab()
    try:
        tab.get(LOGIN_CARRIER_URL, timeout=PAGE_LOAD_TIMEOUT)
        return _has_session_cookie(tab)
    finally:
        tab.close()


def logout() -> None:
    """清除浏览器 profile 中的全部 Cookie，退出抖音登录态。"""
    global _login_tab
    if _login_tab is not None:
        _login_tab.close()
        _login_tab = None

    browser = BrowserManager.current() or BrowserManager.get(headless=True)
    browser.page.run_cdp("Storage.clearCookies")
