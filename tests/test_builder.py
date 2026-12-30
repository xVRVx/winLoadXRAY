import json

from winloadxray.core.builder import build_balancer, build_single_config
from winloadxray.core.detect import config_type, server_endpoint
from winloadxray.core.links import parse_url
from winloadxray.core.templates import DIRECT_DOMAINS, PROXY_EXCEPTION_DOMAINS

VLESS_REALITY = (
    "vless://11111111-2222-3333-4444-555555555555@example.com:443"
    "?type=raw&security=reality&pbk=PUBKEY&fp=chrome&sni=www.example.com&sid=ab12"
    "&spx=%2F&flow=xtls-rprx-vision#Reality"
)
VLESS_TLS_VISION = (
    "vless://uuid-1@example.com:443?type=raw&security=tls&sni=example.com&fp=firefox"
    "&alpn=h2%2Chttp%2F1.1&flow=xtls-rprx-vision&pcs=abc&vcn=example.com#TLS%20Vision"
)
VLESS_XHTTP = (
    "vless://uuid-2@example.org:443?type=xhttp&security=tls&sni=example.org&fp=firefox"
    "&path=%2Fabc&host=cdn.example.org&mode=stream-up&extra=%7B%22sc%22%3A1%7D#XHTTP"
)
HY2 = (
    "hy2://secret@example.net:8443/?sni=example.net&obfs=salamander&obfs-password=pp"
    "&congestion=brutal&up=50&down=200#HY2"
)


def test_single_config_vless_reality_vision():
    node = parse_url(VLESS_REALITY)
    cfg = build_single_config(node, socks_port=2080)

    assert cfg["inbounds"][0]["tag"] == "socks-sb"
    assert cfg["inbounds"][0]["port"] == 2080
    assert cfg["inbounds"][0]["listen"] == "127.0.0.1"
    assert cfg["inbounds"][0]["protocol"] == "socks"
    assert cfg["routing"]["domainStrategy"] == "IPIfNonMatch"

    proxy = cfg["outbounds"][0]
    assert proxy["tag"] == "proxy"
    assert proxy["protocol"] == "vless"
    assert proxy["settings"] == {
        "address": "example.com",
        "port": 443,
        "id": "11111111-2222-3333-4444-555555555555",
        "encryption": "none",
        "flow": "xtls-rprx-vision",
    }
    stream = proxy["streamSettings"]
    assert stream["network"] == "raw"
    assert stream["security"] == "reality"
    reality = stream["realitySettings"]
    assert reality["publicKey"] == "PUBKEY"
    assert reality["password"] == "PUBKEY"
    assert reality["serverName"] == "www.example.com"
    assert reality["shortId"] == "ab12"
    assert reality["spiderX"] == "/"
    assert reality["fingerprint"] == "chrome"
    assert reality["show"] is False
    assert "mldsa65Verify" not in reality

    assert [o["tag"] for o in cfg["outbounds"][1:]] == ["direct", "block"]
    assert cfg["outbounds"][2]["protocol"] == "freedom"
    rules = cfg["routing"]["rules"]
    assert rules[0]["outboundTag"] == "direct" and "domain:metrika.yandex.ru" in rules[0]["domain"]
    assert rules[1]["outboundTag"] == "block"
    assert rules[2]["outboundTag"] == "direct" and rules[2]["protocol"] == ["bittorrent"]
    assert rules[3]["outboundTag"] == "proxy" and rules[3]["domain"] == PROXY_EXCEPTION_DOMAINS
    assert rules[4]["domain"] == DIRECT_DOMAINS and rules[4]["outboundTag"] == "direct"
    assert rules[5]["ip"] == ["geoip:ru", "geoip:private"]


def test_single_config_reality_mldsa_and_flow_dropped_for_xhttp():
    node = parse_url(
        "vless://uuid@h.example:443?type=raw&security=reality&pbk=K&sni=s.example&pqv=MLDSA&flow=xtls-rprx-vision#R"
    )
    cfg = build_single_config(node)
    assert cfg["outbounds"][0]["streamSettings"]["realitySettings"]["mldsa65Verify"] == "MLDSA"

    xhttp_node = parse_url(
        "vless://uuid@h.example:443?type=xhttp&security=reality&pbk=K&sni=s.example&flow=xtls-rprx-vision&path=/x#X"
    )
    xcfg = build_single_config(xhttp_node)
    assert xcfg["outbounds"][0]["streamSettings"]["network"] == "xhttp"
    assert "flow" not in xcfg["outbounds"][0]["settings"]


def test_single_config_vless_tls_vision():
    cfg = build_single_config(parse_url(VLESS_TLS_VISION))
    proxy = cfg["outbounds"][0]
    assert proxy["settings"]["flow"] == "xtls-rprx-vision"
    tls = proxy["streamSettings"]["tlsSettings"]
    assert tls["serverName"] == "example.com"
    assert tls["fingerprint"] == "firefox"
    assert tls["alpn"] == ["h2", "http/1.1"]
    assert tls["pinnedPeerCertSha256"] == "abc"
    assert tls["verifyPeerCertByName"] == "example.com"


def test_single_config_vless_xhttp_tls():
    cfg = build_single_config(parse_url(VLESS_XHTTP))
    proxy = cfg["outbounds"][0]
    stream = proxy["streamSettings"]
    assert stream["network"] == "xhttp"
    assert stream["security"] == "tls"
    xhttp = stream["xhttpSettings"]
    assert xhttp["host"] == "cdn.example.org"
    assert xhttp["path"] == "/abc"
    assert xhttp["mode"] == "stream-up"
    assert xhttp["scMaxConcurrentPosts"] == 10
    assert xhttp["scMaxEachPostBytes"] == 1000000
    assert xhttp["scMinPostsIntervalMs"] == 30
    assert xhttp["extra"] == {"sc": 1}
    assert "flow" not in proxy["settings"]


def test_single_config_hy2():
    cfg = build_single_config(parse_url(HY2))
    proxy = cfg["outbounds"][0]
    assert proxy["protocol"] == "hysteria"
    assert proxy["settings"] == {"address": "example.net", "port": 8443, "version": 2}
    stream = proxy["streamSettings"]
    assert stream["network"] == "hysteria"
    assert stream["security"] == "tls"
    assert stream["hysteriaSettings"] == {"version": 2, "auth": "secret"}
    tls = stream["tlsSettings"]
    assert tls["serverName"] == "example.net"
    assert tls["alpn"] == ["h3"]
    assert tls["fingerprint"] == "firefox"
    finalmask = stream["finalmask"]
    assert finalmask["quicParams"] == {"congestion": "brutal", "brutalUp": "50 mbps", "brutalDown": "200 mbps"}
    assert finalmask["udp"] == [{"type": "salamander", "password": "pp"}]


def test_hy2_defaults_bbr():
    cfg = build_single_config(parse_url("hy2://pw@h.example:443#H"))
    stream = cfg["outbounds"][0]["streamSettings"]
    assert stream["finalmask"]["quicParams"] == {"congestion": "bbr"}
    assert "udp" not in stream["finalmask"]
    assert stream["tlsSettings"]["alpn"] == ["h3"]


def test_block_outbound_is_freedom_firewall_not_blackhole():
    """Протокол blackhole в Xray устарел: блокировка должна быть freedom + firewall rule."""
    single_configs = [
        build_single_config(parse_url(VLESS_REALITY)),
        build_single_config(parse_url(VLESS_TLS_VISION)),
        build_single_config(parse_url(VLESS_XHTTP)),
        build_single_config(parse_url(HY2)),
    ]
    balancer, _ = build_balancer(
        [
            ("A", single_configs[0]),
            ("B", single_configs[1]),
            ("C", single_configs[2]),
            ("D", single_configs[3]),
        ]
    )

    for cfg in single_configs + [balancer]:
        assert "blackhole" not in json.dumps(cfg, ensure_ascii=False)
        block = [o for o in cfg["outbounds"] if o["tag"] == "block"]
        assert len(block) == 1
        assert block[0]["protocol"] == "freedom"
        assert block[0]["settings"] == {"firewall": [{"action": "block"}]}
        # правило блокировки рекламы ссылается на этот outbound
        assert any(r.get("outboundTag") == "block" for r in cfg["routing"]["rules"])


def test_balancer_g_pool_and_gemini_rule():
    entries = [
        ("🇩🇪 Германия-1 G", build_single_config(parse_url(VLESS_REALITY), 2080)),
        ("🇳🇱 Нидерланды-1", build_single_config(parse_url(VLESS_TLS_VISION), 2080)),
        ("🇫🇷 Франция-2 G", build_single_config(parse_url(HY2), 2080)),
    ]
    cfg, info = build_balancer(entries)

    assert cfg is not None
    assert info["g"] == 2 and info["main"] == 1 and info["total"] == 3
    assert info["interval"] == "120s"
    assert info["probe_url"] == "http://www.google.com/generate_204"

    tags = [o["tag"] for o in cfg["outbounds"]]
    assert tags == ["node-g-0", "node-m-0", "node-g-1", "direct", "block"]
    assert cfg["outbounds"][0]["protocol"] == "vless"
    assert cfg["outbounds"][2]["protocol"] == "hysteria"

    assert cfg["observatory"] == {
        "subjectSelector": ["node-"],
        "probeURL": "http://www.google.com/generate_204",
        "probeInterval": "120s",
        "enableConcurrency": True,
    }
    balancers = cfg["routing"]["balancers"]
    assert balancers[0] == {
        "tag": "gemini-balancer",
        "selector": ["node-g-"],
        "strategy": {"type": "leastPing"},
        "fallbackTag": "node-g-0",
    }
    assert balancers[1]["tag"] == "auto-balancer"
    assert balancers[1]["selector"] == ["node-"]
    assert balancers[1]["fallbackTag"] == "node-m-0"

    rules = cfg["routing"]["rules"]
    gemini_rules = [r for r in rules if r.get("balancerTag") == "gemini-balancer"]
    assert len(gemini_rules) == 1
    assert "geosite:google-gemini" in gemini_rules[0]["domain"]
    assert any(r.get("balancerTag") == "auto-balancer" and r.get("network") == "tcp,udp" for r in rules)
    assert cfg["routing"]["domainStrategy"] == "IPOnDemand"
    assert cfg["inbounds"][0]["tag"] == "socks-sb"
    assert cfg["dns"]["queryStrategy"] == "UseIPv4"


def test_balancer_without_g_nodes():
    entries = [
        ("A", build_single_config(parse_url(VLESS_REALITY))),
        ("B", build_single_config(parse_url(HY2))),
    ]
    cfg, info = build_balancer(entries)
    assert info["g"] == 0 and info["main"] == 2
    assert info["interval"] == "90s"
    assert info["probe_url"] == "http://cp.cloudflare.com/generate_204"
    assert [b["tag"] for b in cfg["routing"]["balancers"]] == ["auto-balancer"]
    assert not any(r.get("balancerTag") == "gemini-balancer" for r in cfg["routing"]["rules"])
    assert cfg["routing"]["balancers"][0]["fallbackTag"] == "node-m-0"


def test_balancer_all_g_nodes_fallback():
    entries = [
        ("X G", build_single_config(parse_url(VLESS_REALITY))),
        ("Y G", build_single_config(parse_url(HY2))),
    ]
    cfg, info = build_balancer(entries)
    assert info["g"] == 2 and info["main"] == 0
    auto = [b for b in cfg["routing"]["balancers"] if b["tag"] == "auto-balancer"][0]
    assert auto["fallbackTag"] == "node-g-0"


def test_balancer_needs_two_nodes_and_filters_utilities():
    one = build_single_config(parse_url(VLESS_REALITY))
    cfg, info = build_balancer([("Only", one)])
    assert cfg is None and info["total"] == 1

    direct_only = {"outbounds": [{"tag": "direct", "protocol": "freedom"}]}
    block_only = {"outbounds": [{"tag": "block", "protocol": "blackhole"}]}
    cfg, info = build_balancer([("D", direct_only), ("B", block_only), ("N", one)])
    assert info["total"] == 1 and cfg is None


def test_balancer_default_inbounds_and_tag_in_stdout():
    entries = [
        ("A", build_single_config(parse_url(VLESS_REALITY))),
        ("B", build_single_config(parse_url(HY2))),
    ]
    cfg, _ = build_balancer([("A", entries[0][1]), ("B", entries[1][1])], socks_port=2080)
    assert cfg["inbounds"][0]["port"] == 2080


def test_config_type():
    assert config_type(parse_url(VLESS_REALITY)) == "vless reality"
    assert config_type(parse_url(VLESS_TLS_VISION)) == "vless tls"
    assert config_type(parse_url(VLESS_XHTTP)) == "vless xhttp tls"
    assert config_type(parse_url(HY2)) == "hysteria2"
    assert config_type(build_single_config(parse_url(VLESS_REALITY))) == "vless reality"
    bal, _ = build_balancer(
        [("A", build_single_config(parse_url(VLESS_REALITY))), ("B", build_single_config(parse_url(HY2)))]
    )
    assert config_type(bal) == "БАЛАНСИР"
    assert config_type({"outbounds": [{"protocol": "vless", "streamSettings": {"network": "raw", "security": "none"}}]}) == "vless raw"
    assert config_type({"protocol": "vless", "network": "xhttp", "security": "tls"}) == "vless xhttp tls"
    assert config_type({}) == "XRAY"
    assert config_type("garbage") == "XRAY"


def test_server_endpoint():
    cfg = build_single_config(parse_url(VLESS_REALITY))
    assert server_endpoint(cfg) == ("example.com", 443, "www.example.com")
    hy = build_single_config(parse_url(HY2))
    assert server_endpoint(hy) == ("example.net", 8443, "example.net")
    legacy = {
        "outbounds": [
            {
                "protocol": "vless",
                "settings": {"vnext": [{"address": "1.2.3.4", "port": 8443, "users": [{"id": "u"}]}]},
                "streamSettings": {"tlsSettings": {"serverName": "sni.example"}},
            }
        ]
    }
    assert server_endpoint(legacy) == ("1.2.3.4", 8443, "sni.example")
    assert server_endpoint({}) == (None, None, None)
