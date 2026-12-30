"""Интеграция с системой: протокол winloadxray:// и ярлык в меню (Linux)."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

from .. import APP_NAME, URL_SCHEME
from ..paths import assets_dir, get_executable_path, is_frozen
from .autostart import desktop_exec_line

DESKTOP_ID = APP_NAME.lower() + ".desktop"


def _exec_args():
    """Команда запуска: в сборке — сам бинарь, из исходников — python + скрипт."""
    exe_path = get_executable_path()
    if not is_frozen() or exe_path.endswith(".py"):
        return [sys.executable, exe_path]
    return [exe_path]


def _linux_icon_path() -> str:
    for name in ("ico.png", "icon.ico"):
        path = os.path.join(assets_dir(), name)
        if os.path.exists(path):
            return path
    return APP_NAME.lower()


def install_linux_menu_entry() -> bool:
    """Создаёт ~/.local/share/applications/winloadxray.desktop (ярлык в меню приложений)."""
    if not sys.platform.startswith("linux"):
        return False
    try:
        data_home = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
        apps_dir = os.path.join(data_home, "applications")
        os.makedirs(apps_dir, exist_ok=True)
        content = (
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name={name}\n"
            "Comment=VPN клиент (Xray-core)\n"
            "Exec={exec_line}\n"
            "Icon={icon}\n"
            "Terminal=false\n"
            "Categories=Network;\n"
            "MimeType=x-scheme-handler/{scheme};\n"
            "StartupWMClass={name}\n"
        ).format(
            name=APP_NAME,
            exec_line=desktop_exec_line(_exec_args()),
            icon=_linux_icon_path(),
            scheme=URL_SCHEME,
        )
        with open(os.path.join(apps_dir, DESKTOP_ID), "w", encoding="utf-8") as fh:
            fh.write(content)
        if shutil.which("xdg-mime"):
            subprocess.run(
                ["xdg-mime", "default", DESKTOP_ID, "x-scheme-handler/" + URL_SCHEME],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=10,
            )
        if shutil.which("update-desktop-database"):
            subprocess.run(
                ["update-desktop-database", apps_dir],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=10,
            )
        return True
    except Exception:
        return False


def register_url_protocol() -> None:
    """Регистрирует схему winloadxray://add/... в системе (Windows: реестр, Linux: .desktop)."""
    if sys.platform.startswith("linux"):
        install_linux_menu_entry()
        return
    if sys.platform != "win32":
        return
    try:
        import winreg

        command = " ".join('"{}"'.format(arg) for arg in _exec_args()) + ' "%1"'
        key_path = "Software\\Classes\\" + URL_SCHEME
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, "URL:{} Protocol".format(APP_NAME))
            winreg.SetValueEx(key, "URL Protocol", 0, winreg.REG_SZ, "")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path + r"\shell\open\command") as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, command)
    except Exception:
        pass
