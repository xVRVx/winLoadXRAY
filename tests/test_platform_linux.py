import os
import subprocess

import pytest

from winloadxray.platform.autostart import LinuxAutostart, desktop_exec_line, desktop_exec_quote
from winloadxray.platform.system_proxy import LinuxSystemProxy, create_system_proxy


def test_desktop_exec_quote():
    assert desktop_exec_quote("/home/user/Apps/winLoadXRAY/winLoadXRAY") == '"/home/user/Apps/winLoadXRAY/winLoadXRAY"'
    assert desktop_exec_quote('/home/a b/"x"$y\\z`w') == '"/home/a b/\\"x\\"\\$y\\\\z\\`w"'
    assert desktop_exec_line(["/opt/app", "/opt/app/x.py"], ["--autostart"]) == '"/opt/app" "/opt/app/x.py" "--autostart"'


def test_linux_autostart_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    auto = LinuxAutostart()
    exe = "/home/user/Apps/winLoadXRAY/winLoadXRAY"

    assert auto.is_enabled("winLoadXRAY", exe) is False

    auto.enable("winLoadXRAY", exe)
    desktop = tmp_path / "autostart" / "winLoadXRAY.desktop"
    assert desktop.exists()
    content = desktop.read_text(encoding="utf-8")
    assert content.startswith("[Desktop Entry]")
    assert 'Exec="{}" "--autostart"'.format(exe) in content
    assert "X-GNOME-Autostart-enabled=true" in content
    assert auto.is_enabled("winLoadXRAY", exe) is True
    assert auto.is_enabled("winLoadXRAY", "/other/path") is False  # другой путь — не наш автозапуск

    auto.disable("winLoadXRAY", exe)
    assert auto.is_enabled("winLoadXRAY", exe) is False
    auto.disable("winLoadXRAY", exe)  # повторное удаление не падает


def _fake_gsettings(monkeypatch, returncode=0, stderr=b""):
    calls = []
    monkeypatch.setattr("winloadxray.platform.system_proxy.shutil.which", lambda name: "/usr/bin/gsettings" if name == "gsettings" else None)

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, returncode, b"", stderr)

    monkeypatch.setattr("winloadxray.platform.system_proxy.subprocess.run", fake_run)
    return calls


def test_linux_system_proxy_enable_disable(monkeypatch):
    calls = _fake_gsettings(monkeypatch)
    proxy = LinuxSystemProxy("127.0.0.1", 2080)

    proxy.enable()
    assert ["/usr/bin/gsettings", "set", "org.gnome.system.proxy.http", "host", "127.0.0.1"] in calls
    assert ["/usr/bin/gsettings", "set", "org.gnome.system.proxy.https", "port", "2080"] in calls
    assert ["/usr/bin/gsettings", "set", "org.gnome.system.proxy.socks", "host", "127.0.0.1"] in calls
    assert calls[-1] == ["/usr/bin/gsettings", "set", "org.gnome.system.proxy", "mode", "manual"]

    calls.clear()
    proxy.disable()
    assert calls == [["/usr/bin/gsettings", "set", "org.gnome.system.proxy", "mode", "none"]]


def test_linux_system_proxy_without_gsettings(monkeypatch):
    monkeypatch.setattr("winloadxray.platform.system_proxy.shutil.which", lambda name: None)
    with pytest.raises(RuntimeError) as exc:
        LinuxSystemProxy().enable()
    assert "gsettings" in str(exc.value)


def test_linux_system_proxy_reports_gsettings_error(monkeypatch):
    _fake_gsettings(monkeypatch, returncode=1, stderr="No such schema".encode())
    with pytest.raises(RuntimeError) as exc:
        LinuxSystemProxy().enable()
    assert "No such schema" in str(exc.value)


def test_create_system_proxy_matches_os():
    proxy = create_system_proxy("127.0.0.1", 2080)
    if os.name == "nt":
        assert proxy.__class__.__name__ == "WindowsSystemProxy"
    else:
        assert proxy.__class__.__name__ == "LinuxSystemProxy"
