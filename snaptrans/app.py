"""SnapTrans 主应用控制器：单实例守护、系统托盘、全局快捷键与多悬浮卡片管理."""

from __future__ import annotations

import sys
from typing import List, Optional

from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QAction
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import APP_NAME, __version__
from .capture import CaptureResult
from .config import (
    AppConfig,
    is_auto_start_enabled,
    load_config,
    save_config,
    set_auto_start,
)
from .hotkey import GlobalHotkeyManager
from .ui.icons import create_app_icon, render_stroke_icon
from .ui.overlay import CaptureSession
from .ui.popup import TranslationPopup
from .ui.settings import SettingsDialog
from .ui.theme import FONT_FAMILY


_IPC_SERVER_NAME = "SnapTransSingleInstanceServerV1"


class SnapTransApp(QObject):
    def __init__(self, qt_app: QApplication) -> None:
        super().__init__()
        self._app = qt_app
        self._app.setApplicationName(APP_NAME)
        self._app.setApplicationVersion(__version__)
        self._app.setQuitOnLastWindowClosed(False)

        self._icon = create_app_icon()
        self._app.setWindowIcon(self._icon)

        self._cfg: AppConfig = load_config()
        self._popups: List[TranslationPopup] = []
        self._capture_session: Optional[CaptureSession] = None
        self._settings_dlg: Optional[SettingsDialog] = None

        self._ipc_server: Optional[QLocalServer] = None
        self._hotkey = GlobalHotkeyManager(self._app)
        self._hotkey.triggered.connect(self.start_capture)

        self._tray = QSystemTrayIcon(self._icon, self)
        self._tray_menu = QMenu()
        self._tray_menu.setStyleSheet(
            f"""
            QMenu {{
                background-color: #18191E;
                color: #ECEEF2;
                border: 1px solid rgba(255, 255, 255, 0.11);
                border-radius: 10px;
                padding: 5px;
                font-family: {FONT_FAMILY};
                font-size: 12.5px;
            }}
            QMenu::item {{
                padding: 7px 22px 7px 12px;
                border-radius: 6px;
                margin: 1px 0;
            }}
            QMenu::item:selected {{
                background-color: rgba(124, 131, 247, 0.22);
                color: #FFFFFF;
            }}
            QMenu::separator {{
                height: 1px;
                background: rgba(255, 255, 255, 0.08);
                margin: 5px 8px;
            }}
            """
        )
        self._tray.setContextMenu(self._tray_menu)
        self._tray.activated.connect(self._on_tray_activated)

    def start(self) -> bool:
        """初始化单实例锁、托盘图标与全局快捷键。若已有实例在运行则返回 False."""
        if not self._acquire_single_instance():
            return False

        self._rebuild_tray_menu()
        self._tray.show()

        ok, err = self._hotkey.register(self._cfg.hotkey)
        self._update_tray_tooltip()

        if not ok:
            self._notify(
                "快捷键注册冲突",
                f"{err}\n你仍可单击托盘图标截图，或在设置中更换快捷键。",
                QSystemTrayIcon.MessageIcon.Warning,
            )
        elif not self._cfg.is_configured():
            self._notify(
                "欢迎使用 SnapTrans",
                f"程序已隐藏在系统托盘（按 {self._cfg.hotkey} 随时截图翻译）。请先配置视觉大模型 API Key。",
            )
            QTimer.singleShot(350, self.open_settings)
        else:
            self._notify(
                "SnapTrans 已就绪",
                f"按下 {self._cfg.hotkey} 或单击托盘图标即可截图翻译（平时静默藏在系统托盘）。",
            )

        return True

    # ---------------- 单实例守护 ----------------

    def _acquire_single_instance(self) -> bool:
        probe = QLocalSocket()
        probe.connectToServer(_IPC_SERVER_NAME)
        if probe.waitForConnected(250):
            probe.write(b"SHOW_SETTINGS")
            probe.flush()
            probe.waitForBytesWritten(250)
            probe.disconnectFromServer()
            return False

        QLocalServer.removeServer(_IPC_SERVER_NAME)
        server = QLocalServer(self)
        if server.listen(_IPC_SERVER_NAME):
            server.newConnection.connect(self._on_second_instance)
            self._ipc_server = server
        return True

    def _on_second_instance(self) -> None:
        if self._ipc_server is None:
            return
        while self._ipc_server.hasPendingConnections():
            sock = self._ipc_server.nextPendingConnection()
            if sock:
                sock.readAll()
                sock.close()
        self._notify(
            "SnapTrans 已在系统托盘运行中",
            f"按 {self._cfg.hotkey} 可直接截图翻译，正在为你打开设置窗口。",
        )
        self.open_settings()

    # ---------------- 系统托盘 ----------------

    def _update_tray_tooltip(self) -> None:
        hk = self._hotkey.current_hotkey or self._cfg.hotkey
        self._tray.setToolTip(f"SnapTrans 截图语义翻译\n快捷键：{hk}\n左键单击直接截图 · 右键打开菜单")

    def _rebuild_tray_menu(self) -> None:
        self._tray_menu.clear()
        hk = self._hotkey.current_hotkey or self._cfg.hotkey

        act_capture = QAction(
            render_stroke_icon("crop", color="#A5B4FC", size=14),
            f"截图翻译\t{hk}",
            self._tray_menu,
        )
        act_capture.triggered.connect(self.start_capture)
        self._tray_menu.addAction(act_capture)

        if self._popups:
            act_raise = QAction(
                render_stroke_icon("layers", color="#9EA4B3", size=14),
                f"置前所有卡片 ({len(self._popups)})",
                self._tray_menu,
            )
            act_raise.triggered.connect(self._raise_all_popups)
            self._tray_menu.addAction(act_raise)

            act_close_all = QAction(
                render_stroke_icon("trash", color="#9EA4B3", size=14),
                "关闭所有卡片",
                self._tray_menu,
            )
            act_close_all.triggered.connect(self._close_all_popups)
            self._tray_menu.addAction(act_close_all)

        self._tray_menu.addSeparator()

        act_settings = QAction(
            render_stroke_icon("sliders", color="#9EA4B3", size=14),
            "偏好设置...",
            self._tray_menu,
        )
        act_settings.triggered.connect(self.open_settings)
        self._tray_menu.addAction(act_settings)

        act_autostart = QAction("开机自动启动", self._tray_menu)
        act_autostart.setCheckable(True)
        act_autostart.setChecked(is_auto_start_enabled())
        act_autostart.triggered.connect(self._toggle_autostart)
        self._tray_menu.addAction(act_autostart)

        self._tray_menu.addSeparator()

        act_quit = QAction(
            render_stroke_icon("power", color="#F87171", size=14),
            "退出 SnapTrans",
            self._tray_menu,
        )
        act_quit.triggered.connect(self.quit_app)
        self._tray_menu.addAction(act_quit)

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.start_capture()

    def _notify(
        self,
        title: str,
        message: str,
        icon: QSystemTrayIcon.MessageIcon = QSystemTrayIcon.MessageIcon.Information,
    ) -> None:
        if self._tray.supportsMessages():
            self._tray.showMessage(title, message, icon, 3500)

    def _toggle_autostart(self, checked: bool) -> None:
        ok = set_auto_start(checked)
        if ok:
            self._cfg.auto_start = checked
            save_config(self._cfg)
        self._rebuild_tray_menu()

    # ---------------- 截图与悬浮卡片 ----------------

    def start_capture(self) -> None:
        if self._capture_session is not None:
            return
        self._capture_session = CaptureSession(self._cfg, self)
        self._capture_session.captured.connect(self._on_captured)
        self._capture_session.cancelled.connect(self._on_capture_cancelled)
        self._capture_session.start()

    def _on_capture_cancelled(self) -> None:
        self._capture_session = None

    def _on_captured(self, result: CaptureResult) -> None:
        self._capture_session = None
        popup = TranslationPopup(
            capture=result,
            cfg=self._cfg,
            cascade_index=len(self._popups),
        )
        popup.closed_signal.connect(self._on_popup_closed)
        popup.open_settings_requested.connect(self.open_settings)
        self._popups.append(popup)
        popup.show()
        popup.raise_()
        popup.activateWindow()
        self._rebuild_tray_menu()

    def _on_popup_closed(self, popup: TranslationPopup) -> None:
        if popup in self._popups:
            self._popups.remove(popup)
        self._rebuild_tray_menu()

    def _raise_all_popups(self) -> None:
        for p in list(self._popups):
            p.show()
            p.raise_()

    def _close_all_popups(self) -> None:
        for p in list(self._popups):
            p.close()
        self._popups.clear()
        self._rebuild_tray_menu()

    # ---------------- 设置窗口 ----------------

    def open_settings(self) -> None:
        if self._settings_dlg is not None and self._settings_dlg.isVisible():
            self._settings_dlg.raise_()
            self._settings_dlg.activateWindow()
            return

        dlg = SettingsDialog(self._cfg)
        dlg.config_saved.connect(self._apply_new_config)
        self._settings_dlg = dlg
        dlg.exec()
        self._settings_dlg = None

    def _apply_new_config(self, new_cfg: AppConfig) -> None:
        old_hotkey = self._cfg.hotkey
        self._cfg = new_cfg
        save_config(self._cfg)
        set_auto_start(self._cfg.auto_start)

        # 同步给现有悬浮卡片（方便点 ↻ 重试立即生效）
        for p in self._popups:
            p.update_config(self._cfg)

        if self._cfg.hotkey != old_hotkey or not self._hotkey.current_hotkey:
            ok, err = self._hotkey.register(self._cfg.hotkey)
            if not ok:
                self._notify("快捷键更新失败", err, QSystemTrayIcon.MessageIcon.Warning)

        self._update_tray_tooltip()
        self._rebuild_tray_menu()

    # ---------------- 退出 ----------------

    def quit_app(self) -> None:
        self._close_all_popups()
        self._hotkey.cleanup()
        self._tray.hide()
        if self._ipc_server is not None:
            self._ipc_server.close()
        self._app.quit()


def main() -> int:
    qt_app = QApplication(sys.argv)
    controller = SnapTransApp(qt_app)
    if not controller.start():
        return 0
    return qt_app.exec()
