"""可拖动、多卡片共存、Raycast 极简玻璃质感流式悬浮翻译卡片."""

from __future__ import annotations

import threading
import time
from typing import Optional

import markdown
from PySide6.QtCore import (
    QPoint,
    QRectF,
    QSize,
    Qt,
    QThread,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPen,
    QPixmap,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizeGrip,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..capture import CaptureResult
from ..config import AppConfig
from ..llm_client import stream_vision_translate
from .icons import render_stroke_icon
from .theme import COLORS, FONT_FAMILY, ShimmerDivider, apply_windows_dark_titlebar


_MARKDOWN_CSS = f"""
<style>
  body {{
    color: #DCE0EB;
    font-family: {FONT_FAMILY};
    font-size: 13px;
    line-height: 1.58;
    margin: 0;
    padding: 2px 2px;
  }}
  h1, h2, h3, h4 {{
    color: #F7F8FC;
    margin-top: 2px;
    margin-bottom: 6px;
    font-weight: 600;
  }}
  h3 {{ font-size: 15px; }}
  p {{ margin: 5px 0; }}
  strong {{
    color: #F3F4F8;
    font-weight: 600;
  }}
  em {{ color: #B4BAC9; }}
  code {{
    background-color: #252838;
    color: #B4BCFF;
    font-family: "Cascadia Code", Consolas, monospace;
    font-size: 12px;
  }}
  pre {{
    background-color: rgba(12, 13, 16, 0.72);
    padding: 9px 11px;
    border-radius: 8px;
    border: 1px solid rgba(255, 255, 255, 0.08);
    white-space: pre-wrap;
  }}
  ul, ol {{
    margin: 5px 0 7px 0;
    padding-left: 18px;
  }}
  li {{
    margin: 4px 0;
    color: #D4D8E5;
  }}
  blockquote {{
    margin: 8px 0;
    padding: 5px 11px;
    border-left: 2.5px solid #7C83F7;
    background: rgba(124, 131, 247, 0.08);
    border-radius: 0 6px 6px 0;
    color: #C6CCDA;
  }}
  hr {{
    border: none;
    border-top: 1px solid rgba(255, 255, 255, 0.08);
    margin: 10px 0;
  }}
  .placeholder {{
    color: #7D8496;
    font-size: 13px;
    margin-top: 4px;
  }}
  .err {{
    color: #FCA5A5;
    background: rgba(248, 113, 113, 0.10);
    border: 1px solid rgba(248, 113, 113, 0.25);
    border-radius: 9px;
    padding: 11px 13px;
    line-height: 1.6;
  }}
</style>
"""


def render_markdown_html(md_text: str) -> str:
    html_body = markdown.markdown(
        md_text,
        extensions=["fenced_code", "tables", "nl2br"],
    )
    return f"{_MARKDOWN_CSS}<body>{html_body}</body>"


class _StatusDot(QWidget):
    """精致 7px 状态微光点：加载时轻柔呼吸，完成/错误时定格柔和指示色."""

    def __init__(self, color_hex: str = "#7C83F7", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setFixedSize(10, 10)
        self._color = QColor(color_hex)
        self._pulsing = False
        self._alpha = 230
        self._step = -12
        self._timer = QTimer(self)
        self._timer.setInterval(45)
        self._timer.timeout.connect(self._tick)

    def set_state(self, color_hex: str, pulsing: bool = False) -> None:
        self._color = QColor(color_hex)
        self._pulsing = pulsing
        if pulsing:
            self._alpha = 235
            self._timer.start()
        else:
            self._timer.stop()
            self._alpha = 240
        self.update()

    def _tick(self) -> None:
        self._alpha += self._step
        if self._alpha <= 75:
            self._alpha = 75
            self._step = 12
        elif self._alpha >= 245:
            self._alpha = 245
            self._step = -12
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(Qt.PenStyle.NoPen)

        # 外圈微光晕
        glow = QColor(self._color)
        glow.setAlpha(int(self._alpha * 0.28))
        p.setBrush(glow)
        p.drawEllipse(QRectF(0.5, 0.5, 9.0, 9.0))

        # 实心内核
        core = QColor(self._color)
        core.setAlpha(self._alpha)
        p.setBrush(core)
        p.drawEllipse(QRectF(2.2, 2.2, 5.6, 5.6))
        p.end()


class _SubtleGrip(QSizeGrip):
    """右下角极简两条细斜线缩放手柄."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setFixedSize(14, 14)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(QColor(255, 255, 255, 48), 1.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawLine(5, 12, 12, 5)
        p.drawLine(9, 12, 12, 9)
        p.end()


class _TranslateWorker(QThread):
    chunk_received = Signal(str)
    status_changed = Signal(str)
    finished_ok = Signal(str, float)
    failed = Signal(str)

    def __init__(self, cfg: AppConfig, image_bytes: bytes, mode: str) -> None:
        super().__init__()
        self._cfg = cfg
        self._image_bytes = image_bytes
        self._mode = mode
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        t0 = time.perf_counter()
        try:
            full_text = stream_vision_translate(
                cfg=self._cfg,
                image_png_bytes=self._image_bytes,
                mode=self._mode,
                on_chunk=self.chunk_received.emit,
                on_status=self.status_changed.emit,
                cancel_event=self._cancel_event,
            )
            if not self._cancel_event.is_set():
                self.finished_ok.emit(full_text, time.perf_counter() - t0)
        except Exception as exc:
            if not self._cancel_event.is_set():
                self.failed.emit(str(exc))


class _ImageViewerDialog(QDialog):
    """点击缩略图时以优雅深色窗框展示发给大模型的清晰原图 / 红框上下文图."""

    def __init__(self, image_bytes: bytes, title: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.WindowStaysOnTopHint)
        self.setStyleSheet(
            f"background-color: {COLORS['bg']}; color: {COLORS['text_primary']};"
        )
        apply_windows_dark_titlebar(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)

        pm = QPixmap()
        pm.loadFromData(image_bytes, "PNG")
        screen_geo = QApplication.primaryScreen().availableGeometry()
        max_w = int(screen_geo.width() * 0.72)
        max_h = int(screen_geo.height() * 0.72)
        if pm.width() > max_w or pm.height() > max_h:
            pm = pm.scaled(
                max_w,
                max_h,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )

        frame = QFrame()
        frame.setStyleSheet(
            "background: #1A1C21; border: 1px solid rgba(255,255,255,0.09); border-radius: 10px;"
        )
        fl = QVBoxLayout(frame)
        fl.setContentsMargins(8, 8, 8, 8)
        lbl = QLabel()
        lbl.setPixmap(pm)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        fl.addWidget(lbl)

        layout.addWidget(frame)
        self.adjustSize()


class _ClickablePreviewLabel(QLabel):
    clicked = Signal()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class TranslationPopup(QWidget):
    """可拖动、可调大小、支持流式渲染与多卡并存的极简悬浮翻译卡片."""

    closed_signal = Signal(object)
    open_settings_requested = Signal()

    def __init__(
        self,
        capture: CaptureResult,
        cfg: AppConfig,
        cascade_index: int = 0,
    ) -> None:
        super().__init__(None)
        self._capture = capture
        self._cfg = cfg
        self._is_word = capture.mode == "word_with_context"
        self._accent = COLORS["word_accent"] if self._is_word else COLORS["accent"]
        self._pinned = True
        self._opacity = max(0.45, min(1.0, cfg.popup_opacity))
        self._drag_offset: Optional[QPoint] = None

        self._raw_markdown = ""
        self._dirty = False
        self._worker: Optional[_TranslateWorker] = None
        # 小框查词默认展示紧凑原图核对红框，段落翻译默认折叠把空间全留给译文
        self._preview_visible = self._is_word

        self._setup_window()
        self._build_ui()
        self._position_near_selection(cascade_index)

        self._render_timer = QTimer(self)
        self._render_timer.setInterval(40)
        self._render_timer.timeout.connect(self._flush_render)

        self.start_translation()

    def _setup_window(self) -> None:
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setWindowOpacity(self._opacity)
        self.setMinimumSize(350, 185)
        self.resize(456, 290)

    def _make_icon_btn(
        self,
        icon_name: str,
        tooltip: str,
        color: str = "#8C93A4",
        danger_hover: bool = False,
    ) -> QPushButton:
        btn = QPushButton()
        btn.setObjectName("CloseIconBtn" if danger_hover else "IconBtn")
        btn.setIcon(render_stroke_icon(icon_name, color=color, size=14))
        btn.setIconSize(QSize(14, 14))
        btn.setFixedSize(26, 26)
        btn.setToolTip(tooltip)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        return btn

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 14, 14, 14)

        self._card = QFrame()
        self._card.setObjectName("CardFrame")
        self._card.setStyleSheet(
            f"""
            #CardFrame {{
                background-color: rgba(21, 22, 27, 246);
                border: 1px solid rgba(255, 255, 255, 0.095);
                border-radius: 14px;
                font-family: {FONT_FAMILY};
            }}
            QPushButton#IconBtn {{
                background: transparent;
                border: none;
                border-radius: 6px;
            }}
            QPushButton#IconBtn:hover {{
                background: rgba(255, 255, 255, 0.08);
            }}
            QPushButton#IconBtn[active="true"] {{
                background: rgba(124, 131, 247, 0.16);
            }}
            QPushButton#CloseIconBtn {{
                background: transparent;
                border: none;
                border-radius: 6px;
            }}
            QPushButton#CloseIconBtn:hover {{
                background: rgba(248, 113, 113, 0.22);
            }}
            QTextBrowser {{
                background: transparent;
                border: none;
                color: #DCE0EB;
                selection-background-color: rgba(124, 131, 247, 0.35);
            }}
            QScrollBar:vertical {{
                background: transparent;
                width: 5px;
                margin: 2px 0;
            }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
                background: transparent;
            }}
            QScrollBar::handle:vertical {{
                background: rgba(255, 255, 255, 0.18);
                border-radius: 2.5px;
                min-height: 26px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: rgba(255, 255, 255, 0.34);
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0px;
                background: transparent;
            }}
            """
        )

        shadow = QGraphicsDropShadowEffect(self._card)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, 155))
        self._card.setGraphicsEffect(shadow)

        card_layout = QVBoxLayout(self._card)
        card_layout.setContentsMargins(0, 0, 0, 0)
        card_layout.setSpacing(0)

        # ---- 1. 顶部极简标题栏 ----
        self._header = QWidget()
        self._header.setFixedHeight(40)
        self._header.setCursor(Qt.CursorShape.OpenHandCursor)
        header_layout = QHBoxLayout(self._header)
        header_layout.setContentsMargins(14, 0, 10, 0)
        header_layout.setSpacing(8)

        self._dot = _StatusDot(self._accent)
        header_layout.addWidget(self._dot)

        badge_text = "语境查词" if self._is_word else "段落翻译"
        badge_bg = COLORS["word_soft"] if self._is_word else COLORS["accent_soft"]
        badge_fg = COLORS["word_accent"] if self._is_word else "#A5B4FC"
        mode_badge = QLabel(badge_text)
        mode_badge.setFixedHeight(22)
        mode_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mode_badge.setStyleSheet(
            f"background: {badge_bg}; color: {badge_fg}; border-radius: 6px; "
            f"padding: 0px 8px; font-size: 11px; font-weight: 600;"
        )
        header_layout.addWidget(mode_badge, 0, Qt.AlignmentFlag.AlignVCenter)

        self._status_lbl = QLabel("连接中…")
        self._status_lbl.setStyleSheet("color: #7D8496; font-size: 11.5px;")
        header_layout.addWidget(self._status_lbl, 1)

        self._btn_preview = self._make_icon_btn(
            "image",
            "显示/隐藏截图预览",
            color="#A5B4FC" if self._preview_visible else "#8C93A4",
        )
        self._btn_preview.setProperty("active", self._preview_visible)
        self._btn_preview.clicked.connect(self._toggle_preview)
        header_layout.addWidget(self._btn_preview)

        self._btn_copy = self._make_icon_btn("copy", "复制译文")
        self._btn_copy.clicked.connect(self._copy_result)
        header_layout.addWidget(self._btn_copy)

        self._btn_retry = self._make_icon_btn("refresh", "重新翻译")
        self._btn_retry.clicked.connect(self.start_translation)
        header_layout.addWidget(self._btn_retry)

        self._btn_pin = self._make_icon_btn(
            "pin_filled", "置顶悬浮（标题栏滚轮可调透明度）", color="#A5B4FC"
        )
        self._btn_pin.setProperty("active", True)
        self._btn_pin.clicked.connect(self._toggle_pin)
        header_layout.addWidget(self._btn_pin)

        self._btn_close = self._make_icon_btn(
            "close", "关闭卡片 (Esc)", color="#8C93A4", danger_hover=True
        )
        self._btn_close.clicked.connect(self.close)
        header_layout.addWidget(self._btn_close)

        card_layout.addWidget(self._header)

        # ---- 2. 极细流光分隔线 ----
        self._shimmer = ShimmerDivider(self._accent)
        card_layout.addWidget(self._shimmer)

        # ---- 3. 主内容区（留白舒展）----
        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(15, 11, 14, 8)
        body_layout.setSpacing(10)

        # 截图紧凑画框
        self._preview_box = QFrame()
        self._preview_box.setObjectName("PreviewBox")
        self._preview_box.setStyleSheet(
            "#PreviewBox { background: rgba(11, 12, 15, 0.72); "
            "border: 1px solid rgba(255, 255, 255, 0.07); border-radius: 9px; } "
            "#PreviewBox QLabel { background: transparent; border: none; }"
        )
        prev_layout = QHBoxLayout(self._preview_box)
        prev_layout.setContentsMargins(8, 6, 8, 6)
        self._preview_lbl = _ClickablePreviewLabel()
        self._preview_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview_lbl.setCursor(Qt.CursorShape.PointingHandCursor)
        self._preview_lbl.setToolTip("点击查看发送给大模型的完整清晰图")
        self._preview_lbl.clicked.connect(self._open_full_image)
        self._update_preview_pixmap()
        prev_layout.addWidget(self._preview_lbl)
        self._preview_box.setVisible(self._preview_visible)
        body_layout.addWidget(self._preview_box)

        # Markdown 流式文本区
        self._browser = QTextBrowser()
        self._browser.setOpenExternalLinks(True)
        self._browser.setFont(QFont("Microsoft YaHei UI", 10))
        self._browser.setHtml(self._placeholder_html())
        body_layout.addWidget(self._browser, 1)

        # 极简底栏
        footer = QHBoxLayout()
        footer.setContentsMargins(1, 0, 0, 0)
        footer.setSpacing(8)

        self._model_lbl = QLabel(self._cfg.model)
        self._model_lbl.setStyleSheet("color: #5C6273; font-size: 11px;")
        footer.addWidget(self._model_lbl, 1)

        self._btn_settings = QPushButton("前往配置")
        self._btn_settings.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_settings.setVisible(False)
        self._btn_settings.setStyleSheet(
            "background: #7C83F7; color: #FFFFFF; border: none; border-radius: 6px; "
            "padding: 4px 12px; font-size: 11.5px; font-weight: 600;"
        )
        self._btn_settings.clicked.connect(self.open_settings_requested.emit)
        footer.addWidget(self._btn_settings)

        grip = _SubtleGrip(self._card)
        footer.addWidget(
            grip, 0, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight
        )
        body_layout.addLayout(footer)

        card_layout.addWidget(body, 1)
        outer.addWidget(self._card)

    def _placeholder_html(self) -> str:
        msg = (
            "正在结合周围上下文解析目标词义，你可以随时拖动此卡片…"
            if self._is_word
            else "正在识别截图并结合语境翻译，你可以随时拖动此卡片…"
        )
        return f"{_MARKDOWN_CSS}<body><p class='placeholder'>{msg}</p></body>"

    def _update_preview_pixmap(self) -> None:
        pm = self._capture.preview_pixmap
        if pm.isNull():
            self._preview_visible = False
            self._preview_box.setVisible(False)
            return
        scaled = pm.scaled(
            QSize(400, 68),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        # 给截图缩略图加上柔和 6px 圆角裁切，与深色画框自然融合
        rounded = QPixmap(scaled.size())
        rounded.fill(Qt.GlobalColor.transparent)
        painter = QPainter(rounded)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        from PySide6.QtGui import QPainterPath

        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, scaled.width(), scaled.height()), 6.0, 6.0)
        painter.setClipPath(clip)
        painter.drawPixmap(0, 0, scaled)
        painter.end()
        self._preview_lbl.setPixmap(rounded)

    def _position_near_selection(self, cascade_index: int) -> None:
        sel = self._capture.selection_global_rect
        scr = self._capture.screen_geometry
        w, h = self.width(), self.height()
        margin = 14
        offset = (cascade_index % 6) * 24

        x = sel.left() + offset
        y = sel.bottom() + margin + offset

        if y + h > scr.bottom() - 24:
            above_y = sel.top() - h - margin
            if above_y >= scr.top() + 12:
                y = above_y
            else:
                right_x = sel.right() + margin
                if right_x + w <= scr.right() - 12:
                    x = right_x
                    y = max(scr.top() + 16, min(sel.top(), scr.bottom() - h - 24))
                else:
                    y = max(scr.top() + 16, scr.bottom() - h - 24)

        x = max(scr.left() + 8, min(x, scr.right() - w - 8))
        y = max(scr.top() + 8, min(y, scr.bottom() - h - 8))
        self.move(x, y)

    # ---------------- 翻译流式任务 ----------------

    def update_config(self, cfg: AppConfig) -> None:
        self._cfg = cfg
        self._model_lbl.setText(cfg.model)

    def start_translation(self) -> None:
        self._stop_worker()
        self._btn_settings.setVisible(False)

        if not self._cfg.is_configured():
            self._shimmer.set_loading(False)
            self._dot.set_state(COLORS["danger"], pulsing=False)
            self._status_lbl.setText("尚未配置模型")
            self._browser.setHtml(
                f"{_MARKDOWN_CSS}<body><div class='err'>"
                "<strong>尚未配置视觉大模型接口</strong><br><br>"
                "点击右下角「前往配置」填入 API Key（支持硅基流动、通义千问、智谱、Gemini、OpenAI 或本地 Ollama），"
                "保存后点右上角刷新图标即可直接翻译。"
                "</div></body>"
            )
            self._btn_settings.setVisible(True)
            return

        self._raw_markdown = ""
        self._dirty = False
        self._shimmer.set_loading(True)
        self._dot.set_state(self._accent, pulsing=True)
        self._status_lbl.setText("解析语境中…" if self._is_word else "识图翻译中…")
        self._browser.setHtml(self._placeholder_html())

        self._worker = _TranslateWorker(
            cfg=self._cfg,
            image_bytes=self._capture.llm_image_bytes,
            mode=self._capture.mode,
        )
        self._worker.chunk_received.connect(self._on_chunk)
        self._worker.status_changed.connect(self._on_status)
        self._worker.finished_ok.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._render_timer.start()
        self._worker.start()

    def _on_status(self, msg: str) -> None:
        self._status_lbl.setText(msg)

    def _on_chunk(self, chunk: str) -> None:
        if not self._raw_markdown:
            self._status_lbl.setText("流式生成中…")
        self._raw_markdown += chunk
        self._dirty = True

    def _flush_render(self) -> None:
        if not self._dirty:
            return
        self._dirty = False
        sb = self._browser.verticalScrollBar()
        at_bottom = sb.value() >= sb.maximum() - 24
        self._browser.setHtml(render_markdown_html(self._raw_markdown))
        if at_bottom:
            sb.setValue(sb.maximum())
        self._auto_grow_height()

    def _auto_grow_height(self) -> None:
        vp_w = self._browser.viewport().width()
        target_w = vp_w if vp_w > 120 else max(260, self.width() - 62)
        doc = self._browser.document()
        doc.setTextWidth(float(target_w))
        doc_h = int(doc.size().height()) + 8
        prev_h = (self._preview_box.sizeHint().height() + 10) if self._preview_visible else 0
        extra = 112 + prev_h
        desired = max(230, min(560, doc_h + extra))
        if desired > self.height() and self.height() < 560:
            self.resize(self.width(), desired)

    def _on_finished(self, full_text: str, elapsed: float) -> None:
        self._render_timer.stop()
        self._btn_settings.setVisible(False)
        self._raw_markdown = full_text
        self._browser.setHtml(render_markdown_html(self._raw_markdown))
        self._auto_grow_height()
        self._shimmer.set_loading(False)
        self._dot.set_state(COLORS["success"], pulsing=False)
        self._status_lbl.setText(f"{elapsed:.1f}s")

    def _on_failed(self, err_msg: str) -> None:
        self._render_timer.stop()
        self._shimmer.set_loading(False)
        self._dot.set_state(COLORS["danger"], pulsing=False)
        self._status_lbl.setText("请求失败")
        safe = (
            err_msg.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace("\n", "<br>")
        )
        self._browser.setHtml(
            f"{_MARKDOWN_CSS}<body><div class='err'><strong>翻译失败</strong><br><br>{safe}</div></body>"
        )
        self._btn_settings.setVisible(True)

    # ---------------- 交互操作 ----------------

    def _refresh_btn_style(self, btn: QPushButton) -> None:
        btn.style().unpolish(btn)
        btn.style().polish(btn)

    def _toggle_preview(self) -> None:
        self._preview_visible = not self._preview_visible
        self._preview_box.setVisible(self._preview_visible)
        self._btn_preview.setProperty("active", self._preview_visible)
        self._btn_preview.setIcon(
            render_stroke_icon(
                "image",
                color="#A5B4FC" if self._preview_visible else "#8C93A4",
                size=14,
            )
        )
        self._refresh_btn_style(self._btn_preview)

    def _open_full_image(self) -> None:
        title = (
            "发送给大模型的红框上下文图" if self._is_word else "截图原图"
        )
        dlg = _ImageViewerDialog(self._capture.llm_image_bytes, title, self)
        dlg.exec()

    def _copy_result(self) -> None:
        text = self._raw_markdown.strip() or self._browser.toPlainText().strip()
        if not text:
            return
        QApplication.clipboard().setText(text)
        self._btn_copy.setIcon(render_stroke_icon("check", color="#34D399", size=14))
        old_status = self._status_lbl.text()
        self._status_lbl.setText("已复制到剪贴板")

        def _restore() -> None:
            self._btn_copy.setIcon(render_stroke_icon("copy", color="#8C93A4", size=14))
            if self._status_lbl.text() == "已复制到剪贴板":
                self._status_lbl.setText(old_status)

        QTimer.singleShot(1400, _restore)

    def _toggle_pin(self) -> None:
        self._pinned = not self._pinned
        pos = self.pos()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self._pinned)
        self.show()
        self.move(pos)
        self._btn_pin.setProperty("active", self._pinned)
        self._btn_pin.setIcon(
            render_stroke_icon(
                "pin_filled" if self._pinned else "pin",
                color="#A5B4FC" if self._pinned else "#8C93A4",
                size=14,
            )
        )
        self._refresh_btn_style(self._btn_pin)
        self._status_lbl.setText("已置顶" if self._pinned else "取消置顶")

    # ---------------- 自由拖动 & 标题栏滚轮调透明度 ----------------

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = (
                event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            )
            self._header.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and (
            event.buttons() & Qt.MouseButton.LeftButton
        ):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = None
            self._header.setCursor(Qt.CursorShape.OpenHandCursor)
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        local_pt = self._card.mapFrom(self, event.position().toPoint())
        if self._header.geometry().contains(local_pt):
            delta = 0.05 if event.angleDelta().y() > 0 else -0.05
            self._opacity = max(0.45, min(1.0, self._opacity + delta))
            self.setWindowOpacity(self._opacity)
            self._status_lbl.setText(f"透明度 {int(round(self._opacity * 100))}%")
            event.accept()
            return
        super().wheelEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.close()
            return
        super().keyPressEvent(event)

    def _stop_worker(self) -> None:
        self._render_timer.stop()
        if self._worker is not None:
            self._worker.cancel()
            if self._worker.isRunning():
                self._worker.wait(1500)
            self._worker = None

    def closeEvent(self, event) -> None:
        self._stop_worker()
        self.closed_signal.emit(self)
        super().closeEvent(event)
