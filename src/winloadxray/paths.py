"""Пути к ресурсам и каталогу данных приложения (Windows и Linux)."""
from __future__ import annotations

import os
import sys

from . import APP_NAME

ENV_HOME = "WINLOADXRAY_HOME"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def resource_path(relative_path: str) -> str:
    """Путь к ресурсу внутри сборки PyInstaller или рядом с исходниками."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, relative_path)
    # src/winloadxray/paths.py -> корень пакета
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), relative_path)


def assets_dir() -> str:
    return resource_path("assets")


def xray_asset_dir() -> str:
    """Каталог с бинарём ядра и .dat-файлами (geoip/geosite).

    В сборке это <_MEIPASS>/xray, в исходниках — можно указать WINLOADXRAY_XRAY_DIR
    (например, vendor/xray/windows-64), иначе <пакет>/xray.
    """
    override = os.environ.get("WINLOADXRAY_XRAY_DIR")
    # всегда абсолютный путь: ядро запускается с cwd = каталог ядра, и относительный
    # путь к исполняемому файлу после смены cwd уже не найдётся (Linux/CI)
    if override:
        return os.path.abspath(override)
    return os.path.abspath(resource_path("xray"))


def xray_binary_path() -> str:
    name = "xray.exe" if os.name == "nt" else "xray"
    return os.path.join(xray_asset_dir(), name)


def xray_version() -> str:
    """Версия ядра, записанная при сборке (vendor/xray/<target>/VERSION)."""
    try:
        with open(os.path.join(xray_asset_dir(), "VERSION"), "r", encoding="utf-8") as fh:
            return fh.read().strip()
    except Exception:
        return ""


def get_executable_path() -> str:
    """Путь к запущенному .exe (в сборке) или к __main__.py (в исходниках)."""
    if is_frozen():
        return sys.executable
    argv0 = os.path.abspath(sys.argv[0]) if sys.argv and sys.argv[0] else ""
    return argv0 or sys.executable


def app_home(override: str = None) -> str:
    """Каталог данных: %APPDATA%\\winLoadXRAY на Windows, ~/.config/winLoadXRAY на Linux."""
    if override:
        return override
    env = os.environ.get(ENV_HOME)
    if env:
        return env
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, APP_NAME)
    xdg = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(xdg, APP_NAME)
