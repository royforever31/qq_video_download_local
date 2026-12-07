from typing import Protocol

from core.models import MediaInfo


class PlatformParser(Protocol):
    """平台解析器契约。新增平台只需实现本协议并注册。"""

    name: str

    def match(self, url: str) -> bool:
        """判断链接是否属于本平台。"""
        ...

    def parse(self, url: str) -> MediaInfo | None:
        """解析出无水印直链，失败返回 None。"""
        ...
