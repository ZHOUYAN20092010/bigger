"""
图片落盘：动作示意图和进度照片共用一套校验与命名规则。

为什么按「文件头」而不是 Content-Type 判类型：手机浏览器、iOS 分享面板、
第三方上传控件给的 MIME 五花八门，有的干脆是 application/octet-stream。
按魔数判类型最稳，也顺手挡住「改后缀传别的文件」。

文件名一律自己生成（前缀 + 随机串），不接受客户端给的名字——
上层数据库里只存文件名，路径永远由 media_dir 拼出来，避免目录穿越。
"""

from __future__ import annotations

import uuid
from pathlib import Path

from errors import ApiError

# 图片体积上限。手机直出 12MP 照片大约 3~6MB，8MB 够用；
# 再大就让前端先压（前端上传前已经会缩到长边 1600）。
MAX_IMAGE_BYTES = 8 * 1024 * 1024

_SIGNATURES: tuple[tuple[bytes, str], ...] = (
    (b"\xff\xd8\xff", ".jpg"),
    (b"\x89PNG\r\n\x1a\n", ".png"),
)


def _ext_of(data: bytes) -> str:
    for signature, ext in _SIGNATURES:
        if data.startswith(signature):
            return ext
    # WebP：RIFF....WEBP
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return ""


def save_image(media_dir: str, data: bytes, prefix: str) -> str:
    """校验并写入图片，返回生成的文件名（不含目录）。"""
    if not data:
        raise ApiError(400, "图片是空的")
    if len(data) > MAX_IMAGE_BYTES:
        raise ApiError(400, "图片不能超过 8MB，先在手机里裁一下或降低画质")
    ext = _ext_of(data)
    if not ext:
        raise ApiError(400, "只支持 JPEG / PNG / WebP 图片")
    folder = Path(media_dir)
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{prefix}_{uuid.uuid4().hex[:12]}{ext}"
    (folder / name).write_bytes(data)
    return name


def delete_image(media_dir: str, name: str) -> None:
    """删除图片文件。文件不在了也当成功——数据库那行才是权威。"""
    if not name or "/" in name or "\\" in name or ".." in name:
        return
    path = Path(media_dir) / name
    try:
        if path.is_file():
            path.unlink()
    except OSError:
        # 权限或占用问题不该让接口失败，留下孤儿文件比报错好
        pass
