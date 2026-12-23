"""CleanShot / Snipaste Pro 风格全屏选区截图遮罩（细腻取景角标 + 语境范围柔显）."""

from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import QObject, QPoint, QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QFontMetrics,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QScreen,
)
from PySide6.QtWidgets import QApplication, QWidget

from ..capture import CaptureResult, build_capture_result, is_word_selection
from ..config import AppConfig


class _ScreenCaptureOverlay(QWidget):
    """单个显示器的原生高分全屏截屏选区覆盖层."""

    completed = Signal(object)
    cancelled = Signal()

    def __init__(
        self,
        screen: QScreen,
        pixmap: QPixmap,
        cfg: AppConfig,
        show_banner: bool,
    ) -> None:
        super().__init__(None)
        self._screen = screen
        self._screen_geo = screen.geometry()
        self._pixmap = pixmap
        self._cfg = cfg
        self._show_banner = show_banner

        self._dragging = False
        self._start_pos: Optional[QPoint] = None
        self._current_pos: Optional[QPoint] = None
        self._shift_held = False

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.BypassWindowManagerHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setGeometry(self._screen_geo)

    def _selection_rect(self) -> QRect:
        if self._start_pos is None or self._current_pos is None:
            return QRect()
        return QRect(self._start_pos, self._current_pos).normalized()

    def _effective_word_mode(self, rect: QRect) -> bool:
        auto_word = is_word_selection(rect.width(), rect.height(), self._cfg)
        return (not auto_word) if self._shift_held else auto_word

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()
            return
        if event.key() == Qt.Key.Key_Shift:
            self._shift_held = True
            self.update()
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Shift:
            self._shift_held = False
            self.update()
        super().keyReleaseEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            self.cancelled.emit()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._start_pos = event.position().toPoint()
            self._current_pos = self._start_pos
            self._shift_held = bool(
                event.modifiers() & Qt.KeyboardModifier.ShiftModifier
            )
            self._show_banner = False
            self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging:
            self._current_pos = event.position().toPoint()
            self._shift_held = bool(
                event.modifiers() & Qt.KeyboardModifier.ShiftModifier
            )
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton or not self._dragging:
            return
        self._dragging = False
        self._current_pos = event.position().toPoint()
        self._shift_held = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        rect = self._selection_rect()

        if rect.width() < 8 or rect.height() < 8:
            self._start_pos = None
            self._current_pos = None
            self.update()
            return

        result = build_capture_result(
            screen_pixmap=self._pixmap,
            screen_geometry=self._screen_geo,
            local_rect=rect,
            cfg=self._cfg,
            force_toggle_mode=self._shift_held,
        )
        self.completed.emit(result)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        # 1. 原生清晰桌面截图
        p.drawPixmap(self.rect(), self._pixmap)

        rect = self._selection_rect()

        # 2. 克制冷炭暗幕，挖空选区
        overlay_path = QPainterPath()
        overlay_path.addRect(self.rect())
        if rect.width() > 0 and rect.height() > 0:
            sel_path = QPainterPath()
            sel_path.addRect(rect)
            overlay_path = overlay_path.subtracted(sel_path)
        p.fillPath(overlay_path, QColor(9, 10, 14, 106))

        # 3. 框选态：精致细框 + 四角取景角标 + 上下文虚框 + 极简深炭胶囊
        if rect.width() > 1 and rect.height() > 1:
            word_mode = self._effective_word_mode(rect)
            accent = QColor("#F08C9C") if word_mode else QColor("#818CF8")

            # 查词模式：柔和点线标出自动附带的上下文语境范围
            if word_mode:
                x1 = max(2, rect.left() - self._cfg.context_pad_x)
                y1 = max(2, rect.top() - self._cfg.context_pad_y)
                x2 = min(self.width() - 3, rect.right() + self._cfg.context_pad_x)
                y2 = min(self.height() - 3, rect.bottom() + self._cfg.context_pad_y)
                ctx_rect = QRectF(x1, y1, max(1, x2 - x1), max(1, y2 - y1))

                dash_pen = QPen(QColor(240, 140, 156, 130), 1.2, Qt.PenStyle.DashLine)
                dash_pen.setDashPattern([4, 4])
                p.setPen(dash_pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(ctx_rect, 8, 8)

                # 上下文范围右下角微标签
                tag_font = QFont("Microsoft YaHei UI", 8)
                p.setFont(tag_font)
                tag_txt = "自动附带语境"
                fm = QFontMetrics(tag_font)
                tw = fm.horizontalAdvance(tag_txt) + 12
                th = fm.height() + 6
                tag_r = QRectF(ctx_rect.right() - tw - 6, ctx_rect.bottom() - th - 6, tw, th)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(18, 19, 24, 195))
                p.drawRoundedRect(tag_r, 5, 5)
                p.setPen(QColor(240, 165, 178, 220))
                p.drawText(tag_r, Qt.AlignmentFlag.AlignCenter, tag_txt)

            # 选区 1.5px 柔亮边框
            p.setPen(QPen(accent, 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(rect))

            # 四角精致 L 型取景高亮
            arm = float(min(10, rect.width() // 3, rect.height() // 3))
            if arm >= 4:
                corner_pen = QPen(QColor("#FFFFFF"), 2.2)
                corner_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                p.setPen(corner_pen)
                l, t, r, b = float(rect.left()), float(rect.top()), float(rect.right()), float(rect.bottom())
                p.drawLine(QPointF(l, t + arm), QPointF(l, t))
                p.drawLine(QPointF(l, t), QPointF(l + arm, t))
                p.drawLine(QPointF(r - arm, t), QPointF(r, t))
                p.drawLine(QPointF(r, t), QPointF(r, t + arm))
                p.drawLine(QPointF(l, b - arm), QPointF(l, b))
                p.drawLine(QPointF(l, b), QPointF(l + arm, b))
                p.drawLine(QPointF(r - arm, b), QPointF(r, b))
                p.drawLine(QPointF(r, b), QPointF(r, b - arm))

            self._draw_selection_pill(p, rect, word_mode, accent)
        elif self._show_banner:
            self._draw_top_hud(p)

        p.end()

    def _draw_selection_pill(
        self, p: QPainter, sel: QRect, word_mode: bool, accent: QColor
    ) -> None:
        mode_txt = "语境查词" if word_mode else "段落翻译"
        size_txt = f"{sel.width()} × {sel.height()}"
        hint_txt = "Shift 切换"

        font = QFont("Microsoft YaHei UI", 9)
        font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        fm = QFontMetrics(font)

        w_mode = fm.horizontalAdvance(mode_txt)
        w_size = fm.horizontalAdvance(size_txt)
        w_hint = fm.horizontalAdvance(hint_txt)

        pw = 12 + 8 + 7 + w_mode + 12 + w_size + 12 + w_hint + 12
        ph = fm.height() + 12

        px = max(10, min(sel.left(), self.width() - pw - 10))
        py = sel.top() - ph - 10
        if py < 10:
            py = min(sel.bottom() + 10, self.height() - ph - 10)

        pill = QRectF(px, py, pw, ph)
        p.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
        p.setBrush(QColor(18, 19, 24, 230))
        p.drawRoundedRect(pill, 8, 8)

        # 模式小圆点
        cy = pill.center().y()
        x = pill.left() + 12
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(accent)
        p.drawEllipse(QPointF(x + 3.5, cy), 3.5, 3.5)
        x += 14

        # 模式文案
        p.setPen(QColor("#F2F3F7"))
        p.drawText(QRectF(x, pill.top(), w_mode + 2, ph), Qt.AlignmentFlag.AlignVCenter, mode_txt)
        x += w_mode + 12

        # 尺寸文案
        p.setPen(QColor("#8E94A4"))
        p.drawText(QRectF(x, pill.top(), w_size + 2, ph), Qt.AlignmentFlag.AlignVCenter, size_txt)
        x += w_size + 12

        # Shift 提示
        p.setPen(QColor("#6E7485"))
        p.drawText(QRectF(x, pill.top(), w_hint + 2, ph), Qt.AlignmentFlag.AlignVCenter, hint_txt)

    def _draw_top_hud(self, p: QPainter) -> None:
        segments = [
            ("拖动框选生词或段落", False),
            ("  ·  ", False),
            ("Shift", True),
            (" 切换查词/段落", False),
            ("  ·  ", False),
            ("Esc", True),
            (" / 右键取消", False),
        ]
        font = QFont("Microsoft YaHei UI", 9)
        font.setWeight(QFont.Weight.Medium)
        p.setFont(font)
        fm = QFontMetrics(font)

        total_w = 0
        for text, is_kbd in segments:
            total_w += fm.horizontalAdvance(text) + (14 if is_kbd else 0)

        pw = total_w + 32
        ph = fm.height() + 18
        px = (self.width() - pw) // 2
        py = 24

        hud = QRectF(px, py, pw, ph)
        p.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
        p.setBrush(QColor(18, 19, 24, 226))
        p.drawRoundedRect(hud, 11, 11)

        x = hud.left() + 16
        for text, is_kbd in segments:
            tw = fm.horizontalAdvance(text)
            if is_kbd:
                kr = QRectF(x, hud.top() + 5, tw + 14, ph - 10)
                p.setPen(QPen(QColor(255, 255, 255, 24), 1.0))
                p.setBrush(QColor(255, 255, 255, 16))
                p.drawRoundedRect(kr, 5, 5)
                p.setPen(QColor("#E2E5EE"))
                p.drawText(kr, Qt.AlignmentFlag.AlignCenter, text)
                x += tw + 14
            else:
                p.setPen(QColor("#CBD0DC") if "·" not in text else QColor("#5A6070"))
                p.drawText(QRectF(x, hud.top(), tw + 2, ph), Qt.AlignmentFlag.AlignVCenter, text)
                x += tw


class CaptureSession(QObject):
    """管理所有显示器的同步截图选区会话."""

    captured = Signal(object)
    cancelled = Signal()

    def __init__(self, cfg: AppConfig, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._cfg = cfg
        self._overlays: List[_ScreenCaptureOverlay] = []
        self._finished = False

    def start(self) -> None:
        screens = QApplication.screens()
        if not screens:
            self.cancelled.emit()
            return

        cursor_pos = QCursor.pos()
        active_screen = QApplication.screenAt(cursor_pos) or QApplication.primaryScreen()

        snapshots: List[tuple[QScreen, QPixmap]] = []
        for scr in screens:
            pm = scr.grabWindow(0)
            snapshots.append((scr, pm))

        focus_overlay: Optional[_ScreenCaptureOverlay] = None
        for scr, pm in snapshots:
            ov = _ScreenCaptureOverlay(scr, pm, self._cfg, show_banner=(scr == active_screen))
            ov.completed.connect(self._on_completed)
            ov.cancelled.connect(self._on_cancelled)
            self._overlays.append(ov)
            ov.show()
            ov.raise_()
            if scr == active_screen:
                focus_overlay = ov

        if focus_overlay is not None:
            focus_overlay.activateWindow()
            focus_overlay.setFocus(Qt.FocusReason.ActiveWindowFocusReason)

    def _close_all(self) -> None:
        for ov in self._overlays:
            try:
                ov.hide()
                ov.close()
            except Exception:
                pass
        self._overlays.clear()

    def _on_completed(self, result: CaptureResult) -> None:
        if self._finished:
            return
        self._finished = True
        self._close_all()
        self.captured.emit(result)

    def _on_cancelled(self) -> None:
        if self._finished:
            return
        self._finished = True
        self._close_all()
        self.cancelled.emit()
