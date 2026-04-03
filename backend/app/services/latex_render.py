"""将 LaTeX 数学式转为 PNG，供插入 PPT。基于 Matplotlib mathtext（TeX 子集，无需本机 LaTeX）。"""

from __future__ import annotations

import logging
from io import BytesIO

logger = logging.getLogger("uvicorn.error")

# 延迟加载，避免无公式时拉 matplotlib
_plt = None


def _get_plt():
    global _plt
    if _plt is None:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        _plt = plt
    return _plt


def _normalize_latex(s: str) -> str:
    """模型偶发多写转义时，将成对反斜杠逐步收束（避免无限循环）。"""
    t = s.strip()
    for _ in range(12):
        if "\\\\" not in t:
            break
        t = t.replace("\\\\", "\\")
    return t


def render_latex_to_png(latex: str, *, display: bool = False, dpi: int = 200) -> bytes | None:
    """
    渲染核心 LaTeX（不含外层 $）。
    display=True 时使用 \\displaystyle，适合独立成行公式。
    """
    core = _normalize_latex(latex)
    if not core:
        return None
    # mathtext 对 \\displaystyle 支持不稳定，独立成行用大字号区分
    mathtext = f"${core}$"
    plt = _get_plt()
    try:
        # 画布过大会让 tight bbox 仍偏宽；独立行略大、行内尽量紧凑
        fig_h = 1.15 if display else 0.42
        fig_w = 6.5 if display else 3.2
        fig = plt.figure(figsize=(fig_w, fig_h))
        fig.patch.set_alpha(0.0)
        ax = fig.add_axes([0, 0, 1, 1])
        ax.axis("off")
        fs = 22 if display else 15
        ax.text(0.5, 0.5, mathtext, fontsize=fs, ha="center", va="center")
        buf = BytesIO()
        fig.savefig(
            buf,
            format="png",
            dpi=dpi,
            transparent=True,
            bbox_inches="tight",
            pad_inches=0.03 if not display else 0.06,
        )
        plt.close(fig)
        return buf.getvalue()
    except Exception as e:
        logger.debug("mathtext 渲染失败: %s | %s", core[:80], e)
        try:
            plt.close("all")
        except Exception:
            pass
        return None


def split_math_segments(line: str) -> list[tuple[str, str, bool]]:
    """
    拆成 (kind, payload, is_display)。
    kind 为 'text' 时 payload 为原文，is_display 恒 False；
    kind 为 'math' 时 payload 为不含 $ 的 LaTeX，is_display 表示是否为 $$...$$。
    """
    s = line
    out: list[tuple[str, str, bool]] = []
    pos = 0
    n = len(s)
    while pos < n:
        d0 = s.find("$$", pos)
        i0 = s.find("$", pos)
        if d0 != -1 and (i0 == -1 or d0 < i0):
            if d0 > pos:
                out.append(("text", s[pos:d0], False))
            d1 = s.find("$$", d0 + 2)
            if d1 == -1:
                out.append(("text", s[d0:], False))
                break
            out.append(("math", s[d0 + 2 : d1], True))
            pos = d1 + 2
            continue
        if i0 != -1:
            if i0 > pos:
                out.append(("text", s[pos:i0], False))
            i1 = s.find("$", i0 + 1)
            if i1 == -1:
                out.append(("text", s[i0:], False))
                break
            out.append(("math", s[i0 + 1 : i1], False))
            pos = i1 + 1
            continue
        out.append(("text", s[pos:], False))
        break
    return out


def line_has_delimited_math(line: str) -> bool:
    if "$$" in line:
        return True
    if "$" not in line:
        return False
    first = line.find("$")
    rest = line.find("$", first + 1)
    return rest != -1


def bullets_contain_latex(bullets: list[str]) -> bool:
    return any(line_has_delimited_math(b) for b in bullets)
