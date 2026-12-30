"""Автозапуск приложения при входе в систему: реестр Run (Windows) или ~/.config/autostart (Linux)."""
from __future__ import annotations

import os

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
AUTOSTART_FLAG = "--autostart"


def desktop_exec_quote(value: str) -> str:
    """Цитирование аргумента для строки Exec= в .desktop-файле.

    По специфекации freedesktop в Exec используются двойные кавычки, а внутри них
    экранируются \\, ", $, ` (правила shell с одинарными кавычками не подходят).
    """
    escaped = str(value).replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("`", "\\`")
    return '"{}"'.format(escaped)


def desktop_exec_line(args, extra_args=()) -> str:
    parts = [desktop_exec_quote(a) for a in list(args) + list(extra_args)]
    return " ".join(parts)


class WindowsAutostart:
    def is_enabled(self, app_name: str, exe_path: str) -> bool:
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
                value, _ = winreg.QueryValueEx(key, app_name)
            return exe_path.lower() in str(value).lower()
        except Exception:
            return False

    def enable(self, app_name: str, exe_path: str) -> None:
        import winreg

        command = '"{}" {}'.format(exe_path, AUTOSTART_FLAG)
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_ALL_ACCESS) as key:
            winreg.SetValueEx(key, app_name, 0, winreg.REG_SZ, command)

    def disable(self, app_name: str, exe_path: str = "") -> None:
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_ALL_ACCESS) as key:
                winreg.DeleteValue(key, app_name)
        except FileNotFoundError:
            pass


class LinuxAutostart:
    """Файл ~/.config/autostart/<app>.desktop — понимают GNOME, KDE, Xfce, Cinnamon, MATE."""

    def __init__(self):
        config_home = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
        self.autostart_dir = os.path.join(config_home, "autostart")

    def desktop_path(self, app_name: str) -> str:
        return os.path.join(self.autostart_dir, app_name + ".desktop")

    def is_enabled(self, app_name: str, exe_path: str) -> bool:
        path = self.desktop_path(app_name)
        if not os.path.exists(path):
            return False
        try:
            with open(path, "r", encoding="utf-8") as fh:
                content = fh.read()
            return exe_path in content
        except Exception:
            return False

    def enable(self, app_name: str, exe_path: str) -> None:
        os.makedirs(self.autostart_dir, exist_ok=True)
        content = (
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name={name}\n"
            "Comment=VPN клиент (Xray-core)\n"
            "Exec={exec_line}\n"
            "Terminal=false\n"
            "X-GNOME-Autostart-enabled=true\n"
        ).format(name=app_name, exec_line=desktop_exec_line([exe_path], [AUTOSTART_FLAG]))
        with open(self.desktop_path(app_name), "w", encoding="utf-8") as fh:
            fh.write(content)

    def disable(self, app_name: str, exe_path: str = "") -> None:
        try:
            os.remove(self.desktop_path(app_name))
        except OSError:
            pass


def create_autostart():
    if os.name == "nt":
        return WindowsAutostart()
    return LinuxAutostart()
