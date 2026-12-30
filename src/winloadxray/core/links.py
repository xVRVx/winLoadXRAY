"""Единый парсер ссылок vless:// и hy2:///hysteria2://.

Это единственное место в проекте, где строка-ссылка превращается в параметры.
И генератор одиночного конфига, и балансир, и импорт подписки используют
только эту функцию.
"""
from __future__ import annotations

from typing import Dict, Optional
from urllib.parse import parse_qs, unquote, urlparse

from .kinds import is_supported_link, sanitize_filename
from .models import Node


def _params(parsed) -> Dict[str, str]:
    query = parse_qs(parsed.query, keep_blank_values=False)
    return {k.lower(): v[0] for k, v in query.items() if v}


def parse_url(url: str) -> Optional[Node]:
    """Разбирает vless://, hy2:// или hysteria2:// в :class:`Node` (или None)."""
    url = (url or "").strip()
    if not url:
        return None

    parsed = urlparse(url)
    scheme = parsed.scheme.lower()
    if scheme not in ("vless", "hy2", "hysteria2", "hysteria"):
        return None

    params = _params(parsed)
    host = parsed.hostname or ""
    port = parsed.port or 443
    fragment = unquote(parsed.fragment) if parsed.fragment else ""

    userinfo = unquote(parsed.username or "")
    if parsed.password:
        userinfo = "{}:{}".format(userinfo, unquote(parsed.password))

    if scheme == "vless":
        tag = sanitize_filename(fragment or "{}:{}".format(host, port))
        network = (params.get("type") or "raw").lower()
        # приоритет: sni явный, затем host
        sni = params.get("sni", "")
        return Node(
            protocol="vless",
            address=host,
            port=port,
            tag=tag,
            uuid=userinfo,
            network=network,
            security=(params.get("security") or "none").lower(),
            flow=params.get("flow", ""),
            encryption=params.get("encryption", ""),
            sni=sni,
            fp=params.get("fp", ""),
            pbk=params.get("pbk", ""),
            sid=params.get("sid", ""),
            spx=params.get("spx", ""),
            path=params.get("path", ""),
            mode=params.get("mode", ""),
            host=params.get("host", ""),
            alpn=params.get("alpn", ""),
            extra=params.get("extra", ""),
            pqv=params.get("pqv", ""),
            pcs=params.get("pcs", ""),
            vcn=params.get("vcn", ""),
            link=url,
            params=params,
        )

    # hysteria2 / hy2: логин — это пароль (auth), в том числе в виде user:pass
    tag = sanitize_filename(fragment or "Hy2_{}".format(host))
    return Node(
        protocol="hysteria",
        address=host,
        port=port,
        tag=tag,
        uuid=userinfo,
        auth=params.get("auth") or params.get("password") or userinfo,
        network="hysteria",
        security="tls",
        sni=params.get("sni", ""),
        fp=params.get("fp", ""),
        host=params.get("host", ""),
        alpn=params.get("alpn", ""),
        obfs=params.get("obfs") or params.get("obfs_type") or "",
        obfs_password=params.get("obfs-password") or params.get("obfs_password") or "",
        congestion=params.get("congestion", ""),
        up=params.get("up") or params.get("up_mbps") or "",
        down=params.get("down") or params.get("down_mbps") or "",
        pcs=params.get("pcs") or params.get("pinsha256") or "",
        vcn=params.get("vcn", ""),
        link=url,
        params=params,
    )


def parse_node_url(line: str) -> Optional[Node]:
    """Совместимое имя: разбирает строку, если это поддерживаемая ссылка."""
    line = (line or "").strip()
    if not is_supported_link(line):
        return None
    return parse_url(line)


def parse_links(text: str):
    """Возвращает список :class:`Node` из многострочного текста (пустые/мусор — мимо)."""
    nodes = []
    for raw_line in (text or "").splitlines():
        line = raw_line.strip()
        if not is_supported_link(line):
            continue
        node = parse_url(line)
        if node is not None:
            nodes.append(node)
    return nodes
