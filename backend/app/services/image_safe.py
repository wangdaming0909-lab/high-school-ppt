"""文生图下载结果校验并转为 PPT 可用的 PNG，避免把 HTML/坏数据塞进幻灯片。"""

from __future__ import annotations

import logging
from io import BytesIO

logger = logging.getLogger("uvicorn.error")

_MAX_SIDE_PX = 2560


def _looks_like_html_or_text(data: bytes) -> bool:
    head = data[:400].lstrip().lower()
    if not head:
        return True
    if head.startswith(b"<") or head.startswith(b"<!doctype"):
        return True
    if head.startswith(b"{") and b'"code"' in head[:120]:
        return True
    return False


def normalize_image_for_pptx(data: bytes | None) -> bytes | None:
    """
    用 Pillow 打开并统一存为 PNG。无法识别或非图像则返回 None。
    python-pptx 对 WebP、部分 JPEG 变体支持不稳，转 PNG 可避免「花屏/乱块」。
    """
    if not data or len(data) < 32:
        return None
    if _looks_like_html_or_text(data):
        logger.warning("配图数据疑似 HTML/JSON 而非图片，已丢弃（前 80 字节：%r）", data[:80])
        return None
    try:
        from PIL import Image

        im = Image.open(BytesIO(data))
        im.load()
        if im.width <= 0 or im.height <= 0:
            return None
        w, h = im.size
        if max(w, h) > _MAX_SIDE_PX:
            im.thumbnail((_MAX_SIDE_PX, _MAX_SIDE_PX), Image.Resampling.LANCZOS)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
        else:
            im = im.convert("RGB")
        out = BytesIO()
        im.save(out, format="PNG", optimize=True)
        raw = out.getvalue()
        return raw if len(raw) > 64 else None
    except Exception as e:
        logger.warning("配图无法解码为位图，已跳过: %r", e)
        return None


def trim_raster_padding(data: bytes | None) -> bytes | None:
    """裁掉 PNG 四周透明/空白边，缩小公式图在幻灯片上的占位。"""
    if not data:
        return None
    try:
        from PIL import Image

        im = Image.open(BytesIO(data))
        im.load()
        if im.mode not in ("RGBA", "LA"):
            im = im.convert("RGBA")
        bbox = im.getbbox()
        if not bbox:
            return data
        if bbox == (0, 0, im.width, im.height):
            return data
        cropped = im.crop(bbox)
        out = BytesIO()
        cropped.save(out, format="PNG", optimize=True)
        raw = out.getvalue()
        return raw if len(raw) > 32 else data
    except Exception:
        return data
