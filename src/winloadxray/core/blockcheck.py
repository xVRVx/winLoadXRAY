"""Функциональная проверка блокировки рекламы (замена устаревшего blackhole-outbound).

Блокировка в наших конфигах — это outbound ``freedom`` с правилом ``firewall: [{action: block}]``
(``blackhole`` в Xray помечен как deprecated). Когда правило срабатывает, ядро не закрывает
соединение, а «чернодырит» его (держит открытым и молча дропает), поэтому по сокету отличить
блокировку от недоступного сервера нельзя. Зато в логе ядра (уровень info) видно решение роутера:

    app/dispatcher: taking detour [block] for [tcp:doubleclick.net:80]
    proxy/freedom: target blocked by a firewall rule: tcp:doubleclick.net:80, blackholing connection ...

Поэтому проверяем по логу: рекламный домен (``geosite:category-ads-all``) должен уйти в ``block``
и быть остановлен firewall-правилом, а обычный домен — в другой outbound (не в ``block``).
"""
from __future__ import annotations

import copy
import os
import re
import socket
import tempfile
import time

BLOCKED_HOST = "doubleclick.net"  # входит в geosite:category-ads-all → должен блокироваться
CONTROL_HOST = "example.com"  # обычный домен → должен уйти НЕ в block


def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _socks_handshake(port, timeout=1.5):
    """Проверка, что SOCKS-вход ядра уже принимает соединения."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall(b"\x05\x01\x00")
            return sock.recv(2) == b"\x05\x00"
    except Exception:
        return False


def _wait_socks(port, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _socks_handshake(port):
            return True
        time.sleep(0.1)
    return False


def _socks_request(port, host, target_port=80, timeout=2.0):
    """Отправляет SOCKS5 CONNECT на host:target_port (после ответа ядро само решает маршрут)."""
    try:
        sock = socket.create_connection(("127.0.0.1", port), timeout=timeout)
    except Exception:
        return False
    try:
        sock.settimeout(timeout)
        sock.sendall(b"\x05\x01\x00")
        if sock.recv(2) != b"\x05\x00":
            return False
        name = host.encode("utf-8")
        sock.sendall(b"\x05\x01\x00\x03" + bytes([len(name)]) + name + int(target_port).to_bytes(2, "big"))
        sock.recv(10)
        try:
            sock.sendall(b"GET / HTTP/1.1\r\nHost: " + name + b"\r\nConnection: close\r\n\r\n")
        except Exception:
            pass
        time.sleep(0.05)
        return True
    except Exception:
        return False
    finally:
        try:
            sock.close()
        except Exception:
            pass


def _detour(log_text, host):
    match = re.search(r"taking detour \[(\w+)\] for \[tcp:{}:80\]".format(re.escape(host)), log_text)
    return match.group(1) if match else None


def check_block(runner, config, socks_port=None, blocked_host=BLOCKED_HOST, control_host=CONTROL_HOST):
    """Запускает ядро с нашим конфигом и проверяет маршрут рекламного/обычного доменов.

    Возвращает словарь ``{"ok", "blocked_detour", "blocked_firewall", "control_detour", "port", "error"}``.
    """
    result = {
        "ok": False,
        "blocked_detour": None,
        "blocked_firewall": False,
        "control_detour": None,
        "port": None,
        "error": None,
    }

    cfg = copy.deepcopy(config)
    port = socks_port or _free_port()
    inbounds = cfg.get("inbounds") or []
    if not inbounds:
        result["error"] = "в конфиге нет inbounds"
        return result
    inbounds[0]["port"] = port
    cfg.setdefault("log", {})["loglevel"] = "info"
    result["port"] = port

    with tempfile.TemporaryDirectory(prefix="wlx-blockcheck-") as tmp:
        path = os.path.join(tmp, "block_check.json")
        import json

        with open(path, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, ensure_ascii=False)

        proc, err = runner.start(path)
        if not proc:
            result["error"] = "ядро не запустилось: {}".format(err)
            return result
        try:
            if not _wait_socks(port):
                result["error"] = "SOCKS-вход не поднялся на порту {}".format(port)
                return result

            _socks_request(port, blocked_host)
            _socks_request(port, control_host)
            time.sleep(0.4)

            try:
                with open(runner.log_path, "r", encoding="utf-8", errors="ignore") as fh:
                    log_text = fh.read()
            except Exception as exc:
                result["error"] = "не удалось прочитать лог ядра: {}".format(exc)
                return result
        finally:
            runner.stop(proc)

        result["blocked_detour"] = _detour(log_text, blocked_host)
        result["blocked_firewall"] = bool(
            re.search(
                r"target blocked by a firewall rule: tcp:{}:80".format(re.escape(blocked_host)), log_text
            )
        )
        # Обычный домен не обязательно получает строку "taking detour" — если правило не
        # сработало, он уходит в outbound по умолчанию (proxy). Поэтому смотрим, что запрос
        # вообще дошёл до ядра и НЕ был направлен в block и не остановлен firewall-правилом.
        control_seen = (
            re.search(
                r"TCP Connect request to tcp:{}:80".format(re.escape(control_host)), log_text
            )
            is not None
        )
        control_blocked = bool(
            re.search(
                r"target blocked by a firewall rule: tcp:{}:80".format(re.escape(control_host)), log_text
            )
        )
        control_detour = _detour(log_text, control_host)
        if control_seen and not control_blocked and control_detour != "block":
            result["control_detour"] = control_detour or "default"
        else:
            result["control_detour"] = control_detour

        result["ok"] = (
            result["blocked_detour"] == "block"
            and result["blocked_firewall"]
            and not control_blocked
            and result["control_detour"] not in (None, "block")
        )
        return result


def format_block_report(result, blocked_host=BLOCKED_HOST, control_host=CONTROL_HOST):
    if result.get("ok"):
        return "Блокировка рекламы: OK ({} -> [block] + firewall; {} -> [{}])".format(
            blocked_host, control_host, result.get("control_detour")
        )
    return "Блокировка рекламы: FAIL ({} -> [{}], firewall={}; {} -> [{}]{} )".format(
        blocked_host,
        result.get("blocked_detour"),
        result.get("blocked_firewall"),
        control_host,
        result.get("control_detour"),
        "; ошибка: {}".format(result["error"]) if result.get("error") else "",
    )
