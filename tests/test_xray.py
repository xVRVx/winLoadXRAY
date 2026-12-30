import json

from winloadxray import paths
from winloadxray.core.xray import XrayRunner


def test_relative_xray_dir_becomes_absolute(tmp_path, monkeypatch):
    """Ядро запускается с cwd = свой каталог, поэтому пути должны быть абсолютными."""
    monkeypatch.chdir(tmp_path)
    runner = XrayRunner("vendor/xray/linux-64/xray", str(tmp_path / "xray.log"))
    assert runner.exe_path == str(tmp_path / "vendor" / "xray" / "linux-64" / "xray")
    assert runner.asset_dir == str(tmp_path / "vendor" / "xray" / "linux-64")

    monkeypatch.setenv("WINLOADXRAY_XRAY_DIR", "vendor/xray/windows-64")
    assert paths.xray_asset_dir() == str(tmp_path / "vendor" / "xray" / "windows-64")
    assert paths.xray_binary_path() == str(
        tmp_path / "vendor" / "xray" / "windows-64" / ("xray.exe" if __import__("os").name == "nt" else "xray")
    )


def make_runner(tmp_path, log_text=""):
    exe = tmp_path / ("xray.exe" if __import__("os").name == "nt" else "xray")
    log = tmp_path / "xray.log"
    if log_text is not None:
        log.write_text(log_text, encoding="utf-8")
    return XrayRunner(str(exe), str(log))


def test_missing_binary(tmp_path):
    runner = make_runner(tmp_path, None)
    assert runner.exists() is False
    proc, err = runner.start(str(tmp_path / "cfg.json"))
    assert proc is None and "не найден" in err
    ok, out = runner.validate(str(tmp_path / "cfg.json"))
    assert ok is False and "xray не найден" in out


def test_last_error_prefers_error_line(tmp_path):
    log = (
        "Xray 26.12.22\n"
        "[Info] reading config\n"
        "Failed to start: app/proxyman/inbound: failed to listen > listen tcp 127.0.0.1:2080: bind error\n"
        "[Warning] trailing line\n"
    )
    runner = make_runner(tmp_path, log)
    assert runner.log_has_failure() is True
    assert runner.last_error() == "listen tcp 127.0.0.1:2080: bind error"


def test_last_error_falls_back_to_last_line(tmp_path):
    runner = make_runner(tmp_path, "first\nsecond line\n\n")
    assert runner.log_has_failure() is False
    assert runner.last_error() == "second line"


def test_last_error_without_log(tmp_path):
    runner = make_runner(tmp_path, None)
    assert runner.log_has_failure() is False
    assert runner.last_error() == "Неизвестная ошибка (см. xray.log)"


def test_stop_handles_none_and_dead_process():
    XrayRunner.stop(None)

    class Dead:
        def poll(self):
            return 0

        def terminate(self):
            raise AssertionError("не должен вызываться")

    XrayRunner.stop(Dead())
    assert XrayRunner.is_running(None) is False
    assert XrayRunner.is_running(Dead()) is False


def test_migrate_config_file_rewrites_legacy(tmp_path):
    runner = make_runner(tmp_path, None)
    cfg_path = tmp_path / "node.json"
    cfg_path.write_text(
        json.dumps(
            {
                "outbounds": [
                    {
                        "tag": "proxy",
                        "protocol": "vless",
                        "mux": {"enabled": True},
                        "settings": {
                            "vnext": [
                                {"address": "a.example", "port": 443, "users": [{"id": "u", "encryption": "none"}]}
                            ]
                        },
                    },
                    {"tag": "block", "protocol": "blackhole"},
                ]
            }
        ),
        encoding="utf-8",
    )
    assert runner.migrate_config_file(str(cfg_path)) is True
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert data["outbounds"][0]["settings"] == {"address": "a.example", "port": 443, "id": "u", "encryption": "none"}
    assert "mux" not in data["outbounds"][0]
    assert data["outbounds"][1]["protocol"] == "freedom"
    assert runner.migrate_config_file(str(cfg_path)) is False
    # битый файл не роняет
    bad = tmp_path / "bad.json"
    bad.write_text("{oops", encoding="utf-8")
    assert runner.migrate_config_file(str(bad)) is False
