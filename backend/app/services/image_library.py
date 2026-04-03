import json
from functools import lru_cache
from pathlib import Path

_MANIFEST = Path(__file__).resolve().parent.parent / "data" / "image_library" / "manifest.json"


@lru_cache
def load_image_library() -> tuple[Path, dict[str, tuple[str, Path]]]:
    """返回 (库根目录, key -> (描述, 绝对文件路径))；文件可不存在，由调用方判断。"""
    root = _MANIFEST.parent
    if not _MANIFEST.is_file():
        return root, {}
    data = json.loads(_MANIFEST.read_text(encoding="utf-8"))
    out: dict[str, tuple[str, Path]] = {}
    for it in data.get("items") or []:
        key = str(it.get("key") or "").strip()
        if not key:
            continue
        fn = str(it.get("file") or "").strip()
        desc = str(it.get("description") or "").strip()
        out[key] = (desc, (root / fn).resolve())
    return root, out


def library_catalog_text() -> str:
    """供写入用户提示：列出可用本地配图 key。"""
    _, items = load_image_library()
    if not items:
        return "（当前未配置本地配图库 manifest，可仅用 image_url。）"
    lines = []
    for key, (desc, path) in sorted(items.items()):
        ok = "已就绪" if path.is_file() else "待放入文件"
        lines.append(f"- {key}：{desc or '无说明'} [{ok}]")
    return "\n".join(lines)
