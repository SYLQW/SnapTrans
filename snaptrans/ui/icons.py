"""高精度矢量图标库（Lucide / SF Symbols 细线风格，告别粗糙 Emoji）."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)


def create_app_icon() -> QIcon:
    """绘制深邃微光质感圆角方标 + 极简取景框与「译」字."""
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128):
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)

        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        s = float(size)
        pad = s * 0.05
        rect = QRectF(pad, pad, s - 2 * pad, s - 2 * pad)
        radius = s * 0.26

        # 精致深邃靛紫微渐变底色
        grad = QLinearGradient(QPointF(0, 0), QPointF(s, s))
        grad.setColorAt(0.0, QColor("#6366F1"))
        grad.setColorAt(0.52, QColor("#4F46E5"))
        grad.setColorAt(1.0, QColor("#312E81"))

        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        p.fillPath(path, grad)

        # 顶部细腻高光内描边
        p.setPen(QPen(QColor(255, 255, 255, 48), max(1.0, s * 0.03)))
        p.drawPath(path)

        # 四角柔和取景角标
        pen = QPen(QColor(255, 255, 255, 210))
        pen.setWidthF(max(1.2, s * 0.06))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)

        m = s * 0.20
        arm = s * 0.14
        p.drawLine(QPointF(m, m + arm), QPointF(m, m))
        p.drawLine(QPointF(m, m), QPointF(m + arm, m))
        p.drawLine(QPointF(s - m - arm, m), QPointF(s - m, m))
        p.drawLine(QPointF(s - m, m), QPointF(s - m, m + arm))
        p.drawLine(QPointF(m, s - m - arm), QPointF(m, s - m))
        p.drawLine(QPointF(m, s - m), QPointF(m + arm, s - m))
        p.drawLine(QPointF(s - m - arm, s - m), QPointF(s - m, s - m))
        p.drawLine(QPointF(s - m, s - m), QPointF(s - m, s - m - arm))

        # 中心锐利字体
        font = QFont("Microsoft YaHei UI")
        font.setBold(True)
        font.setPixelSize(max(8, int(round(s * 0.42))))
        p.setFont(font)
        p.setPen(QColor("#F8FAFC"))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, "译")

        p.end()
        icon.addPixmap(pm)

    return icon


def render_stroke_icon(
    name: str,
    color: str = "#9EA4B3",
    size: int = 16,
    stroke_width: float = 1.65,
) -> QIcon:
    """用 QPainter 在 2x 高分画布上绘制清晰抗锯齿细线矢量图标."""
    icon = QIcon()
    for dpr in (1, 2):
        px = size * dpr
        pm = QPixmap(px, px)
        pm.fill(Qt.GlobalColor.transparent)
        pm.setDevicePixelRatio(float(dpr))

        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(QColor(color), stroke_width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

        # 统一映射到 0..24 逻辑坐标系，便于精准几何绘制
        scale = size / 24.0
        p.scale(scale, scale)
        _draw_glyph(p, name, QColor(color))

        p.end()
        icon.addPixmap(pm)
    return icon


def _draw_glyph(p: QPainter, name: str, color: QColor) -> None:
    if name == "close":
        p.drawLine(QPointF(6.5, 6.5), QPointF(17.5, 17.5))
        p.drawLine(QPointF(17.5, 6.5), QPointF(6.5, 17.5))

    elif name == "copy":
        p.drawRoundedRect(QRectF(9, 9, 10.5, 10.5), 2.2, 2.2)
        path = QPainterPath()
        path.moveTo(6.5, 15)
        path.lineTo(5.8, 15)
        path.arcTo(QRectF(4.5, 12.6, 2.4, 2.4), 270, -90)
        path.lineTo(4.5, 6.2)
        path.arcTo(QRectF(4.5, 4.5, 3.2, 3.2), 180, -90)
        path.lineTo(13.8, 4.5)
        path.arcTo(QRectF(12.2, 4.5, 3.0, 3.0), 90, -90)
        p.drawPath(path)

    elif name == "check":
        path = QPainterPath()
        path.moveTo(5.0, 12.5)
        path.lineTo(9.8, 17.2)
        path.lineTo(19.0, 7.2)
        p.drawPath(path)

    elif name == "refresh":
        p.drawArc(QRectF(4.5, 4.5, 15, 15), 35 * 16, 285 * 16)
        p.drawLine(QPointF(18.5, 5.2), QPointF(18.8, 9.6))
        p.drawLine(QPointF(18.8, 9.6), QPointF(14.5, 9.2))

    elif name == "pin":
        # 优雅图钉
        p.drawLine(QPointF(12, 16), QPointF(12, 21))
        path = QPainterPath()
        path.moveTo(8.5, 5.0)
        path.lineTo(15.5, 5.0)
        path.lineTo(14.5, 10.8)
        path.lineTo(17.5, 14.5)
        path.lineTo(6.5, 14.5)
        path.lineTo(9.5, 10.8)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "pin_filled":
        p.drawLine(QPointF(12, 16), QPointF(12, 21))
        path = QPainterPath()
        path.moveTo(8.5, 5.0)
        path.lineTo(15.5, 5.0)
        path.lineTo(14.5, 10.8)
        path.lineTo(17.5, 14.5)
        path.lineTo(6.5, 14.5)
        path.lineTo(9.5, 10.8)
        path.closeSubpath()
        fill = QColor(color)
        fill.setAlpha(60)
        p.fillPath(path, fill)
        p.drawPath(path)

    elif name == "image":
        p.drawRoundedRect(QRectF(4, 5, 16, 14), 2.5, 2.5)
        p.drawEllipse(QPointF(9.2, 9.5), 1.4, 1.4)
        path = QPainterPath()
        path.moveTo(4.8, 16.5)
        path.lineTo(10.2, 12.2)
        path.lineTo(13.5, 15.0)
        path.lineTo(16.2, 12.8)
        path.lineTo(19.2, 16.5)
        p.drawPath(path)

    elif name == "sparkles":
        # 大星
        path = QPainterPath()
        path.moveTo(11, 3.8)
        path.quadTo(11.4, 10.6, 18.2, 11)
        path.quadTo(11.4, 11.4, 11, 18.2)
        path.quadTo(10.6, 11.4, 3.8, 11)
        path.quadTo(10.6, 10.6, 11, 3.8)
        p.drawPath(path)
        # 小星点
        p.drawLine(QPointF(18.5, 15.5), QPointF(18.5, 20.0))
        p.drawLine(QPointF(16.25, 17.75), QPointF(20.75, 17.75))

    elif name == "crop":
        # 截图取景框
        p.drawLine(QPointF(4.5, 8.5), QPointF(4.5, 5.5))
        p.drawLine(QPointF(4.5, 5.5), QPointF(8.5, 5.5))
        p.drawLine(QPointF(15.5, 5.5), QPointF(19.5, 5.5))
        p.drawLine(QPointF(19.5, 5.5), QPointF(19.5, 8.5))
        p.drawLine(QPointF(4.5, 15.5), QPointF(4.5, 18.5))
        p.drawLine(QPointF(4.5, 18.5), QPointF(8.5, 18.5))
        p.drawLine(QPointF(15.5, 18.5), QPointF(19.5, 18.5))
        p.drawLine(QPointF(19.5, 18.5), QPointF(19.5, 15.5))
        p.drawEllipse(QPointF(12, 12), 2.2, 2.2)

    elif name == "sliders":
        for y, x in ((7.0, 9.0), (12.0, 15.0), (17.0, 10.0)):
            p.drawLine(QPointF(4.5, y), QPointF(x - 2.2, y))
            p.drawLine(QPointF(x + 2.2, y), QPointF(19.5, y))
            p.drawEllipse(QPointF(x, y), 2.0, 2.0)

    elif name == "settings":
        p.drawEllipse(QPointF(12, 12), 3.2, 3.2)
        p.drawEllipse(QPointF(12, 12), 7.2, 7.2)

    elif name == "eye":
        path = QPainterPath()
        path.moveTo(3.5, 12)
        path.quadTo(12, 5.0, 20.5, 12)
        path.quadTo(12, 19.0, 3.5, 12)
        p.drawPath(path)
        p.drawEllipse(QPointF(12, 12), 2.5, 2.5)

    elif name == "eye_off":
        path = QPainterPath()
        path.moveTo(3.5, 12)
        path.quadTo(12, 5.0, 20.5, 12)
        path.quadTo(12, 19.0, 3.5, 12)
        p.drawPath(path)
        p.drawLine(QPointF(4.5, 4.5), QPointF(19.5, 19.5))

    elif name == "layers":
        top = QPainterPath()
        top.moveTo(12, 4.5)
        top.lineTo(20, 8.8)
        top.lineTo(12, 13.1)
        top.lineTo(4, 8.8)
        top.closeSubpath()
        p.drawPath(top)
        mid = QPainterPath()
        mid.moveTo(4.5, 12.8)
        mid.lineTo(12, 16.8)
        mid.lineTo(19.5, 12.8)
        p.drawPath(mid)
        bot = QPainterPath()
        bot.moveTo(4.5, 16.4)
        bot.lineTo(12, 20.2)
        bot.lineTo(19.5, 16.4)
        p.drawPath(bot)

    elif name == "trash":
        p.drawLine(QPointF(4.5, 6.8), QPointF(19.5, 6.8))
        p.drawLine(QPointF(9.2, 4.2), QPointF(14.8, 4.2))
        p.drawRoundedRect(QRectF(6.5, 6.8, 11, 12.8), 1.8, 1.8)
        p.drawLine(QPointF(10.2, 10.5), QPointF(10.2, 16.0))
        p.drawLine(QPointF(13.8, 10.5), QPointF(13.8, 16.0))

    elif name == "power":
        p.drawLine(QPointF(12, 4.2), QPointF(12, 11.5))
        p.drawArc(QRectF(5.2, 6.2, 13.6, 13.6), 130 * 16, 280 * 16)

    elif name == "folder":
        path = QPainterPath()
        path.moveTo(4.2, 7.2)
        path.lineTo(9.5, 7.2)
        path.lineTo(11.3, 9.2)
        path.lineTo(19.8, 9.2)
        path.lineTo(19.8, 18.2)
        path.lineTo(4.2, 18.2)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "bolt":
        path = QPainterPath()
        path.moveTo(13.2, 3.8)
        path.lineTo(6.2, 13.2)
        path.lineTo(11.8, 13.2)
        path.lineTo(10.8, 20.2)
        path.lineTo(17.8, 10.8)
        path.lineTo(12.2, 10.8)
        path.closeSubpath()
        p.drawPath(path)
