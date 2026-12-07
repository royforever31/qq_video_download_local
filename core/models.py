from dataclasses import dataclass


@dataclass(frozen=True)
class MediaInfo:
    """平台解析结果，下载器只依赖这个契约。"""

    platform: str
    video_id: str
    title: str
    author: str
    play_url: str
    referer: str
