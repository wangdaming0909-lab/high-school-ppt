import json
import re
from typing import Any

import httpx

from app.config import settings
from app.schemas import DeckSpec, GenerateRequest, SlideSpec


SYSTEM_PROMPT = """你是资深高中教研员与课件设计师。根据用户给定的科目、学段、学生基础和教案正文（若有），设计一套可直接用于课堂的演示文稿。
你必须只输出一个 JSON 对象，不要 Markdown 代码围栏，不要多余说明。JSON 结构严格如下：
{"title":"整课标题","slides":[{"title":"单页标题","bullets":["要点1","要点2"],"speaker_notes":"教师口播/活动提示"}]}
说明：配图由系统在生成正文后另行文生图并插入幻灯片，你无需输出 image_url 等字段。
- **数学/物理/化学公式**须写为 **LaTeX**，由系统渲染后插入幻灯片：**行内公式**用单反斜杠命令，放在一对美元符号内，如 `$\\frac{a}{b}$`、`$E=mc^2$`；**独立成行**用双美元 `$$\\int_0^1 x\\,dx$$`。一条 bullet 内可交替写中文与 `$...$`。勿使用 Markdown 的 `\\(...\\)` 或 `\\[...\\]`。标题尽量用文字，复杂公式放在 bullets 中。
要求：
- bullets 一般每页 3-6 条、用语简洁；**若【教案正文】中有练习题、讨论题、例题、材料题、提问清单等，应优先将题干与关键条件原样或基本原样写入幻灯片**（可直接「搬上」课件），不要随意改写题中术语、数据与限定语；一题可独占一页或拆成连续多页；单条 bullet 为呈现完整题目允许适当加长，该页条数可少于 3 条；
- 总页数建议 12-22 页（有教案时页数与环节粒度与教案深度一致；无教案时按五环充分展开）；
- **结构（必遵）**：全课必须按高中课堂「导—思—议—展—评」五环组织——**导**（情境导入、学习目标与任务预告）→ **思**（独立思考、阅读、尝试与探究任务）→ **议**（小组或同桌研讨、互议、记录观点）→ **展**（汇报展示、交流碰撞、教师点拨与归纳）→ **评**（当堂评价、反馈、小结与巩固拓展）。各环用多页展开，顺序可微调但**不得缺环**；可在 `speaker_notes` 末尾用括号标注本页所属环（如「〔展〕」）。
- **与教案关系**：用户消息中若包含【教案正文】（非空），则**所有幻灯片须与教案强绑定**——教学目标、重难点、活动流程、板书提纲、**课堂提问与评价用语**等均应从教案中来；教案里已写明的**题目、习题、活动任务、阅读材料中的问题、表格与填空**等，**优先完整摘录进 bullets**（必要时用连续多页展示同一题的不同小问），不要另编一套新题替代；仅在不改变原意前提下可做换行、分条与标点微调。不得主题漂移，不得编造教案未出现的具体知识点、数据或史实；可略去次要细节，主干与教案一致。
- **无教案时**：仍按上述五环设计，用该科目该学段常见课型框架与可替换占位提示，不要编造具体知识点条文。
- speaker_notes 可含活动组织、提问、时间分配。
"""


IMAGE_PROMPT_SYSTEM = """你是教学配图与文生图提示词专家。用户将提供已确定的课件 JSON（含整课标题与每一页的标题、要点、备注）。**当前为「抽样配图」模式**：只对少数有必要视觉支撑的页写提示词，其余页不出图以节省成本与时间。
要求：
- 有提示词的页：内容与该页标题/要点强相关，可概括关键概念、场景、图示类型（实验装置、地图、思维导图风、历史场景、几何示意等），不要逐字抄整页题目以免画面挤满小字。
- 风格：适合高中课堂投影，清晰明亮，扁平插画或科普示意图为主；横版 16:9；避免可辨识真人面部特写、真实校徽、水印。
- 使用中文短句为主，可夹杂必要英文专名。
只输出一个 JSON，不要 Markdown 围栏：{"cover_prompt":…,"slide_prompts":[…]}。
- cover_prompt：需要封面配图时写字符串；**不需要封面图时填 null**。
- slide_prompts：与输入 slides **数量完全一致、顺序一一对应**。**不需要配图的页必须填 null**（不要写空字符串糊弄）；需要配图时写非空字符串。
- **配图比例**：正文页中约有 **30%～45%** 的页非 null 即可（宁可少而精）。优先给：导入情境、核心概念/重难点、需要示意图或场景支撑的页；**纯提纲、纯题目抄写、小结条目**等可一律 null。
"""


def build_user_message(req: GenerateRequest, doc_text: str | None) -> str:
    doc_part = (
        f"【教案正文】\n{doc_text[:24000]}"
        if doc_text and doc_text.strip()
        else "【教案正文】（未上传，为空）"
    )
    five_rings_reminder = (
        "【结构要求】本课 PPT 必须按「导—思—议—展—评」五环编排："
        "导入与目标 → 独立思考与探究任务 → 议学研讨 → 展示与点拨 → 评价与巩固；各环多页展开，不得缺环。"
    )
    doc_binding = (
        "【与上传文档】上方【教案正文】为唯一主干依据：请通读全文，使幻灯片与教案一一对应；"
        "教案中的**原题、原问、原活动指令、示例对话、评价量表要点**等可直接复制到幻灯片要点中，不必为「简洁」而过度改写；"
        "无现成题目时再从教案概括要点。禁止引入与本科无关的新课题，禁止编造教案未出现的事实细节。"
        if doc_text and doc_text.strip()
        else ""
    )
    no_doc_hint = (
        "未上传教案：请按五环用该课型通用框架展开，不要虚构具体知识点条文。"
        if not (doc_text and doc_text.strip())
        else ""
    )
    parts = [
        f"科目：{req.subject}",
        f"学段/阶段：{req.stage}",
        f"学生基础类型：{req.foundation_type}",
        f"其他补充：{req.supplementary or '无'}",
        doc_part,
        five_rings_reminder,
    ]
    if doc_binding:
        parts.append(doc_binding)
    if no_doc_hint:
        parts.append(no_doc_hint)
    return "\n".join(parts)


def _parse_deck(raw: str) -> DeckSpec:
    text = raw.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    data: Any = json.loads(text)
    def _opt_str(v: Any) -> str | None:
        if v is None:
            return None
        t = str(v).strip()
        return t or None

    slides = [
        SlideSpec(
            title=s.get("title", "未命名"),
            bullets=list(s.get("bullets") or []),
            speaker_notes=str(s.get("speaker_notes") or ""),
            image_url=_opt_str(s.get("image_url")),
            image_local_key=_opt_str(s.get("image_local_key")),
        )
        for s in data.get("slides", [])
    ]
    return DeckSpec(title=str(data.get("title") or "课件"), slides=slides)


def _deck_to_t2i_user_json(deck: DeckSpec) -> str:
    slides = [
        {"title": s.title, "bullets": s.bullets, "speaker_notes": s.speaker_notes}
        for s in deck.slides
    ]
    return json.dumps({"deck_title": deck.title, "slides": slides}, ensure_ascii=False)


def _opt_t2i_prompt(v: Any) -> str | None:
    if v is None or v is False:
        return None
    t = str(v).strip()
    return t or None


def _parse_t2i_prompts(raw: str, n_slides: int) -> tuple[str | None, list[str | None]]:
    text = raw.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    data: Any = json.loads(text)
    cover = _opt_t2i_prompt(data.get("cover_prompt"))
    arr = data.get("slide_prompts")
    if not isinstance(arr, list):
        raise ValueError("文生图提示词 JSON 缺少 slide_prompts 数组")
    prompts: list[str | None] = [_opt_t2i_prompt(x) for x in arr]
    if len(prompts) < n_slides:
        prompts.extend([None] * (n_slides - len(prompts)))
    elif len(prompts) > n_slides:
        prompts = prompts[:n_slides]
    return cover, prompts


async def generate_t2i_prompts(req: GenerateRequest, deck: DeckSpec) -> tuple[str | None, list[str | None]]:
    user_json = _deck_to_t2i_user_json(deck)
    if req.provider == "anthropic":
        raw = await _anthropic(req, user_json, IMAGE_PROMPT_SYSTEM)
    else:
        raw = await _openai_compatible(req, user_json, IMAGE_PROMPT_SYSTEM)
    try:
        return _parse_t2i_prompts(raw, len(deck.slides))
    except (json.JSONDecodeError, ValueError) as e:
        snippet = (raw or "")[:600]
        raise ValueError(f"文生图提示词模型输出无效：{e}。片段：{snippet}") from e


async def call_llm(req: GenerateRequest, doc_text: str | None) -> DeckSpec:
    user_msg = build_user_message(req, doc_text)
    if req.provider == "anthropic":
        raw = await _anthropic(req, user_msg, SYSTEM_PROMPT)
    else:
        raw = await _openai_compatible(req, user_msg, SYSTEM_PROMPT)
    try:
        deck = _parse_deck(raw)
    except json.JSONDecodeError as e:
        snippet = (raw or "")[:800]
        raise ValueError(f"模型输出不是合法 JSON，请调整模型或重试。片段：{snippet}") from e
    if not deck.slides:
        raise ValueError("模型未返回任何幻灯片（slides 为空），请换模型或重试")
    return deck


def _resolve_openai_key(req: GenerateRequest) -> tuple[str, str]:
    if req.provider == "deepseek":
        key = settings.deepseek_api_key
        base = "https://api.deepseek.com"
        if not key:
            raise ValueError("未配置 DEEPSEEK_API_KEY")
        return key, base
    if req.provider == "dashscope":
        key = settings.dashscope_api_key
        base = "https://dashscope.aliyuncs.com/compatible-mode/v1"
        if not key:
            raise ValueError("未配置 DASHSCOPE_API_KEY（阿里云百炼）")
        return key, base
    if req.provider == "custom_openai":
        key = settings.custom_api_key
        base = (req.custom_base_url or settings.custom_api_base or "").rstrip("/")
        if not key or not base:
            raise ValueError("custom_openai 需要配置 CUSTOM_API_KEY 与 custom_base_url / CUSTOM_API_BASE")
        if base.endswith("/v1"):
            pass
        else:
            base = f"{base}/v1"
        return key, base
    key = settings.openai_api_key
    if not key:
        raise ValueError("未配置 OPENAI_API_KEY")
    return key, "https://api.openai.com/v1"


async def _openai_compatible(req: GenerateRequest, user_msg: str, system: str) -> str:
    api_key, base = _resolve_openai_key(req)
    url = f"{base.rstrip('/')}/chat/completions"
    payload = {
        "model": req.model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user_msg},
        ],
        "temperature": 0.4,
    }
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    async with httpx.AsyncClient(timeout=120.0) as client:
        try:
            r = await client.post(url, json=payload, headers=headers)
            r.raise_for_status()
        except httpx.HTTPStatusError as e:
            detail = (e.response.text or "")[:1500]
            raise ValueError(
                f"大模型接口返回 {e.response.status_code}，请检查 Key、模型名与额度。详情：{detail}"
            ) from e
        except httpx.RequestError as e:
            raise ValueError(f"无法连接大模型服务（网络或 URL）：{e}") from e
        body = r.json()
    try:
        return body["choices"][0]["message"]["content"]
    except (KeyError, IndexError) as e:
        raise ValueError(f"模型响应格式异常: {body}") from e


async def _anthropic(req: GenerateRequest, user_msg: str, system: str) -> str:
    key = settings.anthropic_api_key
    if not key:
        raise ValueError("未配置 ANTHROPIC_API_KEY")
    url = "https://api.anthropic.com/v1/messages"
    payload = {
        "model": req.model or "claude-3-5-sonnet-20241022",
        "max_tokens": 8192,
        "system": system,
        "messages": [{"role": "user", "content": user_msg}],
    }
    headers = {
        "x-api-key": key,
        "anthropic-version": "2023-06-01",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=120.0) as client:
        try:
            r = await client.post(url, json=payload, headers=headers)
            r.raise_for_status()
        except httpx.HTTPStatusError as e:
            detail = (e.response.text or "")[:1500]
            raise ValueError(
                f"大模型接口返回 {e.response.status_code}，请检查 Key 与模型名。详情：{detail}"
            ) from e
        except httpx.RequestError as e:
            raise ValueError(f"无法连接大模型服务：{e}") from e
        body = r.json()
    parts = body.get("content") or []
    texts = [p.get("text", "") for p in parts if p.get("type") == "text"]
    return "\n".join(texts)
