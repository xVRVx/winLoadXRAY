"""Определение человекочитаемого типа конфига для списка в интерфейсе."""
from __future__ import annotations

from typing import Any, Dict

from .models import Node


def _classify(proto: str, net: str, sec: str) -> str:
    proto = (proto or "").lower()
    net = (net or "").lower()
    sec = (sec or "").lower()

    if proto in ("hysteria", "hy2", "hysteria2"):
        return "hysteria2"
    if proto == "vless":
        if sec in ("reality", "tls"):
            if net in ("raw", "tcp", ""):
                return "vless {}".format(sec)
            return "vless {} {}".format(net, sec)
        return "vless {}".format(net)
    if proto == "trojan":
        return "trojan {}".format(sec) if sec else "trojan tls"
    if proto:
        return "{} {}".format(proto, sec) if sec in ("reality", "tls") else proto.upper()
    return "XRAY"


def config_type(data: Any) -> str:
    """Тип конфига: "vless reality", "vless xhttp tls", "hysteria2", "БАЛАНСИР"…"""
    try:
        if isinstance(data, Node):
            return _classify(data.protocol, data.network, data.security)

        if not isinstance(data, dict):
            return "XRAY"

        routing = data.get("routing")
        if isinstance(routing, dict) and "balancers" in routing:
            return "БАЛАНСИР"

        if "outbounds" not in data:
            # словарь параметров ноды (как раньше возвращал парсер ссылки)
            proto = data.get("protocol", "")
            net = data.get("network") or data.get("type") or "raw"
            sec = data.get("security", "")
            if not sec:
                if data.get("pbk") or data.get("publicKey") or data.get("realitySettings"):
                    sec = "reality"
                elif data.get("tls") or data.get("tlsSettings"):
                    sec = "tls"
            return _classify(proto, net, sec)

        outbounds = data.get("outbounds") or []
        if not outbounds or len(outbounds) > 4:
            return "XRAY"
        first = outbounds[0] if isinstance(outbounds[0], dict) else {}
        stream = first.get("streamSettings") if isinstance(first.get("streamSettings"), dict) else {}
        proto = first.get("protocol", "")
        net = stream.get("network", "raw")
        sec = stream.get("security", "")
        if not sec:
            if "realitySettings" in stream:
                sec = "reality"
            elif "tlsSettings" in stream:
                sec = "tls"
        return _classify(proto, net, sec)
    except Exception:
        return "XRAY"


def server_endpoint(data: Dict[str, Any]):
    """(address, port, sni) первого outbound'а конфига — для пинга."""
    try:
        if not isinstance(data, dict):
            return None, None, None
        outbounds = data.get("outbounds") or []
        if not outbounds:
            return None, None, None
        outbound = outbounds[0]
        settings = outbound.get("settings") or {}
        stream = outbound.get("streamSettings") or {}

        sni = None
        if isinstance(stream.get("realitySettings"), dict):
            sni = stream["realitySettings"].get("serverName")
        elif isinstance(stream.get("tlsSettings"), dict):
            sni = stream["tlsSettings"].get("serverName")

        address = None
        port = 443

        vnext = settings.get("vnext")
        if isinstance(vnext, list) and vnext:
            address = vnext[0].get("address")
            port = vnext[0].get("port", 443)
        else:
            servers = settings.get("servers")
            if isinstance(servers, list) and servers:
                address = servers[0].get("address")
                port = servers[0].get("port", 443)
            elif "address" in settings:
                address = settings.get("address")
                port = settings.get("port", 443)
            elif "address" in outbound:
                address = outbound.get("address")
                port = outbound.get("port", 443)

        return address, port, sni
    except Exception:
        return None, None, None
