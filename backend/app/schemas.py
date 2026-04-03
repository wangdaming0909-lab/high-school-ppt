from typing import Literal

from pydantic import BaseModel, Field


Provider = Literal["openai", "anthropic", "deepseek", "dashscope", "custom_openai"]


class GenerateRequest(BaseModel):
    subject: str = Field(..., description="高中科目")
    stage: str = Field(..., description="学段/年级阶段")
    foundation_type: str = Field(..., description="学生基础类型")
    supplementary: str = Field(default="", description="其他补充说明")
    provider: Provider = "dashscope"
    model: str = Field(default="qwen-plus", description="模型名称")
    custom_base_url: str = Field(
        default="",
        description="custom_openai 时使用的 OpenAI 兼容 Base URL，末尾不含 /v1",
    )


class SlideSpec(BaseModel):
    title: str
    bullets: list[str] = Field(default_factory=list)
    speaker_notes: str = ""
    image_url: str | None = Field(
        default=None,
        description="可直接下载的 https 图片直链（如 Wikimedia Commons），用于配图",
    )
    image_local_key: str | None = Field(
        default=None,
        description="服务端本地图库 manifest 中的 key，优先于 image_url",
    )


class DeckSpec(BaseModel):
    title: str
    slides: list[SlideSpec]
