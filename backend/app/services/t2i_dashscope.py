import asyncio
import logging

import httpx

from app.services.image_safe import normalize_image_for_pptx

logger = logging.getLogger("uvicorn.error")

_SUBMIT = "https://dashscope.aliyuncs.com/api/v1/services/aigc/text2image/image-synthesis"
_TASK_BASE = "https://dashscope.aliyuncs.com/api/v1/tasks/"
_MAX_PROMPT_LEN = 900
# 万相异步排队 + 生成常超过 1～2 分钟，过短会误报「超时」；轮询失败会 continue 也会耗光轮次
_POLL_INTERVAL = 2.5
# 排队高峰时任务长时间停在 PENDING/RUNNING，过短会导致「超时」且整次请求易失败
_POLL_MAX_ROUNDS = 200  # 约 500s+

# OSS 大图偶发「对端提前关连接」，与轮询共用长连接时更易触发；单独拉取、重试、加长 read
_DL_ATTEMPTS = 5
_DL_TIMEOUT = httpx.Timeout(connect=45.0, read=300.0, write=45.0, pool=45.0)
_DL_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "close",
}


async def _download_wanx_image_bytes(url: str) -> bytes | None:
    """从万相返回的 OSS URL 下载图片，带重试（缓解 RemoteProtocolError / 半包）。"""
    last_err: BaseException | None = None
    for attempt in range(1, _DL_ATTEMPTS + 1):
        try:
            # 每次新 Client，避免复用已被对端半关的 keep-alive 连接
            async with httpx.AsyncClient(
                timeout=_DL_TIMEOUT,
                follow_redirects=True,
                limits=httpx.Limits(max_keepalive_connections=0, max_connections=5),
            ) as dl:
                r = await dl.get(url, headers=_DL_HEADERS)
                r.raise_for_status()
                return r.content
        except httpx.HTTPStatusError as e:
            logger.warning(
                "万相结果下载 HTTP %s: %s",
                e.response.status_code,
                (e.response.text or "")[:300],
            )
            return None
        except Exception as e:
            last_err = e
            logger.warning(
                "万相结果下载失败（将重试 %s/%s）: %r",
                attempt,
                _DL_ATTEMPTS,
                e,
            )
            if attempt < _DL_ATTEMPTS:
                await asyncio.sleep(min(2.0 * attempt, 12.0))
    logger.warning("万相结果下载多次失败，放弃: %r", last_err)
    return None


async def wanx_text_to_image_bytes(
    prompt: str,
    api_key: str,
    *,
    model: str = "wanx-v1",
) -> bytes | None:
    """通义万相异步文生图，返回 PNG/JPEG 二进制；失败返回 None。"""
    p = (prompt or "").strip()
    if not p:
        return None
    p = p[:_MAX_PROMPT_LEN]
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "X-DashScope-Async": "enable",
    }
    body = {
        "model": model,
        "input": {
            "prompt": p,
            "negative_prompt": "低清晰度，模糊，畸形肢体，乱码文字，密集小字，水印，可识别人脸特写",
        },
        "parameters": {
            "style": "<auto>",
            "size": "1280*720",
            "n": 1,
        },
    }
    timeout = httpx.Timeout(connect=30.0, read=120.0, write=30.0, pool=30.0)
    task_id: str | None = None
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(_SUBMIT, json=body, headers=headers)
            r.raise_for_status()
            data = r.json()
            task_id = (data.get("output") or {}).get("task_id")
            if not task_id:
                logger.warning("万相未返回 task_id: %s", str(data)[:400])
                return None

            gh = {"Authorization": f"Bearer {api_key}"}
            for round_i in range(_POLL_MAX_ROUNDS):
                await asyncio.sleep(_POLL_INTERVAL)
                try:
                    gr = await client.get(f"{_TASK_BASE}{task_id}", headers=gh)
                    gr.raise_for_status()
                    payload = gr.json()
                except Exception as e:
                    logger.warning(
                        "万相轮询异常（将重试）[%s/%s]: %r",
                        round_i + 1,
                        _POLL_MAX_ROUNDS,
                        e,
                    )
                    continue
                out = payload.get("output") or {}
                st = out.get("task_status")
                if st == "SUCCEEDED":
                    results = out.get("results") or []
                    if not results:
                        return None
                    url = (results[0] or {}).get("url")
                    if not url:
                        return None
                    raw = await _download_wanx_image_bytes(url)
                    if raw is None:
                        return None
                    normalized = normalize_image_for_pptx(raw)
                    if normalized is None:
                        logger.warning(
                            "万相返回内容无法作为图片插入（可能为错误页或非标准格式），已跳过"
                        )
                    return normalized
                if st == "FAILED":
                    logger.warning("万相任务失败: %s", str(out)[:600])
                    return None
                # PENDING / RUNNING：继续等
    except httpx.HTTPStatusError as e:
        logger.warning("万相创建任务失败 %s: %s", e.response.status_code, (e.response.text or "")[:500])
        return None
    except Exception as e:
        logger.warning("万相创建任务异常: %r", e)
        return None

    logger.warning(
        "万相任务超时（约 %.0f 秒内未变为成功/失败，可能排队过久或网络不稳）: %s",
        _POLL_MAX_ROUNDS * _POLL_INTERVAL,
        task_id or "(unknown)",
    )
    return None
