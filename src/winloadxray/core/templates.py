"""Общие куски Xray-конфига: DNS, входящие, правила роутинга, direct/block.

Раньше эти правила были скопированы в трёх местах (одиночный конфиг, мастер-конфиг
балансира и ещё раз внутри него). Теперь — один источник.
"""
from __future__ import annotations

DNS_SERVERS = [
    {
        "address": "https+local://77.88.8.8/dns-query",
        "domains": [
            "geosite:category-ru",
            "geosite:yandex",
            "geosite:vk",
            "domain:ru",
            "domain:su",
            "domain:xn--p1ai",
        ],
        "skipFallback": True,
    },
    "https://8.8.4.4/dns-query",
    "https://8.8.8.8/dns-query",
    "https://1.1.1.1/dns-query",
]

# Сайты, которые должны идти через прокси, даже если это .ru / СНГ
PROXY_EXCEPTION_DOMAINS = ["domain:habr.com", "domain:apkmirror.com"]

# Российские домены и сервисы — напрямую
DIRECT_DOMAINS = [
    "geosite:private",
    "domain:ifconfig.me",
    "domain:checkip.amazonaws.com",
    "domain:ipify.org",
    "domain:ru",
    "domain:su",
    "domain:xn--p1ai",
    "geosite:category-ip-geo-detect",
    "geosite:apple",
    "geosite:apple-pki",
    "geosite:yandex",
    "geosite:vk",
    "geosite:category-ru",
]

DIRECT_IPS = ["geoip:ru", "geoip:private"]

GEMINI_DOMAINS = [
    "geosite:google-gemini",
    "domain:gemini.google.com",
    "domain:generativeai.google",
    "domain:proactivebackend-pa.googleapis.com",
    "domain:alkalimakersuite-pa.clients6.google.com",
]


def log_section():
    return {"loglevel": "warning"}


def dns_section():
    return {
        "servers": [dict(s) if isinstance(s, dict) else s for s in DNS_SERVERS],
        "queryStrategy": "UseIPv4",
    }


def inbound_socks(port=2080):
    return {
        "tag": "socks-sb",
        "protocol": "socks",
        "listen": "127.0.0.1",
        "port": int(port),
        "settings": {"udp": True},
        "sniffing": {"enabled": True, "destOverride": ["http", "tls", "quic"]},
    }


def default_balancer_inbounds(port=2080):
    return [
        {
            "tag": "socks-in",
            "port": int(port),
            "listen": "127.0.0.1",
            "protocol": "mixed",
            "settings": {"udp": True, "auth": "noauth"},
        }
    ]


def direct_outbound():
    return {"protocol": "freedom", "tag": "direct"}


def block_outbound():
    return {
        "tag": "block",
        "protocol": "freedom",
        "settings": {"firewall": [{"action": "block"}]},
    }


def _common_rules():
    """Правила, одинаковые для одиночного конфига и балансира."""
    return [
        {"domain": ["domain:metrika.yandex.ru"], "outboundTag": "direct"},
        {"domain": ["geosite:category-ads-all"], "outboundTag": "block"},
        {"protocol": ["bittorrent"], "outboundTag": "direct"},
    ]


def _direct_rules():
    return [
        {"domain": list(DIRECT_DOMAINS), "outboundTag": "direct"},
        {"ip": list(DIRECT_IPS), "outboundTag": "direct"},
    ]


def single_routing_rules():
    """Правила для одиночного (не балансирующего) конфига."""
    rules = _common_rules()
    rules.append({"domain": list(PROXY_EXCEPTION_DOMAINS), "outboundTag": "proxy"})
    rules.extend(_direct_rules())
    return rules


def balancer_routing_rules(has_g_nodes=False):
    """Правила балансира. При наличии G-нод Gemini уходит в свой пул."""
    rules = _common_rules()
    if has_g_nodes:
        rules.append({"domain": list(GEMINI_DOMAINS), "balancerTag": "gemini-balancer"})
    rules.append({"domain": list(PROXY_EXCEPTION_DOMAINS), "balancerTag": "auto-balancer"})
    rules.extend(_direct_rules())
    rules.append({"network": "tcp,udp", "balancerTag": "auto-balancer"})
    return rules
