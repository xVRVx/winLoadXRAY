"""Включение/выключение системного прокси: реестр Windows или gsettings (GNOME/Cinnamon/MATE)."""
from __future__ import annotations

import os
import shutil
import subprocess

INTERNET_SETTINGS = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"


class WindowsSystemProxy:
    def __init__(self, host: str = "127.0.0.1", port: int = 2080):
        self.host = host
        self.port = int(port)

    def enable(self) -> None:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, INTERNET_SETTINGS, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 1)
            winreg.SetValueEx(key, "ProxyServer", 0, winreg.REG_SZ, "{}:{}".format(self.host, self.port))

    def disable(self) -> None:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, INTERNET_SETTINGS, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 0)


class LinuxSystemProxy:
    """Системный прокси через gsettings org.gnome.system.proxy (GNOME, Cinnamon, MATE, Xfce-обёртки)."""

    SCHEMA = "org.gnome.system.proxy"

    def __init__(self, host: str = "127.0.0.1", port: int = 2080):
        self.host = host
        self.port = int(port)

    def _require_gsettings(self) -> str:
        tool = shutil.which("gsettings")
        if not tool:
            raise RuntimeError("gsettings не найден (нет GNOME-настроек прокси в этой системе)")
        return tool

    def _set(self, tool: str, schema: str, key: str, value: str) -> None:
        result = subprocess.run(
            [tool, "set", schema, key, value],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=10,
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr.decode("utf-8", errors="ignore").strip() or "gsettings set failed")

    def enable(self) -> None:
        tool = self._require_gsettings()
        for schema in ("org.gnome.system.proxy.http", "org.gnome.system.proxy.https", "org.gnome.system.proxy.socks"):
            self._set(tool, schema, "host", self.host)
            self._set(tool, schema, "port", str(self.port))
        self._set(tool, self.SCHEMA, "mode", "manual")

    def disable(self) -> None:
        tool = self._require_gsettings()
        self._set(tool, self.SCHEMA, "mode", "none")


def create_system_proxy(host: str = "127.0.0.1", port: int = 2080):
    if os.name == "nt":
        return WindowsSystemProxy(host, port)
    return LinuxSystemProxy(host, port)
