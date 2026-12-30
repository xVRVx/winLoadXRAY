#!/usr/bin/env python3
"""Скачивает релиз ядра Xray-core и раскладывает бинарник + geo-базы в vendor/xray/<target>/.

Использование:
    python scripts/fetch_core.py --target windows-64
    python scripts/fetch_core.py --target all --version v26.12.22
    python scripts/fetch_core.py --target linux-64 --out vendor/xray
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import stat
import sys
import urllib.request
import zipfile

RELEASES_API = "https://api.github.com/repos/XTLS/Xray-core/releases"

# target -> (имя zip-ассета в релизе, имя бинарника внутри архива)
TARGETS = {
    "windows-64": ("Xray-windows-64.zip", "xray.exe"),
    "win7-64": ("Xray-win7-64.zip", "xray.exe"),
    "linux-64": ("Xray-linux-64.zip", "xray"),
}
# runtime-файлы, которые кладём рядом с ядром
EXTRA_FILES = ("geoip.dat", "geosite.dat", "wintun.dll", "LICENSE")


def http_get(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "winLoadXRAY-build"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def get_release(version: str = None) -> dict:
    url = "{}/tags/{}".format(RELEASES_API, version) if version else RELEASES_API + "/latest"
    try:
        return json.loads(http_get(url).decode("utf-8"))
    except Exception:
        # для тега без отдельного релиза — ищем среди списка
        releases = json.loads(http_get(RELEASES_API, timeout=60).decode("utf-8"))
        for rel in releases:
            if rel.get("tag_name") == version:
                return rel
        raise


def find_asset(release: dict, name: str) -> str:
    for asset in release.get("assets", []):
        if asset.get("name") == name:
            return asset["browser_download_url"]
    raise RuntimeError("В релизе {} нет ассета {}".format(release.get("tag_name"), name))


def verify_sha256(data: bytes, asset_url: str) -> None:
    """Сверяет SHA2-256 с .dgst-файлом релиза (если он есть)."""
    try:
        dgst = http_get(asset_url + ".dgst", timeout=30).decode("utf-8", errors="ignore")
    except Exception:
        print("  .dgst недоступен — пропускаю проверку контрольной суммы")
        return
    expected = ""
    for line in dgst.splitlines():
        if line.startswith("SHA2-256="):
            expected = line.split("=", 1)[1].strip().lower()
            break
    if not expected:
        return
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise RuntimeError("SHA256 не совпал: {} != {}".format(actual, expected))
    print("  SHA256 OK")


def fetch_target(target: str, out_root: str, version: str = None) -> str:
    zip_name, binary_name = TARGETS[target]
    release = get_release(version)
    tag = release["tag_name"]
    url = find_asset(release, zip_name)

    print("[{}] Xray {} -> {}".format(target, tag, url))
    data = http_get(url, timeout=180)
    verify_sha256(data, url)

    dest = os.path.join(out_root, target)
    os.makedirs(dest, exist_ok=True)

    written = []
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        names = zf.namelist()
        for wanted in (binary_name,) + EXTRA_FILES:
            # в архиве файлы лежат в корне, но на всякий случай ищем по basename
            match = next((n for n in names if os.path.basename(n) == wanted), None)
            if not match:
                if wanted in ("wintun.dll", "LICENSE"):
                    continue
                raise RuntimeError("В архиве {} нет {}".format(zip_name, wanted))
            with zf.open(match) as src, open(os.path.join(dest, wanted), "wb") as dst:
                dst.write(src.read())
            written.append(wanted)

    binary_path = os.path.join(dest, binary_name)
    if not binary_name.endswith(".exe"):
        os.chmod(binary_path, os.stat(binary_path).st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)

    with open(os.path.join(dest, "VERSION"), "w", encoding="utf-8") as fh:
        fh.write(tag + "\n")

    print("  готово: {} ({})".format(dest, ", ".join(written)))
    return dest


def main(argv=None) -> int:
    # Windows-консоль (cp1251/cp1252) не умеет печатать кириллицу «готово» — переводим вывод в UTF-8
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    parser = argparse.ArgumentParser(description="Скачать ядро Xray-core в vendor/xray")
    parser.add_argument("--target", default="all", choices=["all"] + list(TARGETS.keys()))
    parser.add_argument("--version", default=None, help="тег релиза Xray, по умолчанию последний")
    parser.add_argument("--out", default="vendor/xray", help="куда раскладывать")
    args = parser.parse_args(argv)

    targets = list(TARGETS.keys()) if args.target == "all" else [args.target]
    for target in targets:
        fetch_target(target, args.out, args.version)
    return 0


if __name__ == "__main__":
    sys.exit(main())
