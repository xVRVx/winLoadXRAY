"""Сборка готовых конфигов Xray: одиночного и «Автоконфига»-балансира."""
from __future__ import annotations

import copy
from typing import Any, Dict, Iterable, Optional, Tuple

from . import templates
from .kinds import is_g_node
from .models import Node
from .outbound import build_outbound, sanitize_outbound

SKIP_BALANCER_PROTOCOLS = ("freedom", "blackhole", "dns", "")


def build_single_config(node: Node, socks_port: int = 2080) -> Dict[str, Any]:
    """Полный конфиг ядра для одной ноды (socks5 на 127.0.0.1:socks_port)."""
    return {
        "log": templates.log_section(),
        "dns": templates.dns_section(),
        "routing": {
            "domainMatcher": "hybrid",
            "domainStrategy": "IPIfNonMatch",
            "rules": templates.single_routing_rules(),
        },
        "inbounds": [templates.inbound_socks(socks_port)],
        "outbounds": [build_outbound(node), templates.direct_outbound(), templates.block_outbound()],
    }


def build_balancer(entries: Iterable[Tuple[str, Dict[str, Any]]], socks_port: int = 2080):
    """Собирает мастер-конфиг с leastPing-балансировкой.

    ``entries`` — пары (tag, готовый конфиг Xray). Возвращает ``(config, info)``;
    если нод меньше двух, ``config`` равен ``None``.
    """
    collected = []
    base_inbounds = None
    g_count = 0
    main_count = 0

    for tag, data in entries:
        if not isinstance(data, dict):
            continue
        outbounds = data.get("outbounds") or []
        if not outbounds:
            continue

        node_outbound = sanitize_outbound(copy.deepcopy(outbounds[0]))
        if str(node_outbound.get("protocol", "")).lower() in SKIP_BALANCER_PROTOCOLS:
            continue

        if not base_inbounds and data.get("inbounds"):
            base_inbounds = copy.deepcopy(data["inbounds"])

        if is_g_node(tag):
            node_outbound["tag"] = "node-g-{}".format(g_count)
            g_count += 1
        else:
            node_outbound["tag"] = "node-m-{}".format(main_count)
            main_count += 1

        collected.append(node_outbound)

    total = g_count + main_count
    info = {"g": g_count, "main": main_count, "total": total}
    if total < 2:
        return None, info

    if not base_inbounds:
        base_inbounds = templates.default_balancer_inbounds(socks_port)

    balancers = []
    if g_count > 0:
        balancers.append(
            {
                "tag": "gemini-balancer",
                "selector": ["node-g-"],
                "strategy": {"type": "leastPing"},
                "fallbackTag": "node-g-0",
            }
        )

    fallback_node = "node-g-0" if (main_count == 0 and g_count > 0) else "node-m-0"
    balancers.append(
        {
            "tag": "auto-balancer",
            "selector": ["node-"],
            "strategy": {"type": "leastPing"},
            "fallbackTag": fallback_node,
        }
    )

    interval = "120s" if g_count > 0 else "90s"
    probe_url = (
        "http://www.google.com/generate_204" if g_count > 0 else "http://cp.cloudflare.com/generate_204"
    )
    info["interval"] = interval
    info["probe_url"] = probe_url

    config = {
        "log": templates.log_section(),
        "dns": templates.dns_section(),
        "inbounds": base_inbounds,
        "observatory": {
            "subjectSelector": ["node-"],
            "probeURL": probe_url,
            "probeInterval": interval,
            "enableConcurrency": True,
        },
        "routing": {
            "domainMatcher": "hybrid",
            "domainStrategy": "IPOnDemand",
            "balancers": balancers,
            "rules": templates.balancer_routing_rules(has_g_nodes=g_count > 0),
        },
        "outbounds": collected + [templates.direct_outbound(), templates.block_outbound()],
    }
    return config, info
