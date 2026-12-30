"""Преобразование :class:`Node` в outbound ядра Xray и миграция старых конфигов.

Формат Xray 26.12+: у outbound'ов плоские ``settings`` (address/port/id на верхнем
уровне), нет ``mux`` и ``allowInsecure``, а ``blackhole`` заменён на ``freedom``
с правилом firewall. Всё это собрано в одном месте — ``sanitize_outbound``.
"""
from __future__ import annotations

import copy
import json
from typing import Any, Dict

from .models import Node


def _split_alpn(value):
    if not value:
        return []
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    return list(value)


def _mbps(value):
    text = str(value)
    return text if text.endswith("bps") else "{} mbps".format(text)


def build_outbound(node: Node) -> Dict[str, Any]:
    """Собирает proxy-outbound с тегом ``proxy`` из параметров ноды."""
    if node.is_hysteria:
        return _build_hysteria_outbound(node)
    return _build_vless_outbound(node)


def _build_hysteria_outbound(node: Node) -> Dict[str, Any]:
    auth = node.auth or node.uuid
    sni = node.sni or node.host or node.address
    fp = node.fp or "firefox"
    alpn = _split_alpn(node.alpn) or ["h3"]

    congestion = (node.congestion or "bbr").lower()
    quic_params = {"congestion": congestion}
    if congestion == "brutal":
        quic_params["brutalUp"] = _mbps(node.up or "100 mbps")
        quic_params["brutalDown"] = _mbps(node.down or "100 mbps")

    finalmask = {"quicParams": quic_params}
    if node.obfs:
        finalmask["udp"] = [{"type": node.obfs, "password": node.obfs_password or auth}]

    tls_settings = {"serverName": sni, "alpn": alpn, "fingerprint": fp}
    if node.pcs:
        tls_settings["pinnedPeerCertSha256"] = node.pcs
    if node.vcn:
        tls_settings["verifyPeerCertByName"] = node.vcn

    return {
        "tag": "proxy",
        "protocol": "hysteria",
        "settings": {
            "address": node.address,
            "port": int(node.port or 443),
            "version": 2,
        },
        "streamSettings": {
            "network": "hysteria",
            "security": "tls",
            "tlsSettings": tls_settings,
            "hysteriaSettings": {"version": 2, "auth": auth},
            "finalmask": finalmask,
        },
    }


def _build_vless_outbound(node: Node) -> Dict[str, Any]:
    raw_net = (node.network or "raw").lower()
    network = "xhttp" if raw_net in ("splithttp", "xhttp") else "raw"
    security = (node.security or "tls").lower()

    settings = {
        "address": node.address,
        "port": int(node.port or 443),
        "id": node.uuid,
        "encryption": node.encryption or "none",
    }
    if node.flow and network == "raw" and security in ("tls", "reality"):
        settings["flow"] = node.flow

    stream: Dict[str, Any] = {"network": network, "security": security}

    if security == "tls":
        sni = node.sni or node.host or node.address
        tls_settings: Dict[str, Any] = {
            "serverName": sni,
            "fingerprint": node.fp or "chrome",
        }
        alpn = _split_alpn(node.alpn)
        if alpn:
            tls_settings["alpn"] = alpn
        if node.pcs:
            tls_settings["pinnedPeerCertSha256"] = node.pcs
        if node.vcn:
            tls_settings["verifyPeerCertByName"] = node.vcn
        stream["tlsSettings"] = tls_settings

    elif security == "reality":
        pbk = node.pbk
        reality = {
            "show": False,
            "fingerprint": node.fp or "chrome",
            "serverName": node.sni or "",
            "publicKey": pbk,
            "password": pbk,
            "shortId": node.sid or "",
            "spiderX": node.spx or "/",
        }
        if node.pqv:
            reality["mldsa65Verify"] = node.pqv
        stream["realitySettings"] = reality

    if network == "xhttp":
        xhttp = {
            "host": node.host or "",
            "mode": node.mode or "auto",
            "path": node.path or "/",
            "scMaxConcurrentPosts": 10,
            "scMaxEachPostBytes": 1000000,
            "scMinPostsIntervalMs": 30,
        }
        extra = node.extra
        if extra:
            if isinstance(extra, dict):
                xhttp["extra"] = extra
            else:
                try:
                    xhttp["extra"] = json.loads(extra)
                except Exception:
                    pass
        stream["xhttpSettings"] = xhttp

    return {
        "tag": "proxy",
        "protocol": "vless",
        "settings": settings,
        "streamSettings": stream,
    }


def sanitize_outbound(outbound):
    """Приводит outbound к формату Xray 26.12+ (мутирует и возвращает тот же dict)."""
    if not isinstance(outbound, dict):
        return outbound

    outbound.pop("mux", None)
    stream = outbound.get("streamSettings")
    if isinstance(stream, dict):
        for tls_key in ("tlsSettings", "realitySettings"):
            if isinstance(stream.get(tls_key), dict):
                stream[tls_key].pop("allowInsecure", None)

    if str(outbound.get("protocol", "")).lower() == "blackhole":
        outbound["protocol"] = "freedom"
        outbound["settings"] = {"firewall": [{"action": "block"}]}
        return outbound

    settings = outbound.get("settings")
    if isinstance(settings, dict):
        # VLESS / VMess: vnext -> плоские settings
        vnext = settings.get("vnext")
        if isinstance(vnext, list) and vnext and isinstance(vnext[0], dict):
            vn = vnext[0]
            new_settings = {"address": vn.get("address"), "port": vn.get("port", 443)}
            users = vn.get("users")
            if isinstance(users, list) and users and isinstance(users[0], dict):
                for key, value in users[0].items():
                    if value is not None:
                        new_settings[key] = value
            for key, value in settings.items():
                if key != "vnext" and key not in new_settings:
                    new_settings[key] = value
            outbound["settings"] = new_settings

        # Trojan / Shadowsocks / SOCKS: servers -> плоские settings
        servers = settings.get("servers")
        if isinstance(servers, list) and servers and isinstance(servers[0], dict):
            srv = servers[0]
            new_settings = {k: v for k, v in srv.items() if v is not None}
            for key, value in settings.items():
                if key != "servers" and key not in new_settings:
                    new_settings[key] = value
            outbound["settings"] = new_settings

    return outbound


def sanitize_config(data):
    """Санитизирует outbounds конфига (мутирует и возвращает его же)."""
    outbounds = data.get("outbounds") if isinstance(data, dict) else None
    if isinstance(outbounds, list):
        for outbound in outbounds:
            sanitize_outbound(outbound)
    return data


def migrate_config_dict(data):
    """Возвращает (конфиг, изменён ли). Не мутирует исходный объект."""
    result = copy.deepcopy(data)
    before = json.dumps(result.get("outbounds"), sort_keys=True, ensure_ascii=False)
    sanitize_config(result)
    after = json.dumps(result.get("outbounds"), sort_keys=True, ensure_ascii=False)
    return result, before != after
