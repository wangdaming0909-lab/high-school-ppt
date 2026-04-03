import base64
import logging

import httpx

from app.services.image_safe import normalize_image_for_pptx

logger = logging.getLogger("uvicorn.error")


async def openai_text_to_image_bytes(
    prompt: str,
    api_key: str,
    *,
    model: str = "dall-e-3",
) -> bytes | None:
    p = (prompt or "").strip()
    if not p:
        return None
    url = "https://api.openai.com/v1/images/generations"
    payload = {
        "model": model,
        "prompt": p[:4000],
        "size": "1792x1024",
        "n": 1,
    }
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            r = await client.post(url, json=payload, headers=headers)
            r.raise_for_status()
            body = r.json()
    except httpx.HTTPStatusError as e:
        logger.warning("OpenAI 文生图失败 %s: %s", e.response.status_code, (e.response.text or "")[:500])
        return None
    except Exception as e:
        logger.warning("OpenAI 文生图异常: %s", e)
        return None
    try:
        item = (body.get("data") or [None])[0]
        if not item:
            return None
        if item.get("b64_json"):
            raw = base64.b64decode(item["b64_json"])
            return normalize_image_for_pptx(raw)
        img_url = item.get("url")
        if not img_url:
            return None
        async with httpx.AsyncClient(timeout=60.0) as client:
            ir = await client.get(img_url)
            ir.raise_for_status()
            return normalize_image_for_pptx(ir.content)
    except Exception as e:
        logger.warning("OpenAI 文生图结果解析/下载失败: %s", e)
        return None
