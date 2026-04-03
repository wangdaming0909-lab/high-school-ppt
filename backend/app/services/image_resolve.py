import asyncio
import ipaddress
import logging
from urllib.parse import urlparse

import httpx

from app.schemas import DeckSpec, SlideSpec
from app.services.image_library import load_image_library

logger = logging.getLogger("uvicorn.error")

_MAX_IMAGE_BYTES = 8 * 1024 * 1024
_FETCH_TIMEOUT = 25.0
_ALLOWED_CT_PREFIX = "image/"


def _host_blocked(host: str) -> bool:
    h = (host or "").strip().lower()
    if not h:
        return True
    if h == "localhost" or h.endswith(".localhost"):
        return True
    try:
        ip = ipaddress.ip_address(h)
        return not ip.is_global
    except ValueError:
        pass
    return False


def _url_allowed(url: str) -> bool:
    try:
        p = urlparse(url.strip())
    except Exception:
        return False
    if (p.scheme or "").lower() != "https":
        return False
    host = p.hostname
    if not host:
        return False
    if _host_blocked(host):
        return False
    return True


async def _fetch_url(url: str) -> bytes | None:
    if not _url_allowed(url):
        logger.warning("配图 URL 被拒绝（仅允许公网 https，防 SSRF）：%s", url[:120])
        return None
    headers = {"User-Agent": "HighSchoolDeckBot/1.0 (image for pptx; +local)"}
    try:
        async with httpx.AsyncClient(timeout=_FETCH_TIMEOUT, follow_redirects=True) as client:
            r = await client.get(url, headers=headers)
            r.raise_for_status()
            ct = (r.headers.get("content-type") or "").split(";")[0].strip().lower()
            if not ct.startswith(_ALLOWED_CT_PREFIX):
                logger.warning("配图 URL 非图片 Content-Type：%s -> %s", url[:80], ct)
                return None
            data = r.content
            if len(data) > _MAX_IMAGE_BYTES:
                logger.warning("配图过大已跳过：%s", url[:80])
                return None
            return data
    except Exception as e:
        logger.warning("下载配图失败 %s: %s", url[:80], e)
        return None


def _load_local(key: str) -> bytes | None:
    _, items = load_image_library()
    entry = items.get(key.strip())
    if not entry:
        return None
    _, path = entry
    if not path.is_file():
        logger.warning("本地配图 key=%s 文件不存在：%s", key, path)
        return None
    try:
        data = path.read_bytes()
        if len(data) > _MAX_IMAGE_BYTES:
            return None
        return data
    except OSError as e:
        logger.warning("读取本地配图失败 %s: %s", path, e)
        return None


async def resolve_slide_image(slide: SlideSpec) -> bytes | None:
    """优先使用本地库 key，否则尝试下载 image_url。"""
    if slide.image_local_key and slide.image_local_key.strip():
        b = _load_local(slide.image_local_key)
        if b is not None:
            return b
    if slide.image_url and slide.image_url.strip():
        return await _fetch_url(slide.image_url.strip())
    return None


async def resolve_deck_images(deck: DeckSpec) -> list[bytes | None]:
    tasks = [resolve_slide_image(s) for s in deck.slides]
    return list(await asyncio.gather(*tasks))
