from winloadxray.core.outbound import migrate_config_dict, sanitize_config, sanitize_outbound


def test_sanitize_vnext_to_flat():
    outbound = {
        "tag": "proxy",
        "protocol": "vless",
        "mux": {"enabled": True},
        "settings": {
            "vnext": [
                {
                    "address": "1.2.3.4",
                    "port": 443,
                    "users": [{"id": "uuid", "encryption": "none", "flow": "xtls-rprx-vision"}],
                }
            ]
        },
        "streamSettings": {"tlsSettings": {"allowInsecure": True, "serverName": "sni.example"}},
    }
    result = sanitize_outbound(outbound)
    assert result is outbound
    assert "mux" not in result
    assert result["settings"] == {
        "address": "1.2.3.4",
        "port": 443,
        "id": "uuid",
        "encryption": "none",
        "flow": "xtls-rprx-vision",
    }
    assert "allowInsecure" not in result["streamSettings"]["tlsSettings"]
    assert result["streamSettings"]["tlsSettings"]["serverName"] == "sni.example"


def test_sanitize_servers_to_flat():
    outbound = {
        "protocol": "trojan",
        "settings": {"servers": [{"address": "t.example", "port": 8443, "password": "pw"}]},
    }
    sanitize_outbound(outbound)
    assert outbound["settings"] == {"address": "t.example", "port": 8443, "password": "pw"}


def test_blackhole_becomes_freedom_block():
    outbound = {"tag": "block", "protocol": "blackhole", "settings": {"response": {"type": "http"}}}
    sanitize_outbound(outbound)
    assert outbound["protocol"] == "freedom"
    assert outbound["settings"] == {"firewall": [{"action": "block"}]}


def test_migrate_config_dict_does_not_mutate_source():
    source = {
        "outbounds": [
            {
                "protocol": "vless",
                "settings": {"vnext": [{"address": "a.example", "port": 443, "users": [{"id": "u"}]}]},
            }
        ]
    }
    migrated, changed = migrate_config_dict(source)
    assert changed is True
    assert "vnext" in source["outbounds"][0]["settings"]  # исходник не тронут
    assert migrated["outbounds"][0]["settings"] == {"address": "a.example", "port": 443, "id": "u"}

    again, changed_again = migrate_config_dict(migrated)
    assert changed_again is False
    assert again == migrated


def test_sanitize_config_tolerates_garbage():
    assert sanitize_config({}) == {}
    assert sanitize_config({"outbounds": "nope"}) == {"outbounds": "nope"}
    assert sanitize_outbound("nope") == "nope"
