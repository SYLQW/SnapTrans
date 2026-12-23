"""Windows 原生全局快捷键管理 (RegisterHotKey + QAbstractNativeEventFilter)."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import sys
from typing import Optional, Tuple

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Signal
from PySide6.QtWidgets import QWidget


WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

_SPECIAL_VK: dict[str, int] = {
    "SPACE": 0x20,
    "TAB": 0x09,
    "RETURN": 0x0D,
    "ENTER": 0x0D,
    "ESC": 0x1B,
    "ESCAPE": 0x1B,
    "BACKSPACE": 0x08,
    "DELETE": 0x2E,
    "DEL": 0x2E,
    "INSERT": 0x2D,
    "INS": 0x2D,
    "HOME": 0x24,
    "END": 0x23,
    "PAGEUP": 0x21,
    "PGUP": 0x21,
    "PAGEDOWN": 0x22,
    "PGDN": 0x22,
    "UP": 0x26,
    "DOWN": 0x28,
    "LEFT": 0x25,
    "RIGHT": 0x27,
    "PRINTSCREEN": 0x2C,
    "PAUSE": 0x13,
    "`": 0xC0,
    "~": 0xC0,
    "-": 0xBD,
    "=": 0xBB,
    "[": 0xDB,
    "]": 0xDD,
    "\\": 0xDC,
    ";": 0xBA,
    "'": 0xDE,
    ",": 0xBC,
    ".": 0xBE,
    "/": 0xBF,
}

for _i in range(1, 25):
    _SPECIAL_VK[f"F{_i}"] = 0x6F + _i  # F1=0x70 .. F24=0x87


def parse_hotkey(hotkey_str: str) -> Tuple[int, int]:
    """将 'Alt+Q' / 'Ctrl+Shift+A' / 'F2' 解析为 (win32_modifiers, vk_code)."""
    if not hotkey_str or not hotkey_str.strip():
        raise ValueError("快捷键不能为空")

    parts = [p.strip() for p in hotkey_str.split("+") if p.strip()]
    if not parts:
        raise ValueError("快捷键格式无效")

    mods = 0
    key_token: Optional[str] = None
    for part in parts:
        upper = part.upper()
        if upper in ("CTRL", "CONTROL"):
            mods |= MOD_CONTROL
        elif upper == "ALT":
            mods |= MOD_ALT
        elif upper == "SHIFT":
            mods |= MOD_SHIFT
        elif upper in ("WIN", "META", "SUPER"):
            mods |= MOD_WIN
        else:
            if key_token is not None:
                raise ValueError(f"快捷键包含多个主键: {hotkey_str}")
            key_token = upper

    if key_token is None:
        raise ValueError("请指定至少一个主键（例如 Alt+Q 或 F2）")

    if len(key_token) == 1 and ("A" <= key_token <= "Z" or "0" <= key_token <= "9"):
        vk = ord(key_token)
    elif key_token in _SPECIAL_VK:
        vk = _SPECIAL_VK[key_token]
    else:
        raise ValueError(f"暂不支持的按键: {key_token}")

    # 避免单个普通字母/数字被注册为全局热键导致无法打字
    is_function_key = 0x70 <= vk <= 0x87
    if mods == 0 and not is_function_key:
        raise ValueError("非功能键必须搭配修饰键（如 Alt+Q、Ctrl+Shift+T）")

    return mods | MOD_NOREPEAT, vk


class _WinHotkeyEventFilter(QAbstractNativeEventFilter):
    def __init__(self, hotkey_id: int, callback) -> None:
        super().__init__()
        self._hotkey_id = hotkey_id
        self._callback = callback

    def nativeEventFilter(self, eventType, message):
        if sys.platform == "win32" and eventType in (
            b"windows_generic_MSG",
            b"windows_dispatcher_MSG",
        ):
            try:
                msg = ctypes.cast(int(message), ctypes.POINTER(wintypes.MSG)).contents
                if msg.message == WM_HOTKEY and msg.wParam == self._hotkey_id:
                    self._callback()
                    return True, 0
            except Exception:
                pass
        return False, 0


class GlobalHotkeyManager(QObject):
    """基于 Win32 RegisterHotKey 的全局快捷键管理器（免管理员权限、无底层钩子冲突）."""

    triggered = Signal()

    def __init__(self, app, hotkey_id: int = 0x5354) -> None:
        super().__init__()
        self._app = app
        self._hotkey_id = hotkey_id
        self._registered = False
        self._current_hotkey = ""

        # 使用一个隐藏 QWidget 的原生 HWND 接收 WM_HOTKEY，确保事件稳定送达 Qt 事件循环
        self._anchor = QWidget()
        self._anchor.setWindowTitle("SnapTransHotkeyAnchor")
        self._hwnd = int(self._anchor.winId())

        self._filter = _WinHotkeyEventFilter(self._hotkey_id, self.triggered.emit)
        self._app.installNativeEventFilter(self._filter)

    @property
    def current_hotkey(self) -> str:
        return self._current_hotkey

    def register(self, hotkey_str: str) -> Tuple[bool, str]:
        """注册或热更新全局快捷键，返回 (成功与否, 错误消息)."""
        if sys.platform != "win32":
            return False, "当前仅支持 Windows 全局快捷键"

        try:
            mods, vk = parse_hotkey(hotkey_str)
        except ValueError as exc:
            return False, str(exc)

        old_hotkey = self._current_hotkey
        self.unregister()

        user32 = ctypes.windll.user32
        ok = bool(user32.RegisterHotKey(self._hwnd, self._hotkey_id, mods, vk))
        if ok:
            self._registered = True
            self._current_hotkey = hotkey_str
            return True, ""

        # 注册失败时尝试恢复旧热键
        if old_hotkey:
            try:
                old_mods, old_vk = parse_hotkey(old_hotkey)
                if user32.RegisterHotKey(self._hwnd, self._hotkey_id, old_mods, old_vk):
                    self._registered = True
                    self._current_hotkey = old_hotkey
            except Exception:
                pass

        return (
            False,
            f"快捷键「{hotkey_str}」已被其他软件占用，请在设置中更换其他组合（如 Alt+Q、Alt+A、F2 等）",
        )

    def unregister(self) -> None:
        if sys.platform == "win32" and self._registered:
            try:
                ctypes.windll.user32.UnregisterHotKey(self._hwnd, self._hotkey_id)
            except Exception:
                pass
            self._registered = False

    def cleanup(self) -> None:
        self.unregister()
        try:
            self._app.removeNativeEventFilter(self._filter)
        except Exception:
            pass
        self._anchor.deleteLater()
