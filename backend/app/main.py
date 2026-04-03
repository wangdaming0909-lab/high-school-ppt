import asyncio
import logging
import re
from urllib.parse import quote

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger("uvicorn.error")

from app.config import settings
from app.schemas import GenerateRequest, Provider
from app.services.extract import extract_text
from app.services.llm_client import call_llm
from app.services.pptx_build import build_pptx_bytes
from app.services.t2i_pipeline import materialize_deck_images

app = FastAPI(title="高中课件生成服务", version="1.0.0")


@app.get("/")
async def root():
    return {
        "service": "高中课件生成 API（test6.0）",
        "api_health": "/api/health",
        "docs": "/docs",
    }


def _safe_filename(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*]', "_", name)
    return name[:120] if name else "deck"


def _attachment_content_disposition(filename: str) -> str:
    """RFC 5987：中文等非 ASCII 文件名不能只用 filename=\"...\"，否则编码响应头会抛错导致 500。"""
    safe = filename.replace('"', "_")
    ascii_fallback = re.sub(r"[^\x20-\x7E]", "_", safe) or "lesson.pptx"
    if not ascii_fallback.lower().endswith(".pptx"):
        ascii_fallback = (ascii_fallback[:90] or "lesson") + ".pptx"
    star = quote(safe, safe="")
    return f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{star}'


class _LogExceptionsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        try:
            return await call_next(request)
        except Exception:
            logger.exception("未捕获异常: %s %s", request.method, request.url.path)
            raise


app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(_LogExceptionsMiddleware)


@app.get("/api/health")
async def health():
    return {"ok": True}


@app.post("/api/generate")
async def generate(
    subject: str = Form(...),
    stage: str = Form(...),
    foundation_type: str = Form(...),
    supplementary: str = Form(""),
    provider: Provider = Form("dashscope"),
    model: str = Form("qwen-plus"),
    custom_base_url: str = Form(""),
    file: UploadFile | None = File(None),
):
    doc_text: str | None = None
    if file and file.filename:
        raw = await file.read()
        if len(raw) > 15 * 1024 * 1024:
            raise HTTPException(400, "文件过大（上限 15MB）")
        try:
            doc_text = extract_text(file.filename, raw)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e

    req = GenerateRequest(
        subject=subject,
        stage=stage,
        foundation_type=foundation_type,
        supplementary=supplementary,
        provider=provider,
        model=model,
        custom_base_url=custom_base_url,
    )

    try:
        deck = await call_llm(req, doc_text)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except Exception as e:
        raise HTTPException(502, f"大模型调用失败: {e}") from e

    try:
        title_img, slide_images = await materialize_deck_images(req, deck)
    except asyncio.CancelledError:
        raise
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except Exception:
        logger.exception(
            "文生图阶段异常（已降级为无配图课件，请查看日志；常见原因：万相排队过久、网络中断或客户端超时断开）"
        )
        title_img, slide_images = None, [None] * len(deck.slides)

    try:
        pptx_bytes = build_pptx_bytes(deck, slide_images, title_image=title_img)
    except Exception as e:
        raise HTTPException(500, f"生成 PPTX 失败: {e}") from e

    fname = _safe_filename(deck.title) + ".pptx"
    return Response(
        content=pptx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": _attachment_content_disposition(fname)},
    )
