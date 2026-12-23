"""现代侧边导航分栏设置中心（原生暗色窗框 + 自定义开关与分段控件）."""

from __future__ import annotations

import os
from typing import Optional

from PySide6.QtCore import QSize, Qt, QThread, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..config import (
    PROVIDER_PRESETS,
    AppConfig,
    get_config_dir,
    is_auto_start_enabled,
)
from ..hotkey import parse_hotkey
from ..llm_client import test_connection
from .icons import create_app_icon, render_stroke_icon
from .theme import (
    COLORS,
    FONT_FAMILY,
    SegmentedControl,
    StyledComboBox,
    ToggleSwitch,
    apply_windows_dark_titlebar,
)


class _TestWorker(QThread):
    done = Signal(bool, str)

    def __init__(self, cfg: AppConfig) -> None:
        super().__init__()
        self._cfg = cfg

    def run(self) -> None:
        ok, msg = test_connection(self._cfg)
        self.done.emit(ok, msg)


class HotkeyLineEdit(QLineEdit):
    """按键胶囊风格快捷键录制框."""

    def __init__(self, text: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self.setReadOnly(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setPlaceholderText("点击此处，直接按下想设置的组合键")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if key in (
            Qt.Key.Key_Control,
            Qt.Key.Key_Shift,
            Qt.Key.Key_Alt,
            Qt.Key.Key_Meta,
            Qt.Key.Key_unknown,
        ):
            return
        if key == Qt.Key.Key_Escape:
            self.clearFocus()
            return

        parts: list[str] = []
        mods = event.modifiers()
        if mods & Qt.KeyboardModifier.ControlModifier:
            parts.append("Ctrl")
        if mods & Qt.KeyboardModifier.AltModifier:
            parts.append("Alt")
        if mods & Qt.KeyboardModifier.ShiftModifier:
            parts.append("Shift")
        if mods & Qt.KeyboardModifier.MetaModifier:
            parts.append("Win")

        key_name = self._qt_key_to_name(key)
        if not key_name:
            return
        parts.append(key_name)
        candidate = "+".join(parts)

        try:
            parse_hotkey(candidate)
            self.setText(candidate)
        except ValueError:
            pass

    @staticmethod
    def _qt_key_to_name(key: int) -> str:
        if Qt.Key.Key_A <= key <= Qt.Key.Key_Z:
            return chr(key)
        if Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
            return chr(key)
        if Qt.Key.Key_F1 <= key <= Qt.Key.Key_F24:
            return f"F{key - Qt.Key.Key_F1 + 1}"
        special = {
            Qt.Key.Key_Space: "Space",
            Qt.Key.Key_Tab: "Tab",
            Qt.Key.Key_Insert: "Insert",
            Qt.Key.Key_Delete: "Delete",
            Qt.Key.Key_Home: "Home",
            Qt.Key.Key_End: "End",
            Qt.Key.Key_PageUp: "PageUp",
            Qt.Key.Key_PageDown: "PageDown",
            Qt.Key.Key_Up: "Up",
            Qt.Key.Key_Down: "Down",
            Qt.Key.Key_Left: "Left",
            Qt.Key.Key_Right: "Right",
            Qt.Key.Key_QuoteLeft: "`",
            Qt.Key.Key_Minus: "-",
            Qt.Key.Key_Equal: "=",
            Qt.Key.Key_BracketLeft: "[",
            Qt.Key.Key_BracketRight: "]",
            Qt.Key.Key_Semicolon: ";",
            Qt.Key.Key_Apostrophe: "'",
            Qt.Key.Key_Comma: ",",
            Qt.Key.Key_Period: ".",
            Qt.Key.Key_Slash: "/",
            Qt.Key.Key_Backslash: "\\",
        }
        return special.get(key, "")


def _make_card() -> tuple[QFrame, QVBoxLayout]:
    card = QFrame()
    card.setObjectName("SettingCard")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(13)
    return card, layout


def _make_field_label(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setStyleSheet("color: #C7CCD8; font-size: 12.5px; font-weight: 500;")
    return lbl


def _make_divider() -> QFrame:
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet("background-color: rgba(255, 255, 255, 0.06);")
    return line


class SettingsDialog(QDialog):
    config_saved = Signal(object)  # AppConfig

    def __init__(self, cfg: AppConfig, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._cfg = cfg
        self._test_worker: Optional[_TestWorker] = None

        self.setWindowTitle("SnapTrans 偏好设置")
        self.setWindowIcon(create_app_icon())
        self.setFixedSize(748, 540)

        self.setStyleSheet(
            f"""
            QDialog {{
                background-color: {COLORS['bg']};
                color: {COLORS['text_primary']};
                font-family: {FONT_FAMILY};
                font-size: 13px;
            }}
            #Sidebar {{
                background-color: {COLORS['sidebar']};
                border-right: 1px solid rgba(255, 255, 255, 0.06);
            }}
            #SettingCard {{
                background-color: {COLORS['surface']};
                border: 1px solid rgba(255, 255, 255, 0.07);
                border-radius: 12px;
            }}
            QPushButton[nav="true"] {{
                background: transparent;
                color: #8E94A4;
                border: none;
                border-radius: 8px;
                padding: 9px 12px;
                text-align: left;
                font-size: 13px;
                font-weight: 500;
            }}
            QPushButton[nav="true"]:hover {{
                background-color: rgba(255, 255, 255, 0.045);
                color: #E2E5EE;
            }}
            QPushButton[nav="true"]:checked {{
                background-color: rgba(124, 131, 247, 0.14);
                color: #F2F3F7;
                font-weight: 600;
            }}
            QLineEdit, QComboBox, QPlainTextEdit {{
                background-color: {COLORS['surface_alt']};
                color: #F2F3F7;
                border: 1px solid rgba(255, 255, 255, 0.085);
                border-radius: 8px;
                padding: 7px 11px;
                font-size: 13px;
                selection-background-color: #7C83F7;
            }}
            QLineEdit:hover, QComboBox:hover, QPlainTextEdit:hover {{
                border: 1px solid rgba(255, 255, 255, 0.16);
            }}
            QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {{
                border: 1px solid #7C83F7;
                background-color: #252832;
            }}
            QLineEdit#HotkeyInput {{
                font-family: "Cascadia Code", Consolas, monospace;
                font-size: 14px;
                font-weight: 600;
                letter-spacing: 0.6px;
                color: #C7CBFF;
                padding: 8px 14px;
            }}
            QComboBox::drop-down {{
                border: none;
                width: 28px;
                background: transparent;
            }}
            QComboBox::down-arrow {{
                image: none;
                border: none;
                width: 0px;
                height: 0px;
            }}
            QComboBox QAbstractItemView {{
                background-color: #1E2027;
                color: #ECEEF2;
                border: 1px solid rgba(255, 255, 255, 0.12);
                border-radius: 8px;
                padding: 4px;
                selection-background-color: rgba(124, 131, 247, 0.28);
                selection-color: #FFFFFF;
                outline: none;
            }}
            QPushButton#GhostBtn {{
                background-color: rgba(255, 255, 255, 0.05);
                color: #D2D6E2;
                border: 1px solid rgba(255, 255, 255, 0.09);
                border-radius: 8px;
                padding: 7px 14px;
                font-size: 12.5px;
                font-weight: 500;
            }}
            QPushButton#GhostBtn:hover {{
                background-color: rgba(255, 255, 255, 0.09);
                color: #FFFFFF;
            }}
            QPushButton#FlatLinkBtn {{
                background: transparent;
                color: #7D8496;
                border: none;
                border-radius: 7px;
                padding: 7px 10px;
                text-align: left;
                font-size: 12px;
            }}
            QPushButton#FlatLinkBtn:hover {{
                background: rgba(255, 255, 255, 0.05);
                color: #D2D6E2;
            }}
            QPushButton#PrimaryBtn {{
                background-color: #7C83F7;
                color: #FFFFFF;
                border: none;
                border-radius: 8px;
                padding: 7px 20px;
                font-size: 13px;
                font-weight: 600;
            }}
            QPushButton#PrimaryBtn:hover {{
                background-color: #8E94FA;
            }}
            QSlider::groove:horizontal {{
                height: 4px;
                background: #2A2E38;
                border-radius: 2px;
            }}
            QSlider::sub-page:horizontal {{
                background: #7C83F7;
                border-radius: 2px;
            }}
            QSlider::handle:horizontal {{
                background: #F4F5F8;
                width: 14px;
                height: 14px;
                margin: -5px 0;
                border-radius: 7px;
            }}
            """
        )

        self._build_ui()
        self._load_values()
        apply_windows_dark_titlebar(self)

    def _build_ui(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---------------- 左侧极简导航栏 ----------------
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(176)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(12, 18, 12, 14)
        side_layout.setSpacing(4)

        # 品牌标识头
        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(6, 0, 4, 14)
        brand_row.setSpacing(9)
        logo_lbl = QLabel()
        logo_lbl.setPixmap(create_app_icon().pixmap(26, 26))
        brand_row.addWidget(logo_lbl)
        brand_text = QVBoxLayout()
        brand_text.setSpacing(0)
        title_lbl = QLabel("SnapTrans")
        title_lbl.setStyleSheet("color: #F2F3F7; font-size: 14px; font-weight: 600;")
        ver_lbl = QLabel(f"v{__version__}")
        ver_lbl.setStyleSheet("color: #676D7E; font-size: 11px;")
        brand_text.addWidget(title_lbl)
        brand_text.addWidget(ver_lbl)
        brand_row.addLayout(brand_text, 1)
        side_layout.addLayout(brand_row)

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        nav_items = [
            ("模型接口", "sparkles"),
            ("截图与翻译", "crop"),
            ("外观与系统", "sliders"),
        ]
        self._nav_buttons: list[tuple[QPushButton, str]] = []
        for idx, (label, icon_name) in enumerate(nav_items):
            btn = QPushButton(f"  {label}")
            btn.setCheckable(True)
            btn.setProperty("nav", True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setIcon(render_stroke_icon(icon_name, color="#8E94A4", size=15))
            btn.setIconSize(QSize(15, 15))
            self._nav_group.addButton(btn, idx)
            self._nav_buttons.append((btn, icon_name))
            side_layout.addWidget(btn)

        side_layout.addStretch(1)

        open_dir_btn = QPushButton("  打开配置目录")
        open_dir_btn.setObjectName("FlatLinkBtn")
        open_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_dir_btn.setIcon(render_stroke_icon("folder", color="#7D8496", size=14))
        open_dir_btn.setIconSize(QSize(14, 14))
        open_dir_btn.clicked.connect(lambda: os.startfile(str(get_config_dir())))
        side_layout.addWidget(open_dir_btn)

        root.addWidget(sidebar)

        # ---------------- 右侧内容区 + 统一底栏 ----------------
        right_wrap = QWidget()
        right_layout = QVBoxLayout(right_wrap)
        right_layout.setContentsMargins(24, 20, 24, 16)
        right_layout.setSpacing(14)

        self._stack = QStackedWidget()
        self._stack.addWidget(self._build_model_page())
        self._stack.addWidget(self._build_capture_page())
        self._stack.addWidget(self._build_system_page())
        right_layout.addWidget(self._stack, 1)

        # 底部操作栏
        right_layout.addWidget(_make_divider())
        footer = QHBoxLayout()
        footer.setContentsMargins(0, 2, 0, 0)
        footer.setSpacing(10)

        self._footer_tip = QLabel("修改将在保存后立即生效，无需重启")
        self._footer_tip.setStyleSheet("color: #676D7E; font-size: 11.5px;")
        footer.addWidget(self._footer_tip, 1)

        cancel_btn = QPushButton("取消")
        cancel_btn.setObjectName("GhostBtn")
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        footer.addWidget(cancel_btn)

        save_btn = QPushButton("保存并生效")
        save_btn.setObjectName("PrimaryBtn")
        save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_btn.clicked.connect(self._on_save)
        footer.addWidget(save_btn)

        right_layout.addLayout(footer)
        root.addWidget(right_wrap, 1)

        self._nav_group.idClicked.connect(self._switch_page)
        self._nav_buttons[0][0].setChecked(True)
        self._switch_page(0)

    def _switch_page(self, idx: int) -> None:
        self._stack.setCurrentIndex(idx)
        for i, (btn, icon_name) in enumerate(self._nav_buttons):
            color = "#A5B4FC" if i == idx else "#8E94A4"
            btn.setIcon(render_stroke_icon(icon_name, color=color, size=15))

    def _page_header(self, title: str, subtitle: str) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(2, 0, 2, 4)
        lay.setSpacing(3)
        t = QLabel(title)
        t.setStyleSheet("color: #F2F3F7; font-size: 16px; font-weight: 600;")
        s = QLabel(subtitle)
        s.setStyleSheet("color: #848B9D; font-size: 12px;")
        lay.addWidget(t)
        lay.addWidget(s)
        return w

    # ---------------- 页面 1：模型接口 ----------------

    def _build_model_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        layout.addWidget(
            self._page_header(
                "视觉大模型接口",
                "支持任意 OpenAI 兼容的 Vision 模型，直传截图以获得最佳论文与语境理解",
            )
        )

        card, cl = _make_card()

        # 服务商预设 + 模型 两列并排更紧凑高级
        row1 = QHBoxLayout()
        row1.setSpacing(12)

        col_prov = QVBoxLayout()
        col_prov.setSpacing(5)
        col_prov.addWidget(_make_field_label("服务商预设"))
        self._provider_combo = StyledComboBox()
        self._provider_combo.addItems(list(PROVIDER_PRESETS.keys()))
        self._provider_combo.currentTextChanged.connect(self._on_provider_changed)
        col_prov.addWidget(self._provider_combo)
        row1.addLayout(col_prov, 4)

        col_model = QVBoxLayout()
        col_model.setSpacing(5)
        col_model.addWidget(_make_field_label("视觉模型名称"))
        self._model_combo = StyledComboBox()
        self._model_combo.setEditable(True)
        self._model_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        col_model.addWidget(self._model_combo)
        row1.addLayout(col_model, 5)
        cl.addLayout(row1)

        self._provider_hint = QLabel("")
        self._provider_hint.setStyleSheet("color: #7D8496; font-size: 11.5px;")
        cl.addWidget(self._provider_hint)

        # Base URL
        url_box = QVBoxLayout()
        url_box.setSpacing(5)
        url_box.addWidget(_make_field_label("API Base URL"))
        self._base_url_edit = QLineEdit()
        self._base_url_edit.setPlaceholderText("例如 https://api.siliconflow.cn/v1")
        url_box.addWidget(self._base_url_edit)
        cl.addLayout(url_box)

        # API Key + 眼睛图标
        key_box = QVBoxLayout()
        key_box.setSpacing(5)
        key_box.addWidget(_make_field_label("API Key"))
        key_row = QHBoxLayout()
        key_row.setSpacing(8)
        self._api_key_edit = QLineEdit()
        self._api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._api_key_edit.setPlaceholderText("粘贴 API Key（本地 Ollama 可留空）")
        self._toggle_key_btn = QPushButton()
        self._toggle_key_btn.setObjectName("GhostBtn")
        self._toggle_key_btn.setFixedSize(36, 34)
        self._toggle_key_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._toggle_key_btn.setToolTip("显示/隐藏 API Key")
        self._toggle_key_btn.setIcon(render_stroke_icon("eye", color="#9EA4B3", size=15))
        self._toggle_key_btn.clicked.connect(self._toggle_key_visibility)
        key_row.addWidget(self._api_key_edit, 1)
        key_row.addWidget(self._toggle_key_btn)
        key_box.addLayout(key_row)
        cl.addLayout(key_box)

        # 可选代理
        proxy_box = QVBoxLayout()
        proxy_box.setSpacing(5)
        proxy_box.addWidget(_make_field_label("网络代理（可选，默认自动继承系统代理）"))
        self._proxy_edit = QLineEdit()
        self._proxy_edit.setPlaceholderText("如 http://127.0.0.1:7890（留空即可）")
        proxy_box.addWidget(self._proxy_edit)
        cl.addLayout(proxy_box)

        layout.addWidget(card)

        # 测试连接条
        test_row = QHBoxLayout()
        test_row.setContentsMargins(2, 2, 2, 0)
        test_row.setSpacing(10)
        self._test_btn = QPushButton("  测试视觉连接")
        self._test_btn.setObjectName("GhostBtn")
        self._test_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._test_btn.setIcon(render_stroke_icon("bolt", color="#A5B4FC", size=14))
        self._test_btn.clicked.connect(self._run_connection_test)
        self._test_status = QLabel("")
        self._test_status.setWordWrap(True)
        self._test_status.setStyleSheet("font-size: 12px; color: #848B9D;")
        test_row.addWidget(self._test_btn)
        test_row.addWidget(self._test_status, 1)
        layout.addLayout(test_row)

        layout.addStretch(1)
        return page

    # ---------------- 页面 2：截图与翻译 ----------------

    def _build_capture_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        layout.addWidget(
            self._page_header(
                "截图与语境翻译",
                "自定义全局触发快捷键，以及查词时的自动上下文扩展策略",
            )
        )

        # 快捷键卡片
        hk_card, hl = _make_card()
        hk_row = QHBoxLayout()
        hk_row.setSpacing(12)
        hk_info = QVBoxLayout()
        hk_info.setSpacing(2)
        t1 = QLabel("全局截图快捷键")
        t1.setStyleSheet("color: #F2F3F7; font-size: 13px; font-weight: 500;")
        s1 = QLabel("点击右侧输入框，直接按下组合键（如 Alt+Q、F2）")
        s1.setWordWrap(True)
        s1.setStyleSheet("color: #7D8496; font-size: 11.5px;")
        hk_info.addWidget(t1)
        hk_info.addWidget(s1)
        hk_row.addLayout(hk_info, 1)

        self._hotkey_edit = HotkeyLineEdit()
        self._hotkey_edit.setObjectName("HotkeyInput")
        self._hotkey_edit.setFixedWidth(138)
        hk_row.addWidget(self._hotkey_edit)

        reset_hk = QPushButton("重置")
        reset_hk.setObjectName("GhostBtn")
        reset_hk.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_hk.clicked.connect(lambda: self._hotkey_edit.setText("Alt+Q"))
        hk_row.addWidget(reset_hk)
        hl.addLayout(hk_row)
        layout.addWidget(hk_card)

        # 上下文与风格卡片
        ctx_card, cl = _make_card()

        sw_row = QHBoxLayout()
        sw_info = QVBoxLayout()
        sw_info.setSpacing(2)
        t2 = QLabel("小框查词自动附带周围上下文")
        t2.setStyleSheet("color: #F2F3F7; font-size: 13px; font-weight: 500;")
        s2 = QLabel("框选单个英文词时自动向四周扩展并用红框标出，让模型结合所在段落精准释义")
        s2.setWordWrap(True)
        s2.setStyleSheet("color: #7D8496; font-size: 11.5px;")
        sw_info.addWidget(t2)
        sw_info.addWidget(s2)
        sw_row.addLayout(sw_info, 1)
        self._auto_ctx_switch = ToggleSwitch(True)
        sw_row.addWidget(self._auto_ctx_switch)
        cl.addLayout(sw_row)

        cl.addWidget(_make_divider())

        range_box = QVBoxLayout()
        range_box.setSpacing(6)
        range_box.addWidget(_make_field_label("上下文自动扩展范围"))
        self._ctx_range_seg = SegmentedControl(
            [
                ("紧凑 · 单句", (220, 120)),
                ("标准 · 推荐", (320, 180)),
                ("宽广 · 论文长段", (460, 260)),
            ]
        )
        range_box.addWidget(self._ctx_range_seg)
        cl.addLayout(range_box)

        style_box = QVBoxLayout()
        style_box.setSpacing(6)
        style_box.addWidget(_make_field_label("译文表达风格"))
        self._style_seg = SegmentedControl(
            [
                ("学术论文精读", "academic"),
                ("简洁高效", "concise"),
                ("自定义提示词", "custom"),
            ]
        )
        self._style_seg.changed.connect(self._on_style_changed)
        style_box.addWidget(self._style_seg)
        cl.addLayout(style_box)

        self._custom_prompt_edit = QPlainTextEdit()
        self._custom_prompt_edit.setPlaceholderText("输入自定义 System Prompt…")
        self._custom_prompt_edit.setFixedHeight(74)
        cl.addWidget(self._custom_prompt_edit)

        layout.addWidget(ctx_card)
        layout.addStretch(1)
        return page

    # ---------------- 页面 3：外观与系统 ----------------

    def _build_system_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        layout.addWidget(
            self._page_header(
                "外观与系统行为",
                "调整悬浮翻译卡片的视觉透明度与开机静默驻留方式",
            )
        )

        card, cl = _make_card()

        # 透明度滑块
        op_header = QHBoxLayout()
        op_title = QLabel("悬浮卡片默认不透明度")
        op_title.setStyleSheet("color: #F2F3F7; font-size: 13px; font-weight: 500;")
        self._opacity_lbl = QLabel("96%")
        self._opacity_lbl.setStyleSheet(
            "color: #A5B4FC; font-family: Consolas, monospace; font-weight: 600;"
        )
        op_header.addWidget(op_title, 1)
        op_header.addWidget(self._opacity_lbl)
        cl.addLayout(op_header)

        self._opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self._opacity_slider.setRange(55, 100)
        self._opacity_slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self._opacity_slider.valueChanged.connect(
            lambda v: self._opacity_lbl.setText(f"{v}%")
        )
        cl.addWidget(self._opacity_slider)

        op_hint = QLabel("提示：也可以把鼠标悬停在悬浮卡片顶部标题栏上，用滚轮实时调节单张卡片透明度")
        op_hint.setWordWrap(True)
        op_hint.setStyleSheet("color: #7D8496; font-size: 11.5px;")
        cl.addWidget(op_hint)

        cl.addWidget(_make_divider())

        # 开机自启开关
        auto_row = QHBoxLayout()
        auto_info = QVBoxLayout()
        auto_info.setSpacing(2)
        t3 = QLabel("Windows 开机自动启动")
        t3.setStyleSheet("color: #F2F3F7; font-size: 13px; font-weight: 500;")
        s3 = QLabel("随系统静默启动并直接藏入右下角系统托盘，不弹窗打扰")
        s3.setStyleSheet("color: #7D8496; font-size: 11.5px;")
        auto_info.addWidget(t3)
        auto_info.addWidget(s3)
        auto_row.addLayout(auto_info, 1)
        self._autostart_switch = ToggleSwitch(False)
        auto_row.addWidget(self._autostart_switch)
        cl.addLayout(auto_row)

        layout.addWidget(card)

        # 精致快捷键速查卡片
        tips_card, tl = _make_card()
        tips_title = QLabel("高效操作手势")
        tips_title.setStyleSheet("color: #C7CCD8; font-size: 12.5px; font-weight: 600;")
        tl.addWidget(tips_title)

        for key_txt, desc_txt in (
            ("框选时按住 Shift", "临时切换「语境查词」与「段落翻译」模式"),
            ("拖动悬浮卡片", "翻译等待期间可任意拖到旁边，支持多张卡片并存"),
            ("滚轮于卡片顶栏", "实时微调当前卡片透明度"),
            ("Esc / 右键", "取消截图选区，或关闭当前聚焦的翻译卡片"),
        ):
            r = QHBoxLayout()
            kbd = QLabel(key_txt)
            kbd.setFixedWidth(124)
            kbd.setStyleSheet(
                "background: #101114; color: #C7CBFF; border: 1px solid rgba(255,255,255,0.08); "
                "border-radius: 5px; padding: 3px 8px; font-size: 11.5px; font-weight: 500;"
            )
            desc = QLabel(desc_txt)
            desc.setStyleSheet("color: #9EA4B3; font-size: 12px;")
            r.addWidget(kbd)
            r.addWidget(desc, 1)
            tl.addLayout(r)

        layout.addWidget(tips_card)
        layout.addStretch(1)
        return page

    # ---------------- 数据绑定与保存 ----------------

    def _load_values(self) -> None:
        self._provider_combo.blockSignals(True)
        idx = self._provider_combo.findText(self._cfg.provider)
        if idx >= 0:
            self._provider_combo.setCurrentIndex(idx)
        self._provider_combo.blockSignals(False)

        preset = PROVIDER_PRESETS.get(self._provider_combo.currentText(), {})
        self._provider_hint.setText(str(preset.get("hint", "")))
        self._populate_models(preset.get("models", []), self._cfg.model)

        self._base_url_edit.setText(self._cfg.base_url)
        self._api_key_edit.setText(self._cfg.api_key)
        self._proxy_edit.setText(self._cfg.proxy)
        self._hotkey_edit.setText(self._cfg.hotkey)
        self._auto_ctx_switch.setChecked(self._cfg.auto_context)
        self._ctx_range_seg.set_current_data(
            (self._cfg.context_pad_x, self._cfg.context_pad_y)
        )
        self._style_seg.set_current_data(self._cfg.style)
        self._custom_prompt_edit.setPlainText(self._cfg.custom_prompt)
        self._on_style_changed(self._cfg.style)

        self._opacity_slider.setValue(int(round(self._cfg.popup_opacity * 100)))
        self._autostart_switch.setChecked(is_auto_start_enabled())

    def _populate_models(self, models: list, current_model: str) -> None:
        self._model_combo.clear()
        for m in models:
            self._model_combo.addItem(m)
        if current_model:
            if self._model_combo.findText(current_model) < 0:
                self._model_combo.insertItem(0, current_model)
            self._model_combo.setCurrentText(current_model)
            if self._model_combo.lineEdit():
                self._model_combo.lineEdit().setCursorPosition(0)

    def _on_provider_changed(self, name: str) -> None:
        preset = PROVIDER_PRESETS.get(name, {})
        self._provider_hint.setText(str(preset.get("hint", "")))
        url = str(preset.get("base_url", ""))
        if url:
            self._base_url_edit.setText(url)
        models = list(preset.get("models", []))
        self._populate_models(models, models[0] if models else "")

    def _on_style_changed(self, style_val: object) -> None:
        self._custom_prompt_edit.setVisible(style_val == "custom")

    def _toggle_key_visibility(self) -> None:
        if self._api_key_edit.echoMode() == QLineEdit.EchoMode.Password:
            self._api_key_edit.setEchoMode(QLineEdit.EchoMode.Normal)
            self._toggle_key_btn.setIcon(
                render_stroke_icon("eye_off", color="#A5B4FC", size=15)
            )
        else:
            self._api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
            self._toggle_key_btn.setIcon(
                render_stroke_icon("eye", color="#9EA4B3", size=15)
            )

    def _collect_config(self) -> AppConfig:
        pad_x, pad_y = self._ctx_range_seg.current_data()
        return AppConfig(
            provider=self._provider_combo.currentText(),
            base_url=self._base_url_edit.text().strip(),
            api_key=self._api_key_edit.text().strip(),
            model=self._model_combo.currentText().strip(),
            hotkey=self._hotkey_edit.text().strip() or "Alt+Q",
            style=str(self._style_seg.current_data()),
            custom_prompt=self._custom_prompt_edit.toPlainText().strip(),
            auto_context=self._auto_ctx_switch.isChecked(),
            context_threshold_w=self._cfg.context_threshold_w,
            context_threshold_h=self._cfg.context_threshold_h,
            context_pad_x=pad_x,
            context_pad_y=pad_y,
            max_image_side=self._cfg.max_image_side,
            timeout_sec=self._cfg.timeout_sec,
            temperature=self._cfg.temperature,
            popup_opacity=self._opacity_slider.value() / 100.0,
            proxy=self._proxy_edit.text().strip(),
            auto_start=self._autostart_switch.isChecked(),
        )

    def _run_connection_test(self) -> None:
        draft = self._collect_config()
        if not draft.base_url or not draft.model:
            self._test_status.setStyleSheet("color: #F87171; font-size: 12px;")
            self._test_status.setText("请先填写 Base URL 与视觉模型名称")
            return
        self._test_btn.setEnabled(False)
        self._test_status.setStyleSheet("color: #A5B4FC; font-size: 12px;")
        self._test_status.setText("正在发送测试图验证视觉接口…")

        self._test_worker = _TestWorker(draft)
        self._test_worker.done.connect(self._on_test_done)
        self._test_worker.start()

    def _on_test_done(self, ok: bool, msg: str) -> None:
        self._test_btn.setEnabled(True)
        color = "#34D399" if ok else "#F87171"
        self._test_status.setStyleSheet(f"color: {color}; font-size: 12px;")
        self._test_status.setText(msg)

    def _on_save(self) -> None:
        draft = self._collect_config()
        try:
            parse_hotkey(draft.hotkey)
        except ValueError as exc:
            QMessageBox.warning(self, "快捷键无效", str(exc))
            return
        self.config_saved.emit(draft)
        self.accept()
