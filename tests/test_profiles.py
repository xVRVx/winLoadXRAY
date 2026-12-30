import base64
import json

from winloadxray import AUTO_CONFIG_TAG
from winloadxray.core.profiles import ProfileStore
from winloadxray.core.subscription import (
    json_item_tag,
    parse_subscription_text,
    profile_title,
    safe_b64decode,
    update_interval_from_headers,
)

VLESS = "vless://uuid1@one.example:443?type=raw&security=tls&sni=one.example#Node%201"
HY2 = "hy2://pw@two.example:443?sni=two.example#Node%202"


def test_base64_subscription():
    body = base64.b64encode(("ignored-prefix\n{}\n{}\n").format(VLESS, HY2).encode("utf-8")).decode()
    items = parse_subscription_text(body)
    assert [kind for kind, _ in items] == ["node", "node"]
    assert [item.tag for _, item in items] == ["Node 1", "Node 2"]


def test_base64_without_padding():
    raw = base64.b64encode(VLESS.encode()).decode().rstrip("=")
    assert VLESS in safe_b64decode(raw)
    assert len(parse_subscription_text(raw)) == 1


def test_json_subscription_skips_shadowsocks_and_html():
    configs = [
        {"remarks": "Good node", "outbounds": [{"protocol": "vless", "settings": {"vnext": []}}]},
        {"remarks": "SS skipped", "outbounds": [{"protocol": "shadowsocks", "settings": {}}]},
        {"remarks": "Direct SS", "protocol": "shadowsocks", "outbounds": []},
        {"tag": "Tagged node", "outbounds": [{"protocol": "trojan", "settings": {"servers": []}}]},
    ]
    html_wrapped = "<html><body>" + json.dumps(configs) + "</body></html>"
    items = parse_subscription_text(html_wrapped)
    assert [kind for kind, _ in items] == ["json", "json"]
    assert json_item_tag(items[0][1], "import_0") == "Good node"
    assert json_item_tag(items[1][1], "import_1") == "Tagged node"
    assert json_item_tag({}, "import_3") == "import_3"


def test_single_json_config_subscription():
    payload = json.dumps({"outbounds": [{"protocol": "vless", "settings": {}}]})
    items = parse_subscription_text(payload)
    assert len(items) == 1 and items[0][0] == "json"


def test_garbage_subscription():
    assert parse_subscription_text("not base64 and not json") == []
    assert parse_subscription_text("") == []


def test_headers_helpers():
    assert update_interval_from_headers({"profile-update-interval": "6"}) == 6
    assert update_interval_from_headers({"profile-update-interval": "12 hours"}) == 12
    assert update_interval_from_headers({}) == 0
    assert update_interval_from_headers(None) == 0

    assert profile_title({"profile-title": "SkyBridge KVN"}, "https://x/y") == "SkyBridge KVN"
    b64_title = "base64:" + base64.b64encode("Моя подписка".encode("utf-8")).decode()
    assert profile_title({"profile-title": b64_title}, "https://x/y") == "Моя подписка"
    assert profile_title({}, "https://subs.example.com/path?x=1") == "subs.example.com"
    assert profile_title({"profile-title": "a/b:c"}, "https://x") == "a_b_c"


def test_profile_store_roundtrip(tmp_path):
    store = ProfileStore(str(tmp_path))
    assert store.get_profiles() == ["Default"]
    store.setup_profile("Work")
    assert store.get_profiles() == ["Work"]
    assert store.load_settings()["active_profile"] == "Work"

    node_cfg = {"outbounds": [{"tag": "proxy", "protocol": "vless"}], "inbounds": [{"tag": "socks-sb"}]}
    store.save_config("🇩🇪 Германия-1 G", node_cfg)
    store.save_config(AUTO_CONFIG_TAG, {"routing": {"balancers": []}, "outbounds": []})
    store.save_links(["https://subs.example.com/1"])
    store.save_state({"active_tag": AUTO_CONFIG_TAG, "proxy_enabled": True})

    configs = store.load_configs()
    assert list(configs.keys())[0] == AUTO_CONFIG_TAG  # автоконфиг всегда первым
    assert "🇩🇪 Германия-1 G" in configs
    assert store.load_links() == ["https://subs.example.com/1"]
    assert store.load_state()["proxy_enabled"] is True

    assert store.config_exists("🇩🇪 Германия-1 G")
    store.delete_config("🇩🇪 Германия-1 G")
    assert not store.config_exists("🇩🇪 Германия-1 G")

    store.clear_configs()
    assert store.load_configs() == {}
    assert store.load_links() == ["https://subs.example.com/1"]  # links.json не тронут

    # профили изолированы
    store.setup_profile("Second")
    assert store.load_configs() == {}
    assert store.load_links() == []
    store.save_links(["https://subs.example.com/2"])
    store.setup_profile("Work")
    assert store.load_links() == ["https://subs.example.com/1"]

    store.delete_profile("Second")
    assert store.get_profiles() == ["Work"]


def test_profile_store_ignores_broken_files(tmp_path):
    store = ProfileStore(str(tmp_path))
    store.setup_profile("Default")
    with open(str(tmp_path / "profiles" / "Default" / "broken.json"), "w", encoding="utf-8") as fh:
        fh.write("{not json")
    assert store.load_configs() == {}
    assert store.load_state() == {}
    assert store.load_links() == []
