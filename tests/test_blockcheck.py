import os

import pytest

from winloadxray.core.blockcheck import (
    BLOCKED_HOST,
    CONTROL_HOST,
    _detour,
    check_block,
    format_block_report,
)
from winloadxray.core.builder import build_single_config
from winloadxray.core.links import parse_url
from winloadxray.core.xray import XrayRunner

SAMPLE = (
    "vless://11111111-2222-3333-4444-555555555555@example.com:443"
    "?type=raw&security=reality&pbk=abcdefghijklmnopqrstuvwxyz0123456789ABCDEFG&fp=chrome"
    "&sni=www.example.com&sid=ab12&spx=%2F&flow=xtls-rprx-vision#Test"
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _core_binary():
    """Путь к скачанному ядру для текущей ОС (vendor/xray/<target>/)."""
    if os.name == "nt":
        candidates = [os.path.join(ROOT, "vendor", "xray", "windows-64", "xray.exe")]
    else:
        candidates = [os.path.join(ROOT, "vendor", "xray", "linux-64", "xray")]
    xray_dir = os.environ.get("WINLOADXRAY_XRAY_DIR")
    if xray_dir:
        candidates.insert(0, os.path.join(xray_dir, "xray.exe" if os.name == "nt" else "xray"))
    for path in candidates:
        if os.path.exists(path) and os.access(path, os.X_OK):
            return path
    return None


def test_detour_parser():
    log = (
        "app/dispatcher: taking detour [block] for [tcp:doubleclick.net:80]\n"
        "app/dispatcher: taking detour [proxy] for [tcp:example.com:80]\n"
    )
    assert _detour(log, "doubleclick.net") == "block"
    assert _detour(log, "example.com") == "proxy"
    assert _detour(log, "absent.example") is None
    assert _detour("", "doubleclick.net") is None


def test_format_report():
    ok = {
        "ok": True,
        "blocked_detour": "block",
        "blocked_firewall": True,
        "control_detour": "proxy",
        "error": None,
    }
    text = format_block_report(ok)
    assert text.startswith("Блокировка рекламы: OK")
    assert BLOCKED_HOST in text and CONTROL_HOST in text

    bad = {
        "ok": False,
        "blocked_detour": None,
        "blocked_firewall": False,
        "control_detour": None,
        "error": "ядро не запустилось: boom",
    }
    text = format_block_report(bad)
    assert text.startswith("Блокировка рекламы: FAIL")
    assert "boom" in text


def test_check_block_without_inbounds_reports_error(tmp_path):
    runner = XrayRunner(str(tmp_path / "xray"), str(tmp_path / "xray.log"))
    result = check_block(runner, {"inbounds": [], "outbounds": []})
    assert result["ok"] is False
    assert "нет inbounds" in result["error"]


def test_check_block_missing_core_reports_error(tmp_path):
    runner = XrayRunner(str(tmp_path / "no-such-xray"), str(tmp_path / "xray.log"))
    cfg = build_single_config(parse_url(SAMPLE))
    result = check_block(runner, cfg)
    assert result["ok"] is False
    assert "не запустилось" in result["error"]


# ---------------------------------------------------------------------------
# Функциональный тест с настоящим ядром: реклама реально уходит в block.
# Запускается, только если ядро скачано (scripts/fetch_core.py) и исполняемо.
# ---------------------------------------------------------------------------


@pytest.mark.skipif(_core_binary() is None, reason="ядро Xray не скачано в vendor/xray (см. scripts/fetch_core.py)")
def test_block_really_blocks_ads_domain_with_real_core(tmp_path):
    runner = XrayRunner(_core_binary(), str(tmp_path / "xray.log"), startup_timeout=1.0)
    cfg = build_single_config(parse_url(SAMPLE))

    result = check_block(runner, cfg)

    assert result["error"] is None
    assert result["blocked_detour"] == "block", "рекламный домен должен уходить в outbound block"
    assert result["blocked_firewall"] is True, "должно сработать firewall-правило блокировки"
    assert result["control_detour"] not in (None, "block"), "обычный домен не должен блокироваться"
    assert result["ok"] is True
