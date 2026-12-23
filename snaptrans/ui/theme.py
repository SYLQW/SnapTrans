"""统一视觉设计系统：配色 Token、Windows 原生暗色窗框、自定义优雅控件."""

from __future__ import annotations

import ctypes
import sys
from typing import List, Optional, Tuple

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QPushButton,
    QSizePolicy,
    QWidget,
)


# ---------------- 设计色板 (Linear / Raycast / macOS 极简深炭体系) ----------------

COLORS = {
    "bg": "#131417",            # 主画布深炭黑
    "sidebar": "#101114",       # 侧边栏更深一层
    "surface": "#1A1C21",       # 卡片表面
    "surface_alt": "#22252C",   # 输入框/悬浮层
    "surface_hover": "#2A2E37", # 悬停态
    "border": "rgba(255, 255, 255, 0.08)",
    "border_strong": "rgba(255, 255, 255, 0.14)",
    "text_primary": "#F2F3F7",  # 柔和珍珠白
    "text_secondary": "#9EA4B3",# 次要说明文字
    "text_muted": "#676D7E",    # 弱提示
    "accent": "#7C83F7",        # 雅致靛紫
    "accent_hover": "#8E94FA",
    "accent_soft": "rgba(124, 131, 247, 0.16)",
    "word_accent": "#F08C9C",   # 柔和玫瑰珊瑚（语境查词）
    "word_soft": "rgba(240, 140, 156, 0.15)",
    "passage_accent": "#7DD3FC",# 柔和晴空蓝（段落翻译）
    "passage_soft": "rgba(125, 211, 252, 0.14)",
    "success": "#34D399",
    "danger": "#F87171",
}

FONT_FAMILY = '"Segoe UI Variable Text", "Segoe UI", "Microsoft YaHei UI", sans-serif'


def apply_windows_dark_titlebar(widget: QWidget) -> None:
    """启用 Windows 10/11 原生沉浸式暗色标题栏与圆角，消除突兀白框."""
    if sys.platform != "win32":
        return
    try:
        hwnd = int(widget.winId())
        dwmapi = ctypes.windll.dwmapi
        # DWMWA_USE_IMMERSIVE_DARK_MODE (Win11 / Win10 20H1+ = 20, older = 19)
        dark = ctypes.c_int(1)
        for attr in (20, 19):
            dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(dark), ctypes.sizeof(dark)
            )
        # DWMWA_CAPTION_COLOR (Win11 = 35): 将标题栏底色无缝融入 #131417 (COLORREF = 0x00BBGGRR)
        caption_color = ctypes.c_int(0x00171413)
        dwmapi.DwmSetWindowAttribute(
            hwnd, 35, ctypes.byref(caption_color), ctypes.sizeof(caption_color)
        )
        # DWMWA_BORDER_COLOR (Win11 = 34): 柔和细边框
        border_color = ctypes.c_int(0x002C2826)
        dwmapi.DwmSetWindowAttribute(
            hwnd, 34, ctypes.byref(border_color), ctypes.sizeof(border_color)
        )
    except Exception:
        pass


class ToggleSwitch(QAbstractButton):
    """macOS / Fluent 风格平滑圆角滑动开关，替代传统复选框."""

    def __init__(self, checked: bool = False, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(40, 22)

        self._offset = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"offset", self)
        self._anim.setDuration(170)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setChecked(checked)
        self.toggled.connect(self._animate)

    def _get_offset(self) -> float:
        return self._offset

    def _set_offset(self, value: float) -> None:
        self._offset = value
        self.update()

    offset = Property(float, _get_offset, _set_offset)

    def _animate(self, checked: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._offset)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def setChecked(self, checked: bool) -> None:
        super().setChecked(checked)
        self._anim.stop()
        self._offset = 1.0 if checked else 0.0
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w, h = float(self.width()), float(self.height())
        r = h / 2.0

        # 轨道颜色平滑插值
        off_c = QColor("#2D303A")
        on_c = QColor("#7C83F7")
        t = self._offset
        track = QColor(
            int(off_c.red() + (on_c.red() - off_c.red()) * t),
            int(off_c.green() + (on_c.green() - off_c.green()) * t),
            int(off_c.blue() + (on_c.blue() - off_c.blue()) * t),
        )

        p.setPen(QPen(QColor(255, 255, 255, 22 if t < 0.5 else 35), 1.0))
        p.setBrush(track)
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), r, r)

        # 圆形滑块
        margin = 3.0
        knob_d = h - margin * 2.0
        knob_x = margin + (w - knob_d - margin * 2.0) * t
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#F8FAFC"))
        p.drawEllipse(QRectF(knob_x, margin, knob_d, knob_d))
        p.end()


class StyledComboBox(QComboBox):
    """自定义抗锯齿矢量下拉箭头的 QComboBox，彻底消除默认 Qt 箭头锯齿与方点."""

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(QColor("#8E94A4"), 1.5)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)

        cx = float(self.width()) - 15.0
        cy = float(self.height()) / 2.0 + 0.5
        p.drawLine(QPointF(cx - 3.6, cy - 1.8), QPointF(cx, cy + 2.0))
        p.drawLine(QPointF(cx, cy + 2.0), QPointF(cx + 3.6, cy - 1.8))
        p.end()


class SegmentedControl(QFrame):
    """精致圆角分段选择器（用于翻译风格、上下文范围等枚举选项）."""

    changed = Signal(object)

    def __init__(
        self,
        items: List[Tuple[str, object]],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("SegmentedContainer")
        self.setStyleSheet(
            """
            #SegmentedContainer {
                background-color: #101114;
                border: 1px solid rgba(255, 255, 255, 0.07);
                border-radius: 9px;
            }
            QPushButton[seg="true"] {
                background: transparent;
                color: #8E94A4;
                border: none;
                border-radius: 6px;
                padding: 6px 12px;
                font-size: 12.5px;
                font-weight: 500;
            }
            QPushButton[seg="true"]:hover {
                color: #E2E5EE;
            }
            QPushButton[seg="true"]:checked {
                background-color: #252832;
                color: #F5F6FA;
                font-weight: 600;
            }
            """
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(3)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._data: List[object] = []
        self._buttons: List[QPushButton] = []

        for idx, (label, data) in enumerate(items):
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setProperty("seg", True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self._group.addButton(btn, idx)
            self._buttons.append(btn)
            self._data.append(data)
            layout.addWidget(btn)

        if self._buttons:
            self._buttons[0].setChecked(True)

        self._group.idClicked.connect(self._on_clicked)

    def _on_clicked(self, idx: int) -> None:
        if 0 <= idx < len(self._data):
            self.changed.emit(self._data[idx])

    def current_data(self) -> object:
        idx = self._group.checkedId()
        if 0 <= idx < len(self._data):
            return self._data[idx]
        return self._data[0] if self._data else None

    def set_current_data(self, value: object) -> None:
        for idx, d in enumerate(self._data):
            if d == value:
                self._buttons[idx].setChecked(True)
                return


class ShimmerDivider(QWidget):
    """极细 1.5px 分隔线；加载中化作柔和流光渐变动画，完成后安静退回微灰细线."""

    def __init__(self, accent_hex: str = "#7C83F7", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setFixedHeight(2)
        self._accent = QColor(accent_hex)
        self._active = False
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(24)
        self._timer.timeout.connect(self._tick)

    def set_accent(self, color_hex: str) -> None:
        self._accent = QColor(color_hex)
        self.update()

    def set_loading(self, loading: bool) -> None:
        self._active = loading
        if loading:
            self._phase = -0.35
            self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def _tick(self) -> None:
        self._phase += 0.028
        if self._phase > 1.35:
            self._phase = -0.35
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        w = float(self.width())
        h = float(self.height())

        # 基础极细分隔线
        p.fillRect(QRectF(0, 0.5, w, 1.0), QColor(255, 255, 255, 16))

        if self._active and w > 0:
            grad = QLinearGradient(
                QPointF((self._phase - 0.28) * w, 0),
                QPointF((self._phase + 0.28) * w, 0),
            )
            c0 = QColor(self._accent)
            c0.setAlpha(0)
            c1 = QColor(self._accent)
            c1.setAlpha(235)
            c2 = QColor("#E0E7FF")
            c2.setAlpha(255)
            grad.setColorAt(0.0, c0)
            grad.setColorAt(0.45, c1)
            grad.setColorAt(0.55, c2)
            grad.setColorAt(1.0, c0)
            p.fillRect(QRectF(0, 0, w, h), grad)

        p.end()


class StyledComboBox(QComboBox):
    """自定义抗锯齿矢量下拉箭头的 QComboBox，彻底消除默认 Qt 箭头锯齿与方点."""

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(QColor("#8E94A4"), 1.5)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)

        cx = float(self.width()) - 15.0
        cy = float(self.height()) / 2.0 + 0.5
        p.drawLine(QPointF(cx - 3.6, cy - 1.8), QPointF(cx, cy + 2.0))
        p.drawLine(QPointF(cx, cy + 2.0), QPointF(cx + 3.6, cy - 1.8))
        p.end()
