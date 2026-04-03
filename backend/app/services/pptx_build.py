import logging
from io import BytesIO

from pptx import Presentation
from pptx.util import Inches, Pt

from app.schemas import DeckSpec
from app.services.image_safe import normalize_image_for_pptx, trim_raster_padding
from app.services.latex_render import (
    bullets_contain_latex,
    line_has_delimited_math,
    render_latex_to_png,
    split_math_segments,
)

logger = logging.getLogger("uvicorn.error")

# python-pptx 中相减可能得到 int(EMU)；给 pic.width/height 赋 int 后读回也是 EMU，无 .inches
_EMU_PER_INCH = 914400

_CJK_FONT = "Microsoft YaHei"


def _as_inches(val) -> float:
    """Length / Emu / int(EMU) → 英寸。"""
    if val is None:
        return 0.0
    if hasattr(val, "inches"):
        return float(val.inches)
    try:
        return int(val) / _EMU_PER_INCH
    except (TypeError, ValueError):
        return float(val)

# 正文区（与「标题和内容」版式占位大致对齐，便于仅标题版式下手工排版）
_CONTENT_LEFT = Inches(0.72)
_CONTENT_TOP = Inches(1.56)
_SLIDE_RIGHT_MARGIN = Inches(0.72)
_RIGHT_IMG_LEFT = Inches(7.02)
_RIGHT_IMG_W = Inches(5.85)
_COL_GAP = Inches(0.28)

# 公式图最大占位：行内尽量矮，独立行略高，宽度不超过正文栏
_INLINE_MATH_MAX_H = Inches(0.46)
_DISPLAY_MATH_MAX_H = Inches(1.12)

_MARGIN_Y = Inches(0.04)
_BULLET_GAP = Inches(0.05)


def _apply_cjk_font(tf, *, font_pt: int | None = None) -> None:
    for p in tf.paragraphs:
        p.font.name = _CJK_FONT
        if font_pt is not None:
            p.font.size = Pt(font_pt)


def _picture_stream(data: bytes, *, trim: bool = False) -> BytesIO | None:
    normalized = normalize_image_for_pptx(data)
    if not normalized:
        return None
    if trim:
        trimmed = trim_raster_padding(normalized)
        if trimmed:
            normalized = trimmed
    bio = BytesIO(normalized)
    bio.seek(0)
    return bio


def _pick_title_only_layout(prs: Presentation):
    for ly in prs.slide_layouts:
        raw = ly.name or ""
        low = raw.lower()
        if "title only" in low or "仅标题" in raw:
            return ly
    if len(prs.slide_layouts) > 5:
        return prs.slide_layouts[5]
    return prs.slide_layouts[1]


def _fit_picture_max(pic, max_w, max_h) -> None:
    """将图片限制在 max_w × max_h 内，保持比例。"""
    w, h = int(pic.width), int(pic.height)
    mw, mh = int(max_w), int(max_h)
    if w <= 0 or h <= 0:
        return
    if w > mw:
        r = mw / w
        w = mw
        h = int(h * r)
    if h > mh:
        r = mh / h
        h = mh
        w = int(w * r)
    pic.width = w
    pic.height = h


def _estimate_text_height_inches(text: str, width_inches: float, font_pt: int) -> float:
    chars_per_line = max(26, int(width_inches * 7.2))
    lines = max(1, (len(text) + chars_per_line - 1) // chars_per_line)
    line_h = (font_pt / 72.0) * 1.15
    return max(0.26, min(3.2, lines * line_h + 0.08))


def _fill_body_plain(
    slide,
    body_shape,
    bullets: list[str],
    font_pt: int,
) -> None:
    body = body_shape.text_frame
    body.clear()
    for i, line in enumerate(bullets):
        p = body.paragraphs[0] if i == 0 else body.add_paragraph()
        p.text = line
        p.level = 0
        p.font.size = Pt(font_pt)
        p.font.name = _CJK_FONT
    if not bullets:
        body.paragraphs[0].text = ""


def _fill_body_with_latex(
    slide,
    left,
    top,
    width,
    bullets: list[str],
    font_pt: int,
) -> None:
    w_in = _as_inches(width)
    cur_top_in = _as_inches(top)
    gap_in = _as_inches(_BULLET_GAP)
    m_in = _as_inches(_MARGIN_Y)

    for bi, line in enumerate(bullets):
        if bi > 0:
            cur_top_in += gap_in
        if not line.strip():
            cur_top_in += 0.06
            continue
        if not line_has_delimited_math(line):
            h_in = _estimate_text_height_inches(line, w_in, font_pt)
            h = Inches(h_in)
            box = slide.shapes.add_textbox(left, Inches(cur_top_in), width, h)
            tf = box.text_frame
            tf.word_wrap = True
            tf.margin_bottom = tf.margin_top = tf.margin_left = tf.margin_right = 0
            tf.text = line.strip()
            for p in tf.paragraphs:
                p.font.size = Pt(font_pt)
                p.font.name = _CJK_FONT
                p.level = 0
            cur_top_in += h_in + m_in
            continue

        for kind, payload, is_disp in split_math_segments(line):
            if kind == "text":
                t = payload.strip()
                if not t:
                    continue
                h_in = _estimate_text_height_inches(t, w_in, font_pt)
                h = Inches(h_in)
                box = slide.shapes.add_textbox(left, Inches(cur_top_in), width, h)
                tf = box.text_frame
                tf.word_wrap = True
                tf.margin_bottom = tf.margin_top = tf.margin_left = tf.margin_right = 0
                tf.text = t
                for p in tf.paragraphs:
                    p.font.size = Pt(font_pt)
                    p.font.name = _CJK_FONT
                cur_top_in += h_in + m_in
            else:
                img = render_latex_to_png(payload, display=is_disp)
                if img is None:
                    fallback = f"$${payload.strip()}$$" if is_disp else f"${payload.strip()}$"
                    h_in = _estimate_text_height_inches(fallback, w_in, font_pt)
                    h = Inches(h_in)
                    box = slide.shapes.add_textbox(left, Inches(cur_top_in), width, h)
                    tf = box.text_frame
                    tf.word_wrap = True
                    tf.margin_bottom = tf.margin_top = tf.margin_left = tf.margin_right = 0
                    tf.text = fallback
                    for p in tf.paragraphs:
                        p.font.size = Pt(font_pt)
                        p.font.name = _CJK_FONT
                    cur_top_in += h_in + m_in
                else:
                    stream = _picture_stream(img, trim=True)
                    if stream is None:
                        logger.warning("公式图无法写入 PPT，已改为文本占位")
                        fallback = f"$${payload.strip()}$$" if is_disp else f"${payload.strip()}$"
                        h_in = _estimate_text_height_inches(fallback, w_in, font_pt)
                        h = Inches(h_in)
                        box = slide.shapes.add_textbox(left, Inches(cur_top_in), width, h)
                        tf = box.text_frame
                        tf.word_wrap = True
                        tf.text = fallback
                        for p in tf.paragraphs:
                            p.font.size = Pt(font_pt)
                            p.font.name = _CJK_FONT
                        cur_top_in += h_in + m_in
                    else:
                        max_h = _DISPLAY_MATH_MAX_H if is_disp else _INLINE_MATH_MAX_H
                        pic = slide.shapes.add_picture(stream, left, Inches(cur_top_in))
                        _fit_picture_max(pic, width, max_h)
                        cur_top_in += _as_inches(pic.height) + m_in


def build_pptx_bytes(
    spec: DeckSpec,
    slide_images: list[bytes | None] | None = None,
    *,
    title_image: bytes | None = None,
) -> bytes:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    title_slide_layout = prs.slide_layouts[0]
    bullet_layout = prs.slide_layouts[1]
    title_only_layout = _pick_title_only_layout(prs)

    imgs = slide_images or []
    if len(imgs) < len(spec.slides):
        imgs = list(imgs) + [None] * (len(spec.slides) - len(imgs))

    slide = prs.slides.add_slide(title_slide_layout)
    title_shape = slide.shapes.title
    title_shape.text = spec.title
    _apply_cjk_font(title_shape.text_frame)
    if title_image:
        stream = _picture_stream(title_image)
        if stream:
            title_shape.width = Inches(6.85)
            slide.shapes.add_picture(stream, Inches(6.95), Inches(1.25), width=Inches(5.95))
        else:
            logger.warning("封面配图无效，已跳过（仅保留标题文字）")

    for idx, s in enumerate(spec.slides):
        use_latex = bullets_contain_latex(s.bullets)
        img_bytes = imgs[idx] if idx < len(imgs) else None
        slide_img_stream = _picture_stream(img_bytes) if img_bytes else None
        if img_bytes and slide_img_stream is None:
            logger.warning("第 %s 页右侧配图无效，已跳过", idx + 1)

        if use_latex:
            slide = prs.slides.add_slide(title_only_layout)
            slide.shapes.title.text = s.title
            _apply_cjk_font(slide.shapes.title.text_frame)
            if slide_img_stream:
                slide.shapes.add_picture(
                    slide_img_stream,
                    _RIGHT_IMG_LEFT,
                    _CONTENT_TOP,
                    width=_RIGHT_IMG_W,
                )
                content_width = _RIGHT_IMG_LEFT - _CONTENT_LEFT - _COL_GAP
            else:
                content_width = prs.slide_width - _CONTENT_LEFT - _SLIDE_RIGHT_MARGIN
            font_pt = 18 if slide_img_stream else 20
            _fill_body_with_latex(
                slide,
                _CONTENT_LEFT,
                _CONTENT_TOP,
                content_width,
                s.bullets,
                font_pt,
            )
        else:
            slide = prs.slides.add_slide(bullet_layout)
            slide.shapes.title.text = s.title
            _apply_cjk_font(slide.shapes.title.text_frame)
            body_shape = slide.shapes.placeholders[1]
            if slide_img_stream:
                body_shape.width = Inches(6.35)
                slide.shapes.add_picture(
                    slide_img_stream,
                    Inches(6.95),
                    body_shape.top,
                    width=Inches(5.95),
                )
            font_pt = 18 if slide_img_stream else 20
            _fill_body_plain(slide, body_shape, s.bullets, font_pt)

        if s.speaker_notes:
            notes = slide.notes_slide.notes_text_frame
            notes.text = s.speaker_notes
            _apply_cjk_font(notes)

    buf = BytesIO()
    prs.save(buf)
    return buf.getvalue()
