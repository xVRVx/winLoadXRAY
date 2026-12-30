"""Аудит ядра: какие возможности Xray помечены как устаревшие или удалённые.

Вызывается при сборке (``--self-test`` и ``--audit-core``). Через ``xray run -test``
прогоняются:
  * наши сгенерированные конфиги — если ядро начнёт их ругать, значит мы используем
    то, что устаревает, и генератор (core/builder.py, core/outbound.py) надо обновить;
  * «зонды» — маленькие конфиги с потенциально устаревшими возможностями (blackhole,
    legacy mux, старые имена сетей). Ядро само печатает ``[Warning] ... deprecated``
    или ``... has been removed`` — мы просто собираем эти строки и показываем.

Так при обновлении ядра видно, что поменялось, до того как это сломает пользователей.
"""
from __future__ import annotations

import copy
import json
import os
import tempfile

WARNING_MARKERS = (
    "[warning]",
    "deprecated",
    "will be removed",
    "has been removed",
    "obsolete",
    "no longer supported",
    "is ignored",
)

REMOVED_MARKERS = ("has been removed", "no longer supported", "failed to start")


def analyze_output(output):
    """Строки вывода xray, в которых ядро сообщает об устаревшем/удалённом."""
    result = []
    for raw in (output or "").splitlines():
        line = raw.strip()
        low = line.lower()
        if any(marker in low for marker in WARNING_MARKERS):
            result.append(line)
    return result


def classify(lines, failed=False):
    """'ok' | 'warning' | 'removed' для одного прогона ядра."""
    if not lines:
        return "ok"
    low = " ".join(lines).lower()
    if failed or any(marker in low for marker in REMOVED_MARKERS):
        return "removed"
    return "warning"


def _base(proxy=None, block=None):
    if proxy is None:
        proxy = {
            "tag": "proxy",
            "protocol": "vless",
            "settings": {"address": "example.com", "port": 443, "id": "uuid", "encryption": "none"},
            "streamSettings": {"network": "raw", "security": "tls", "tlsSettings": {"serverName": "example.com"}},
        }
    if block is None:
        block = {"tag": "block", "protocol": "freedom", "settings": {"firewall": [{"action": "block"}]}}
    return {
        "log": {"loglevel": "warning"},
        "inbounds": [
            {
                "tag": "socks-sb",
                "protocol": "socks",
                "listen": "127.0.0.1",
                "port": 2099,
                "settings": {"udp": True},
                "sniffing": {"enabled": True, "destOverride": ["http", "tls", "quic"]},
            }
        ],
        "outbounds": [proxy, block, {"tag": "direct", "protocol": "freedom"}],
    }


def probe_configs():
    """Пары (название, конфиг) для проверки отдельных возможностей ядра."""
    probes = []

    cfg = _base(block={"tag": "block", "protocol": "blackhole", "settings": {"response": {"type": "http"}}})
    probes.append(("block: blackhole", cfg))

    cfg = _base()
    cfg["outbounds"][0]["mux"] = {"enabled": True}
    probes.append(("outbound: legacy mux", cfg))

    cfg = _base()
    cfg["outbounds"][0]["streamSettings"]["network"] = "tcp"
    probes.append(("сеть: tcp (старое имя raw)", cfg))

    cfg = _base()
    cfg["outbounds"][0]["streamSettings"]["network"] = "splithttp"
    cfg["outbounds"][0]["streamSettings"]["splithttpSettings"] = {"path": "/x", "host": "example.com"}
    probes.append(("сеть: splithttp (старое имя xhttp)", cfg))

    cfg = _base()
    cfg["routing"] = {
        "domainMatcher": "hybrid",
        "domainStrategy": "IPIfNonMatch",
        "rules": [{"domain": ["domain:ru"], "outboundTag": "direct"}],
    }
    probes.append(("routing: domainMatcher / domainStrategy", cfg))

    cfg = _base()
    cfg["dns"] = {"servers": ["https://8.8.8.8/dns-query"], "queryStrategy": "UseIPv4"}
    probes.append(("dns: queryStrategy", cfg))

    cfg = _base()
    cfg["observatory"] = {
        "subjectSelector": ["proxy"],
        "probeURL": "http://www.google.com/generate_204",
        "probeInterval": "120s",
    }
    cfg["routing"] = {
        "balancers": [{"tag": "b", "selector": ["proxy"], "strategy": {"type": "leastPing"}}],
        "rules": [{"network": "tcp,udp", "balancerTag": "b"}],
    }
    probes.append(("observatory + leastPing", cfg))

    return probes


def audit_core(runner, own_configs=None, own_config_labels=None):
    """Прогоняет зонды и наши конфиги через ядро. Возвращает отчёт-словарь."""
    report = {"probes": [], "own": [], "own_failed": []}
    own_configs = own_configs or {}
    with tempfile.TemporaryDirectory(prefix="wlx-core-audit-") as tmp:
        path = os.path.join(tmp, "probe.json")
        for name, cfg in probe_configs():
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(cfg, fh, ensure_ascii=False)
            ok, output = runner.validate(path)
            lines = analyze_output(output)
            severity = classify(lines, failed=not ok)
            report["probes"].append({"name": name, "severity": severity, "lines": lines})

        own_path = os.path.join(tmp, "own.json")
        for tag, cfg in own_configs.items():
            with open(own_path, "w", encoding="utf-8") as fh:
                json.dump(cfg, fh, ensure_ascii=False)
            ok, output = runner.validate(own_path)
            lines = analyze_output(output)
            if not ok:
                report["own_failed"].append(tag)
            if lines:
                report["own"].append(
                    {"name": (own_config_labels or {}).get(tag, tag), "severity": classify(lines, failed=not ok), "lines": lines}
                )
    return report


def has_used_warnings(report):
    """True, если ядро ругается на то, что есть в НАШИХ конфигах, либо они не прошли проверку."""
    return bool(report.get("own")) or bool(report.get("own_failed"))


def format_report(report, xray_version=""):
    lines = []
    title = "Аудит устаревших возможностей ядра Xray"
    if xray_version:
        title += " " + xray_version
    lines.append(title + ":")

    shown = 0
    for probe in report.get("probes", []):
        if probe["severity"] == "ok":
            continue
        shown += 1
        marker = "REMOVED" if probe["severity"] == "removed" else "WARN"
        for text in probe["lines"]:
            lines.append("  [{}] {}: {}".format(marker, probe["name"], text))
        if not probe["lines"]:
            lines.append("  [{}] {}: проверка не прошла".format(marker, probe["name"]))
    if not shown:
        lines.append("  Ядро не сообщает об устаревании известных ему возможностей.")

    if report.get("own"):
        lines.append("  !! Ядро предупреждает о НАШИХ конфигах — обновите генератор:")
        for entry in report["own"]:
            for text in entry["lines"]:
                lines.append("     - {}: {}".format(entry["name"], text))
    else:
        lines.append("  Наши конфиги: предупреждений об устаревании нет.")

    if report.get("own_failed"):
        lines.append("  !! Не прошли проверку ядром: {}".format(", ".join(report["own_failed"])))

    return "\n".join(lines)


def github_annotations(report):
    """Строки-аннотации для GitHub Actions (::warning::) — попадают в Summary запуска."""
    annotations = []
    for probe in report.get("probes", []):
        if probe["severity"] == "ok":
            continue
        text = probe["lines"][0] if probe["lines"] else "нет подробностей"
        annotations.append("::warning title=Xray-deprecation ({})::{}".format(probe["name"], text.replace("\n", " ")))
    for entry in report.get("own", []):
        text = entry["lines"][0] if entry["lines"] else "нет подробностей"
        annotations.append("::warning title=Xray-наши-конфиги ({})::{}".format(entry["name"], text.replace("\n", " ")))
    return annotations
