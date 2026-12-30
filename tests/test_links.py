import pytest

from winloadxray.core.kinds import is_g_node, is_supported_link, sanitize_filename, split_flag
from winloadxray.core.links import parse_links, parse_node_url, parse_url

VLESS_REALITY = (
    "vless://11111111-2222-3333-4444-555555555555@example.com:443"
    "?type=raw&security=reality&pbk=PUBKEY123&fp=chrome&sni=www.example.com&sid=ab12"
    "&spx=%2F&flow=xtls-rprx-vision#%F0%9F%87%A9%F0%9F%87%AA%20%D0%93%D0%B5%D1%80%D0%BC%D0%B0%D0%BD%D0%B8%D1%8F-3%20G"
)
VLESS_XHTTP = (
    "vless://11111111-2222-3333-4444-555555555555@example.org:443"
    "?type=xhttp&security=tls&sni=example.org&fp=firefox&path=%2Fabc&host=cdn.example.org"
    "&mode=auto&extra=%7B%22x%22%3A1%7D#XHTTP%20node"
)
HY2 = (
    "hy2://secret@example.net:8443/?sni=example.net&obfs=salamander&obfs-password=pp"
    "&congestion=brutal&up=50&down=200&alpn=h3#HY2%20node"
)
HYSTERIA2_ALIAS = "hysteria2://user:pass@example.net:443#Alias"


def test_parse_vless_reality_vision():
    node = parse_url(VLESS_REALITY)
    assert node.protocol == "vless"
    assert node.uuid == "11111111-2222-3333-4444-555555555555"
    assert node.address == "example.com"
    assert node.port == 443
    assert node.network == "raw"
    assert node.security == "reality"
    assert node.flow == "xtls-rprx-vision"
    assert node.pbk == "PUBKEY123"
    assert node.sid == "ab12"
    assert node.spx == "/"
    assert node.sni == "www.example.com"
    assert node.tag == "🇩🇪 Германия-3 G"
    assert is_g_node(node.tag)
    assert node.link == VLESS_REALITY


def test_parse_vless_xhttp_tls():
    node = parse_url(VLESS_XHTTP)
    assert node.network == "xhttp"
    assert node.security == "tls"
    assert node.path == "/abc"
    assert node.host == "cdn.example.org"
    assert node.mode == "auto"
    assert node.extra == '{"x":1}'
    assert node.fp == "firefox"
    assert node.tag == "XHTTP node"


def test_parse_hy2():
    node = parse_url(HY2)
    assert node.protocol == "hysteria"
    assert node.is_hysteria
    assert node.auth == "secret"
    assert node.uuid == "secret"
    assert node.port == 8443
    assert node.obfs == "salamander"
    assert node.obfs_password == "pp"
    assert node.congestion == "brutal"
    assert node.up == "50"
    assert node.down == "200"
    assert node.alpn == "h3"
    assert node.tag == "HY2 node"


def test_hysteria2_alias_userinfo():
    node = parse_url(HYSTERIA2_ALIAS)
    assert node.protocol == "hysteria"
    assert node.auth == "user:pass"
    assert node.tag == "Alias"


def test_tag_fallbacks_and_sanitize():
    node = parse_url("vless://u@1.2.3.4:8443?type=raw&security=none")
    assert node.tag == "1.2.3.4_8443"  # ":" заменяется при санитайзе, как в старой версии
    hy = parse_url("hy2://pw@host.tld")
    assert hy.tag == "Hy2_host.tld"
    bad = parse_url("vless://u@h:443?type=raw&security=none#a/b:c*?")
    assert bad.tag == "a_b_c__"


def test_parse_node_url_filters_schemes():
    assert parse_node_url("vmess://abc") is None
    assert parse_node_url("") is None
    assert parse_node_url("  ") is None
    assert parse_node_url(VLESS_REALITY).protocol == "vless"
    assert is_supported_link("hy2://x@y") is True
    assert is_supported_link("https://y") is False


def test_parse_links_multiline_ignores_garbage():
    text = "junk\n{vless}\n" + VLESS_REALITY + "\n" + "http://not-a-link\n" + HY2
    nodes = parse_links(text)
    assert [n.tag for n in nodes] == ["🇩🇪 Германия-3 G", "HY2 node"]


@pytest.mark.parametrize(
    "tag,expected",
    [
        ("🇩🇪 Германия-3 G", True),
        ("🇳🇱 Нидерланды-2 NoADS G", True),
        ("node-g", True),
        ("node_1G", True),
        ("G", True),
        ("Германия G2", False),
        ("gemini", False),
        ("Big", False),
        ("G-нода", False),
    ],
)
def test_is_g_node(tag, expected):
    assert is_g_node(tag) is expected


def test_split_flag():
    assert split_flag("🇩🇪 Германия-1") == ("🇩🇪", "Германия-1")
    assert split_flag("⚡ Автоконфиг") == ("⚡", "Автоконфиг")
    assert split_flag("Plain") == ("", "Plain")


def test_sanitize_filename():
    assert sanitize_filename('a<b>c:d"e/f\\g|h?i*j') == "a_b_c_d_e_f_g_h_i_j"
    assert sanitize_filename("  name  ") == "name"
    assert sanitize_filename("..") == "_"
