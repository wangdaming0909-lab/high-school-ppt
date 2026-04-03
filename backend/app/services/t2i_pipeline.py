import logging

from app.config import settings
from app.schemas import GenerateRequest, DeckSpec
from app.services.llm_client import generate_t2i_prompts
from app.services.t2i_dashscope import wanx_text_to_image_bytes
from app.services.t2i_openai import openai_text_to_image_bytes

logger = logging.getLogger("uvicorn.error")


def _pick_t2i_backend(req: GenerateRequest) -> str:
    """与对话厂商对齐优先；否则有 Key 即用。"""
    if req.provider == "openai" and settings.openai_api_key:
        return "openai"
    if req.provider == "dashscope" and settings.dashscope_api_key:
        return "dashscope"
    if settings.dashscope_api_key:
        return "dashscope"
    if settings.openai_api_key:
        return "openai"
    return "none"


async def materialize_deck_images(
    req: GenerateRequest,
    deck: DeckSpec,
) -> tuple[bytes | None, list[bytes | None]]:
    """
    第二轮：模型为封面/部分页生成文生图提示词；仅对非空提示词调用出图 API。
    返回 (封面图, 与 slides 对齐的配图列表)。跳过、失败或无 Key 的位置为 None。
    """
    cover_prompt, slide_prompts = await generate_t2i_prompts(req, deck)
    backend = _pick_t2i_backend(req)
    if backend == "none":
        logger.warning("未配置 DASHSCOPE_API_KEY 或 OPENAI_API_KEY，跳过文生图")
        return None, [None] * len(deck.slides)

    title_img: bytes | None = None
    if cover_prompt:
        if backend == "dashscope":
            title_img = await wanx_text_to_image_bytes(cover_prompt, settings.dashscope_api_key)
        else:
            title_img = await openai_text_to_image_bytes(cover_prompt, settings.openai_api_key)

    slide_bytes: list[bytes | None] = []
    for sp in slide_prompts:
        if not sp:
            slide_bytes.append(None)
            continue
        if backend == "dashscope":
            slide_bytes.append(await wanx_text_to_image_bytes(sp, settings.dashscope_api_key))
        else:
            slide_bytes.append(await openai_text_to_image_bytes(sp, settings.openai_api_key))

    return title_img, slide_bytes
