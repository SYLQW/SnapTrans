"""多屏高DPI截图裁剪、小框查词自动扩展上下文与红框标注."""

from __future__ import annotations

from dataclasses import dataclass
import io
from typing import Literal

from PIL import Image, ImageDraw
from PySide6.QtCore import QBuffer, QIODevice, QRect
from PySide6.QtGui import QPixmap

from .config import AppConfig


CaptureMode = Literal["word_with_context", "passage"]


@dataclass
class CaptureResult:
    mode: CaptureMode
    selection_global_rect: QRect  # 选区在屏幕上的逻辑坐标（用于定位悬浮窗）
    screen_geometry: QRect        # 所在屏幕的逻辑几何范围
    preview_pixmap: QPixmap       # 用于悬浮窗内展示的缩略图（小框查词时带红框的局部图或原图）
    llm_image_bytes: bytes        # 发给视觉大模型的 PNG 字节
    logical_width: int
    logical_height: int


def qpixmap_to_pil(pixmap: QPixmap) -> Image.Image:
    """将 QPixmap 无损转为 RGB PIL Image."""
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    pixmap.save(buf, "PNG")
    raw = bytes(buf.data())
    buf.close()
    return Image.open(io.BytesIO(raw)).convert("RGB")


def pil_to_png_bytes(img: Image.Image, max_side: int = 1600) -> bytes:
    """按需等比缩放并编码为清晰 PNG."""
    w, h = img.size
    if max_side > 0 and max(w, h) > max_side:
        scale = max_side / float(max(w, h))
        new_size = (max(1, int(round(w * scale))), max(1, int(round(h * scale))))
        img = img.resize(new_size, Image.Resampling.LANCZOS)
    out = io.BytesIO()
    img.save(out, format="PNG", optimize=True)
    return out.getvalue()


def pil_to_qpixmap(img: Image.Image) -> QPixmap:
    out = io.BytesIO()
    img.save(out, format="PNG")
    pm = QPixmap()
    pm.loadFromData(out.getvalue(), "PNG")
    return pm


def is_word_selection(logical_w: int, logical_h: int, cfg: AppConfig) -> bool:
    """判断框选区域是否属于“小框查词”（适合自动扩圈附带上下文）."""
    return (
        cfg.auto_context
        and logical_w <= cfg.context_threshold_w
        and logical_h <= cfg.context_threshold_h
    )


def build_capture_result(
    screen_pixmap: QPixmap,
    screen_geometry: QRect,
    local_rect: QRect,
    cfg: AppConfig,
    force_toggle_mode: bool = False,
) -> CaptureResult:
    """从整屏原生 QPixmap 裁剪选区；若是查词模式，自动扩展周围上下文并绘制醒目红框."""
    rect = local_rect.normalized()
    dpr = screen_pixmap.devicePixelRatio() or 1.0
    phys_w = screen_pixmap.width()
    phys_h = screen_pixmap.height()

    # 逻辑坐标 -> 物理像素坐标
    sx1 = max(0, min(phys_w - 1, int(round(rect.left() * dpr))))
    sy1 = max(0, min(phys_h - 1, int(round(rect.top() * dpr))))
    sx2 = max(sx1 + 1, min(phys_w, int(round((rect.left() + rect.width()) * dpr))))
    sy2 = max(sy1 + 1, min(phys_h, int(round((rect.top() + rect.height()) * dpr))))

    auto_word = is_word_selection(rect.width(), rect.height(), cfg)
    use_word_context = (not auto_word) if force_toggle_mode else auto_word
    mode: CaptureMode = "word_with_context" if use_word_context else "passage"

    global_rect = QRect(
        screen_geometry.left() + rect.left(),
        screen_geometry.top() + rect.top(),
        rect.width(),
        rect.height(),
    )

    if mode == "word_with_context":
        pad_x_phys = int(round(cfg.context_pad_x * dpr))
        pad_y_phys = int(round(cfg.context_pad_y * dpr))

        cx1 = max(0, sx1 - pad_x_phys)
        cy1 = max(0, sy1 - pad_y_phys)
        cx2 = min(phys_w, sx2 + pad_x_phys)
        cy2 = min(phys_h, sy2 + pad_y_phys)

        # 直接在 QPixmap 上裁剪物理区域，避免转换整张 4K 屏幕带来的开销
        ctx_pm = screen_pixmap.copy(cx1, cy1, cx2 - cx1, cy2 - cy1)
        ctx_img = qpixmap_to_pil(ctx_pm)

        # 在上下文图上用亮红框标注目标词（略微外扩 3px 避免遮挡字母笔画）
        margin = max(2, int(round(3 * dpr)))
        bx1 = max(1, (sx1 - cx1) - margin)
        by1 = max(1, (sy1 - cy1) - margin)
        bx2 = min(ctx_img.width - 2, (sx2 - cx1) + margin)
        by2 = min(ctx_img.height - 2, (sy2 - cy1) + margin)

        draw = ImageDraw.Draw(ctx_img)
        stroke = max(2, int(round(2.5 * dpr)))
        draw.rectangle([bx1, by1, bx2, by2], outline=(255, 59, 48), width=stroke)

        llm_bytes = pil_to_png_bytes(ctx_img, max_side=cfg.max_image_side)

        # 悬浮窗预览图：只截取目标词附近更紧凑一点的范围，既清晰又直观
        mini_pad_x = int(round(80 * dpr))
        mini_pad_y = int(round(36 * dpr))
        mx1 = max(0, (sx1 - cx1) - mini_pad_x)
        my1 = max(0, (sy1 - cy1) - mini_pad_y)
        mx2 = min(ctx_img.width, (sx2 - cx1) + mini_pad_x)
        my2 = min(ctx_img.height, (sy2 - cy1) + mini_pad_y)
        preview_pm = pil_to_qpixmap(ctx_img.crop((mx1, my1, mx2, my2)))
    else:
        crop_pm = screen_pixmap.copy(sx1, sy1, sx2 - sx1, sy2 - sy1)
        crop_img = qpixmap_to_pil(crop_pm)
        llm_bytes = pil_to_png_bytes(crop_img, max_side=cfg.max_image_side)
        preview_pm = crop_pm

    return CaptureResult(
        mode=mode,
        selection_global_rect=global_rect,
        screen_geometry=screen_geometry,
        preview_pixmap=preview_pm,
        llm_image_bytes=llm_bytes,
        logical_width=rect.width(),
        logical_height=rect.height(),
    )
