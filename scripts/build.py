#!/usr/bin/env python3
"""Сборка через PyInstaller.

    python scripts/build.py --target windows-64   # dist/winLoadXRAY.exe (Win 10/11)
    python scripts/build.py --target win7-64      # dist/winLoadXRAY-win7.exe (Win 7)
    python scripts/build.py --target linux-64     # dist/winLoadXRAY-linux-x64.tar.gz (портативная папка)

Ядро и geo-базы берутся из vendor/xray/<target>/ (см. scripts/fetch_core.py).
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "vendor" / "xray"
ASSETS = ROOT / "src" / "winloadxray" / "assets"
LAUNCHER = ROOT / "scripts" / "launcher.py"
ICON = ASSETS / "icon.ico"

TARGETS = {
    "windows-64": {"exe_name": "winLoadXRAY", "xray_dir": "windows-64", "binary": "xray.exe"},
    "win7-64": {"exe_name": "winLoadXRAY-win7", "xray_dir": "win7-64", "binary": "xray.exe"},
    "linux-64": {"exe_name": "winLoadXRAY", "xray_dir": "linux-64", "binary": "xray"},
}


def _data_arg(src: Path, dest: str) -> str:
    # формат PyInstaller: SRC<разделитель>DEST, где разделитель зависит от ОС
    return "{}{}{}".format(src, os.pathsep, dest)


def check_inputs(target: str) -> None:
    cfg = TARGETS[target]
    xray_dir = VENDOR / cfg["xray_dir"]
    binary = xray_dir / cfg["binary"]
    missing = [str(p) for p in (binary, xray_dir / "geoip.dat", xray_dir / "geosite.dat", LAUNCHER, ICON) if not p.exists()]
    if missing:
        raise SystemExit("Не найдены файлы для сборки: {}\nСначала: python scripts/fetch_core.py --target {}".format(
            ", ".join(missing), cfg["xray_dir"]))


def pyinstaller_args(target: str) -> list:
    cfg = TARGETS[target]
    xray_dir = VENDOR / cfg["xray_dir"]
    args = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--name", cfg["exe_name"],
        "--paths", str(ROOT / "src"),
        "--add-binary", _data_arg(xray_dir / cfg["binary"], "xray"),
        "--add-data", _data_arg(xray_dir / "geoip.dat", "xray"),
        "--add-data", _data_arg(xray_dir / "geosite.dat", "xray"),
        "--add-data", _data_arg(xray_dir / "VERSION", "xray"),
        "--add-data", _data_arg(ASSETS, "assets"),
        # PIL.ImageTk (его использует customtkinter для картинок) подгружает модуль динамически,
        # PyInstaller его не видит — без этих hidden-import'ов Linux-сборка падает при старте
        "--hidden-import", "PIL._tkinter_finder",
        "--hidden-import", "PIL.ImageTk",
    ]
    if cfg["binary"] == "xray.exe":
        args += ["--onefile", "--windowed", "--icon", str(ICON)]
    else:
        args += ["--onedir"]
    args.append(str(LAUNCHER))
    return args


def build(target: str) -> None:
    check_inputs(target)
    cfg = TARGETS[target]
    print("=== Сборка {} ({}) ===".format(target, cfg["exe_name"]))
    subprocess.run(pyinstaller_args(target), cwd=str(ROOT), check=True)

    if target == "linux-64":
        folder = ROOT / "dist" / cfg["exe_name"]
        binary = folder / cfg["exe_name"]
        os.chmod(str(binary), 0o755)
        archive = ROOT / "dist" / "winLoadXRAY-linux-x64.tar.gz"
        with tarfile.open(str(archive), "w:gz") as tar:
            tar.add(str(folder), arcname="winLoadXRAY-linux-x64")
        print("Готово: {}".format(archive))
    else:
        print("Готово: {}".format(ROOT / "dist" / (cfg["exe_name"] + ".exe")))


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    parser = argparse.ArgumentParser(description="Сборка winLoadXRAY")
    parser.add_argument("--target", required=True, choices=list(TARGETS.keys()))
    args = parser.parse_args(argv)
    build(args.target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
