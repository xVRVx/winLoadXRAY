import json

from winloadxray.core.coreaudit import (
    analyze_output,
    audit_core,
    classify,
    format_report,
    github_annotations,
    has_used_warnings,
    probe_configs,
)

WARN_BLACKHOLE = (
    '2026/12/30 10:38:30.336506 [Warning] common/errors: This feature "blackhole" outbound is deprecated, '
    'will be removed soon and being migrated to "freedom" outbound with a blocking "firewall" rule.'
)
WARN_MUX = '2026/12/30 10:38:30.425851 [Warning] infra/conf: The legacy "mux" setting is ignored.'


class FakeRunner:
    def __init__(self, replies=None):
        self.replies = replies or []
        self.seen = []

    def validate(self, path):
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        self.seen.append(data)
        text = json.dumps(data)
        for marker, result in self.replies:
            if marker in text:
                return result
        return True, "Configuration OK."


def test_analyze_output_filters_only_deprecation_lines():
    text = "\n".join(
        [
            "Xray 26.12.22",
            "[Info] infra/conf/serial: Reading config",
            WARN_BLACKHOLE,
            "Configuration OK.",
            WARN_MUX,
            'Failed to start: ... common/errors: The feature "allowInsecure" has been removed',
        ]
    )
    lines = analyze_output(text)
    assert len(lines) == 3
    assert any("blackhole" in line for line in lines)
    assert any("mux" in line for line in lines)
    assert any("has been removed" in line for line in lines)
    assert analyze_output("") == []
    assert analyze_output("Configuration OK.") == []


def test_classify():
    assert classify([], failed=False) == "ok"
    assert classify([WARN_BLACKHOLE], failed=False) == "warning"
    assert classify([WARN_BLACKHOLE], failed=True) == "removed"
    assert classify(['The feature "allowInsecure" has been removed'], failed=False) == "removed"


def test_probe_configs_are_valid_dicts():
    probes = probe_configs()
    names = [name for name, _ in probes]
    assert any("blackhole" in name for name in names)
    assert any("mux" in name for name in names)
    for _name, cfg in probes:
        assert isinstance(cfg, dict) and "outbounds" in cfg and "inbounds" in cfg
    blackhole = [cfg for name, cfg in probes if "blackhole" in name][0]
    assert blackhole["outbounds"][1]["protocol"] == "blackhole"


def test_audit_core_reports_probes_and_own_configs():
    runner = FakeRunner(
        [
            ("blackhole", (True, WARN_BLACKHOLE)),
            ("mux", (True, WARN_MUX)),
        ]
    )
    own = {"Test Reality": {"outbounds": [{"protocol": "vless"}], "inbounds": []}}
    report = audit_core(runner, own)

    statuses = {p["name"]: p["severity"] for p in report["probes"]}
    assert statuses["block: blackhole"] == "warning"
    assert statuses["outbound: legacy mux"] == "warning"
    assert statuses["сеть: tcp (старое имя raw)"] == "ok"
    assert report["own"] == []
    assert report["own_failed"] == []
    assert has_used_warnings(report) is False
    # зонды + один наш конфиг прогонялись через ядро
    assert len(runner.seen) == len(probe_configs()) + 1


def test_audit_core_flags_our_configs():
    runner = FakeRunner(
        [
            ("sniffing", (True, '[Warning] infra/conf: "sniffing" is deprecated, use "routeOnly"')),
            ("blackhole", (True, WARN_BLACKHOLE)),
        ]
    )
    own = {"Node A": {"inbounds": [{"sniffing": {"enabled": True}}], "outbounds": []}}
    report = audit_core(runner, own)
    assert len(report["own"]) == 1
    assert report["own"][0]["name"] == "Node A"
    assert report["own"][0]["severity"] == "warning"
    assert has_used_warnings(report) is True


def test_audit_core_marks_failed_own_config():
    runner = FakeRunner([("bad", (False, 'Failed to start: The feature "bad" has been removed'))])
    own = {"Broken": {"bad": True}}
    report = audit_core(runner, own)
    assert report["own_failed"] == ["Broken"]
    assert report["own"][0]["severity"] == "removed"
    assert has_used_warnings(report) is True


def test_format_report_and_annotations():
    runner = FakeRunner([("blackhole", (True, WARN_BLACKHOLE))])
    report = audit_core(runner, {})
    text = format_report(report, "v26.12.22")
    assert "v26.12.22" in text
    assert "[WARN] block: blackhole" in text
    assert "Наши конфиги: предупреждений об устаревании нет." in text

    annotations = github_annotations(report)
    assert len(annotations) == 1
    assert annotations[0].startswith("::warning title=Xray-deprecation (block: blackhole)::")

    empty = format_report({"probes": [], "own": [], "own_failed": []})
    assert "не сообщает об устаревании" in empty
