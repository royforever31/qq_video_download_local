import re

from core.platforms.base import PlatformParser
from core.platforms.douyin import DouyinParser

URL_PATTERN = re.compile(r"https?://[a-zA-Z0-9\-._~:/?#\[\]@!$&'()*+,;=%]+")

PLATFORMS: list[PlatformParser] = [DouyinParser()]


class UnsupportedPlatformError(Exception):
    """链接不属于任何已注册平台。"""


def extract_urls(text: str) -> list[str]:
    """从用户输入文本中提取全部链接，保持顺序并去重。"""
    seen = set()
    urls = []
    for url in URL_PATTERN.findall(text or ""):
        if url not in seen:
            seen.add(url)
            urls.append(url)
    return urls


def find_platform(url: str) -> PlatformParser:
    for platform in PLATFORMS:
        if platform.match(url):
            return platform
    raise UnsupportedPlatformError(url)
