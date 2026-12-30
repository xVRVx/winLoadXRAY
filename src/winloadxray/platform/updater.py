"""Самообновление: проверка GitHub Releases, скачивание и подмена исполняемого файла."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time

import requests

from .. import GITHUB_REPO
from ..paths import get_executable_path, is_frozen

RELEASES_API = "https://api.github.com/repos/{}/releases/latest".format(GITHUB_REPO)


def parse_version(v_str):
    """'v1.20-beta' -> (1, 20) для корректного сравнения версий."""
    nums = re.findall(r"\d+", str(v_str))
    return tuple(map(int, nums)) if nums else (0,)


def is_win7() -> bool:
    if sys.platform != "win32":
        return False
    try:
        major = sys.getwindowsversion().major
    except Exception:
        return False
    if major < 10:
        return True
    return "win7" in os.path.basename(get_executable_path()).lower()


def pick_asset(release_data, win7: bool = False, linux: bool = False):
    """Возвращает (version, download_url) подходящего ассета релиза."""
    version = release_data.get("tag_name", "")
    assets = release_data.get("assets", []) or []

    if linux:
        for asset in assets:
            name = asset.get("name", "").lower()
            if name.endswith(".tar.gz") and "linux" in name:
                return version, asset.get("browser_download_url")
        return version, None

    download_url = None
    fallback_url = None
    for asset in assets:
        name = asset.get("name", "").lower()
        if not name.endswith(".exe"):
            continue
        if not fallback_url:
            fallback_url = asset.get("browser_download_url")
        if win7 and "win7" in name:
            download_url = asset.get("browser_download_url")
            break
        if not win7 and "win7" not in name:
            download_url = asset.get("browser_download_url")
            break
    return version, download_url or fallback_url


def fetch_latest_release(timeout: float = 10.0):
    response = requests.get(RELEASES_API, timeout=timeout)
    response.raise_for_status()
    return response.json()


def check_for_update(current_version: str, timeout: float = 10.0):
    """Возвращает (latest_version, download_url) или (None, None), если обновления нет."""
    release = fetch_latest_release(timeout=timeout)
    latest, url = pick_asset(release, win7=is_win7(), linux=sys.platform.startswith("linux"))
    if not latest or not url:
        return None, None
    if parse_version(latest) > parse_version(current_version):
        return latest, url
    return None, None


def _download(url: str, dest: str, log) -> None:
    with requests.get(url, stream=True, timeout=60) as response:
        response.raise_for_status()
        with open(dest, "wb") as fh:
            for chunk in response.iter_content(chunk_size=65536):
                if chunk:
                    fh.write(chunk)


def install_update(download_url: str, version: str, log) -> bool:
    """Скачивает и заменяет текущий файл. True — приложение должно сейчас закрыться."""
    if not is_frozen():
        log("Обновление {} доступно (в режиме .py автозамена отключена)".format(version), "#F39C12")
        return False

    if sys.platform.startswith("linux"):
        return _install_linux(download_url, version, log)
    return _install_windows(download_url, version, log)


def _install_windows(download_url: str, version: str, log) -> bool:
    current_exe = get_executable_path()
    temp_exe = current_exe + ".new"

    log("Скачивание обновления {}...".format(version), "#3498DB")
    _download(download_url, temp_exe, log)

    log("Установка и перезапуск...", "#2ECC71")
    time.sleep(0.5)

    exe_name = os.path.basename(current_exe)
    bat_path = os.path.join(tempfile.gettempdir(), "winload_updater_{}.bat".format(int(time.time())))
    bat_content = """@echo off
chcp 65001 > nul
set PYINSTALLER_RESET_ENVIRONMENT=1

rem Даем программе 2 секунды на штатное закрытие
ping 127.0.0.1 -n 3 > nul

rem Принудительно гасим все оставшиеся процессы приложения по имени
taskkill /f /im "{exe_name}" > nul 2>&1

set attempts=0
:loop_del
set /a attempts+=1
if %attempts% gtr 30 goto fail

del /f /q "{current_exe}" > nul 2>&1
if exist "{current_exe}" (
    ping 127.0.0.1 -n 2 > nul
    taskkill /f /im "{exe_name}" > nul 2>&1
    goto loop_del
)

rem Перемещаем скачанный файл на место удаленного старого
move /y "{temp_exe}" "{current_exe}" > nul 2>&1
if not exist "{current_exe}" goto fail

rem Запускаем обновленную версию
start "" "{current_exe}"
goto cleanup

:fail
del /f /q "{temp_exe}" > nul 2>&1

:cleanup
del /f /q "%~f0" > nul 2>&1
""".format(exe_name=exe_name, current_exe=current_exe, temp_exe=temp_exe)

    with open(bat_path, "w", encoding="utf-8") as fh:
        fh.write(bat_content)

    clean_env = os.environ.copy()
    for key in list(clean_env.keys()):
        if key.startswith(("_PYI", "_MEI")):
            clean_env.pop(key, None)
    clean_env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"

    subprocess.Popen(
        ["cmd.exe", "/c", bat_path],
        env=clean_env,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    return True


def _install_linux(download_url: str, version: str, log) -> bool:
    """Скачивает tar.gz, распаковывает рядом и подменяет папку установки через sh-скрипт."""
    current_exe = get_executable_path()
    install_dir = os.path.dirname(current_exe)
    parent = os.path.dirname(install_dir)
    staging = os.path.join(parent, ".winloadxray-update-{}".format(int(time.time())))
    os.makedirs(staging, exist_ok=True)
    archive = os.path.join(staging, "update.tar.gz")

    log("Скачивание обновления {}...".format(version), "#3498DB")
    _download(download_url, archive, log)

    extracted = os.path.join(staging, "new")
    os.makedirs(extracted, exist_ok=True)
    try:
        with tarfile.open(archive, "r:gz") as tar:
            tar.extractall(extracted)
    except Exception as exc:
        log("Не удалось распаковать обновление: {}".format(exc), "#E74C3C")
        shutil.rmtree(staging, ignore_errors=True)
        return False

    exe_name = os.path.basename(current_exe)
    new_root = extracted
    entries = [os.path.join(extracted, name) for name in os.listdir(extracted)]
    if len(entries) == 1 and os.path.isdir(entries[0]):
        new_root = entries[0]
    if not os.path.exists(os.path.join(new_root, exe_name)):
        log("В архиве обновления нет {}".format(exe_name), "#E74C3C")
        shutil.rmtree(staging, ignore_errors=True)
        return False

    script_path = os.path.join(staging, "apply.sh")
    script = """#!/bin/sh
PID="$1"; OLD="$2"; NEW="$3"; STAGING="$4"; EXE="$5"
while kill -0 "$PID" 2>/dev/null; do sleep 0.3; done
sleep 0.5
rm -rf "$OLD"
mv "$NEW" "$OLD" || exit 1
chmod +x "$OLD/$EXE"
rm -rf "$STAGING"
"$OLD/$EXE" >/dev/null 2>&1 &
"""
    with open(script_path, "w", encoding="utf-8") as fh:
        fh.write(script)
    os.chmod(script_path, 0o755)

    log("Установка и перезапуск...", "#2ECC71")
    subprocess.Popen(
        ["/bin/sh", script_path, str(os.getpid()), install_dir, new_root, staging, exe_name],
        start_new_session=True,
    )
    return True
