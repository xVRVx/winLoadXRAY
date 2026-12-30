import base64
import json
from types import SimpleNamespace

import pytest

from winloadxray import APP_VERSION, AUTO_CONFIG_TAG
from winloadxray.app import AppController, UiBridge

VLESS_1 = "vless://uuid1@one.example:443?type=raw&security=reality&pbk=K&sni=one.example&flow=xtls-rprx-vision#%F0%9F%87%A9%F0%9F%87%AA%20%D0%93%D0%B5%D1%80%D0%BC%D0%B0%D0%BD%D0%B8%D1%8F-1%20G"
VLESS_2 = "vless://uuid2@two.example:443?type=raw&security=tls&sni=two.example#%F0%9F%87%B3%F0%9F%87%B1%20%D0%9D%D0%B8%D0%B4%D0%B5%D1%80%D0%BB%D0%B0%D0%BD%D0%B4%D1%8B-1"
HY2_3 = "hy2://pw@three.example:8443/?sni=three.example#%F0%9F%87%AB%F0%9F%87%B7%20%D0%A4%D1%80%D0%B0%D0%BD%D1%86%D0%B8%D1%8F-1"


class FakeProc:
    def __init__(self):
        self.alive = True

    def poll(self):
        return None if self.alive else 0


class FakeRunner:
    def __init__(self):
        self.started = []
        self.stop_calls = 0
        self.fail = False

    def start(self, config_path):
        self.started.append(config_path)
        if self.fail:
            return None, "boom"
        return FakeProc(), None

    def stop(self, proc):
        self.stop_calls += 1
        if proc is not None:
            proc.alive = False

    @staticmethod
    def is_running(proc):
        return proc is not None and proc.alive


class FakeProxy:
    def __init__(self):
        self.enabled = False
        self.calls = []

    def enable(self):
        self.calls.append("enable")
        self.enabled = True

    def disable(self):
        self.calls.append("disable")
        self.enabled = False


class FakeAutostart:
    def __init__(self):
        self.enabled = False

    def is_enabled(self, app_name, exe_path):
        return self.enabled

    def enable(self, app_name, exe_path):
        self.enabled = True

    def disable(self, app_name, exe_path=""):
        self.enabled = False


class RecordingUi(UiBridge):
    def __init__(self):
        self.logs = []
        self.inserted = []
        self.removed = []
        self.cleared = 0
        self.profiles = None
        self.selection = "__unset__"
        self.running = "__unset__"
        self.proxy = "__unset__"
        self.entry = ""
        self.update_buttons = []

    def log(self, text, color="#BDC3C7"):
        self.logs.append((text, color))

    def configs_cleared(self):
        self.cleared += 1

    def config_inserted(self, tag, config_type="XRAY", at_top=False):
        self.inserted.append((tag, config_type, at_top))

    def config_removed(self, tag):
        self.removed.append(tag)

    def profile_changed(self, profile, profiles):
        self.profiles = (profile, list(profiles))

    def entry_changed(self, text):
        self.entry = text

    def selection_changed(self, tag):
        self.selection = tag

    def running_changed(self, tag):
        self.running = tag

    def proxy_changed(self, enabled):
        self.proxy = enabled

    def update_available(self, version, url):
        self.update_buttons.append((version, url))

    def get_entry(self):
        return self.entry


@pytest.fixture
def env(tmp_path):
    runner = FakeRunner()
    proxy = FakeProxy()
    autostart = FakeAutostart()
    ui = RecordingUi()
    controller = AppController(str(tmp_path), runner, proxy, autostart, ui=ui)
    return SimpleNamespace(controller=controller, runner=runner, proxy=proxy, autostart=autostart, ui=ui, home=tmp_path)


def sub_response(urls, headers=None):
    body = base64.b64encode("\n".join(urls).encode("utf-8")).decode()
    return SimpleNamespace(text=body, headers=headers or {})


def test_add_links_creates_configs(env):
    c = env.controller
    c.initialize()
    c.add_from_url(VLESS_1 + "\n" + VLESS_2)

    assert len(c.configs) == 2
    assert "🇩🇪 Германия-1 G" in c.configs
    assert "🇳🇱 Нидерланды-1" in c.configs
    assert c.store.config_exists("🇩🇪 Германия-1 G")
    saved = c.store.load_config("🇩🇪 Германия-1 G")
    assert saved["outbounds"][0]["protocol"] == "vless"
    assert any("Добавлено конфигов в профиль: 2" in text for text, _ in env.ui.logs)


def test_invalid_input_logs_error(env):
    c = env.controller
    c.initialize()
    c.add_from_url("не ссылка")
    assert env.ui.logs[-1] == ("Неверный формат ссылки", "#E74C3C")
    c.add_from_url("   ")
    assert env.ui.logs[-1] == ("Поле ввода пусто", "#F39C12")


def test_balancer_requires_two_nodes_and_g_marker(env):
    c = env.controller
    c.initialize()
    c.add_from_url(VLESS_1)
    c.make_balancer()
    assert AUTO_CONFIG_TAG not in c.configs
    assert env.ui.logs[-1] == ("Для балансировщика нужно минимум 2 сервера", "#F39C12")

    c.add_from_url(HY2_3)
    c.make_balancer()
    assert AUTO_CONFIG_TAG in c.configs
    balancer = c.configs[AUTO_CONFIG_TAG]
    tags = [o["tag"] for o in balancer["outbounds"]]
    assert "node-g-0" in tags and "node-m-0" in tags
    assert any("G-ноды: 1" in text for text, _ in env.ui.logs)
    assert env.ui.inserted[-1][0] == AUTO_CONFIG_TAG and env.ui.inserted[-1][2] is True
    assert env.ui.inserted[-1][1] == "БАЛАНСИР"


def test_adding_links_rebuilds_existing_balancer_only_for_two_plus(env):
    c = env.controller
    c.initialize()
    c.add_from_url(VLESS_1 + "\n" + VLESS_2)
    c.make_balancer()
    nodes_before = len(c.configs[AUTO_CONFIG_TAG]["outbounds"]) - 2

    # одна новая нода — балансир не пересобирается (как в старой версии)
    c.add_from_url(HY2_3)
    assert len(c.configs[AUTO_CONFIG_TAG]["outbounds"]) - 2 == nodes_before

    # две новые ноды — пересобирается
    extra = (
        "vless://uuid4@four.example:443?type=xhttp&security=tls&sni=four.example#Node%204\n"
        "vless://uuid5@five.example:443?type=raw&security=tls&sni=five.example#Node%205"
    )
    c.add_from_url(extra)
    assert len(c.configs[AUTO_CONFIG_TAG]["outbounds"]) - 2 == 5
    assert any("Автоконфиг пересобран" in text for text, _ in env.ui.logs)


def test_subscription_creates_profile_sets_interval_and_saves(env, monkeypatch):
    c = env.controller
    c.initialize()

    def fake_fetch(url, timeout=15):
        return sub_response(
            [VLESS_1, VLESS_2],
            headers={"profile-title": "SkyBridge KVN", "profile-update-interval": "6"},
        )

    monkeypatch.setattr("winloadxray.app.fetch_subscription", fake_fetch)
    c.add_from_url("https://subs.example.com/a")

    assert c.profile == "SkyBridge KVN"
    assert "SkyBridge KVN" in c.store.get_profiles()
    assert c.profile == "SkyBridge KVN"
    assert len(c.configs) == 2
    assert c.auto_update_interval == 6
    assert c.last_update_timestamp > 0
    assert c.store.load_links() == ["https://subs.example.com/a"]
    state = c.store.load_state()
    assert state["update_interval"] == 6
    assert any("Подписка обновлена (2 серверов, автообновление: 6ч)" in text for text, _ in env.ui.logs)

    # повторное добавление той же ссылки не создаёт новый профиль
    c.add_from_url("https://subs.example.com/a")
    assert c.profile == "SkyBridge KVN"

    # та же подписка под другим URL (другой аккаунт) → профиль с суффиксом
    c.add_from_url("https://subs.example.com/b")
    assert c.profile == "SkyBridge KVN (2)"


def test_subscription_refresh_keeps_running_config_and_proxy(env, monkeypatch):
    c = env.controller
    c.initialize()
    monkeypatch.setattr(
        "winloadxray.app.fetch_subscription",
        lambda url, timeout=15: sub_response([VLESS_1, VLESS_2], {"profile-update-interval": "6"}),
    )
    c.add_from_url("https://subs.example.com/a")
    assert len(c.configs) == 2 and c.auto_update_interval == 6

    c.select("🇩🇪 Германия-1 G")
    c.run_selected()
    c.toggle_proxy()
    started_before = len(env.runner.started)

    monkeypatch.setattr(
        "winloadxray.app.fetch_subscription",
        lambda url, timeout=15: sub_response([VLESS_1, VLESS_2, HY2_3], {"profile-update-interval": "6"}),
    )
    c.update_subscription()

    assert len(c.configs) == 3
    assert c.active_tag == "🇩🇪 Германия-1 G"
    assert c.is_running()
    assert len(env.runner.started) == started_before + 1
    assert c.proxy_enabled is True and env.proxy.enabled is True
    assert c.auto_update_interval == 6


def test_subscription_refresh_failure_keeps_configs(env, monkeypatch):
    c = env.controller
    c.initialize()
    c.urls = ["https://subs.example.com/a"]
    c.store.save_links(c.urls)
    c.add_from_url(VLESS_1)
    assert len(c.configs) == 1

    def boom(url, timeout=15):
        raise RuntimeError("network down")

    monkeypatch.setattr("winloadxray.app.fetch_subscription", boom)
    c.add_from_url("https://subs.example.com/a", is_refresh=True)
    assert len(c.configs) == 1
    assert any("Сервер подписки недоступен" in text for text, _ in env.ui.logs)

    c.add_from_url("https://subs.example.com/a", is_refresh=False)
    assert any("Ошибка загрузки подписки: network down" in text for text, _ in env.ui.logs)


def test_unparsable_subscription_logs(env, monkeypatch):
    c = env.controller
    c.initialize()
    monkeypatch.setattr(
        "winloadxray.app.fetch_subscription", lambda url, timeout=15: sub_response(["junk-not-link"])
    )
    c.add_from_url("https://subs.example.com/a")
    assert env.ui.logs[-1] == ("Не удалось распарсить подписку", "#E74C3C")


def test_parse_subscription_empty_body_responses(env, monkeypatch):
    c = env.controller
    c.initialize()
    monkeypatch.setattr(
        "winloadxray.app.fetch_subscription", lambda url, timeout=15: SimpleNamespace(text="garbage", headers={})
    )
    c.add_from_url("https://subs.example.com/a", is_refresh=True)
    assert env.ui.logs[-1] == ("Сбой парсинга подписки", "#E74C3C")


def test_run_stop_and_same_tag_toggle(env):
    c = env.controller
    c.initialize()
    c.add_from_url(VLESS_1)

    c.run_selected()
    assert env.ui.logs[-1] == ("Конфиг не выбран", "#F39C12")

    c.select("🇩🇪 Германия-1 G")
    c.run_selected()
    assert c.is_running() and c.active_tag == "🇩🇪 Германия-1 G"
    assert env.ui.running == "🇩🇪 Германия-1 G"
    assert c.store.load_state()["active_tag"] == "🇩🇪 Германия-1 G"

    # повторный запуск той же ноды переключателя останавливает
    c.run_selected()
    assert not c.is_running() and c.active_tag is None
    assert env.ui.running is None
    assert any(text == "Конфиг остановлен" for text, _ in env.ui.logs)


def test_run_failure_reports_error(env):
    c = env.controller
    c.initialize()
    c.add_from_url(VLESS_1)
    c.select("🇩🇪 Германия-1 G")
    env.runner.fail = True
    c.run_selected()
    assert c.active_tag is None and not c.is_running()
    assert env.ui.running is None
    assert env.ui.logs[-1] == ("Xray не запустился: boom", "#E74C3C")


def test_missing_config_file(env):
    c = env.controller
    c.initialize()
    c.configs["Ghost"] = {"outbounds": []}
    c.select("Ghost")
    c.run_selected()
    assert env.ui.logs[-1] == ("Файл конфига не найден", "#E74C3C")


def test_proxy_toggle_and_disable(env):
    c = env.controller
    c.initialize()
    c.toggle_proxy()
    assert c.proxy_enabled and env.proxy.enabled and env.ui.proxy is True
    assert c.store.load_state()["proxy_enabled"] is True

    c.toggle_proxy()
    assert not c.proxy_enabled and not env.proxy.enabled

    c.proxy_enabled = True
    c.disable_proxy()
    assert env.proxy.calls[-1] == "disable"
    assert c.proxy_enabled is False


def test_delete_active_config_stops_everything(env):
    c = env.controller
    c.initialize()
    c.add_from_url(VLESS_1 + "\n" + VLESS_2)
    c.select("🇩🇪 Германия-1 G")
    c.run_selected()
    c.toggle_proxy()

    c.delete_config("🇩🇪 Германия-1 G")
    assert not c.is_running()
    assert not env.proxy.enabled
    assert "🇩🇪 Германия-1 G" not in c.configs
    assert not c.store.config_exists("🇩🇪 Германия-1 G")
    assert env.ui.removed == ["🇩🇪 Германия-1 G"]


def test_profiles_switch_add_delete(env):
    c = env.controller
    c.initialize()
    c.add_profile("Work")
    assert c.profile == "Work"
    assert env.ui.profiles[0] == "Work"
    assert c.configs == {}

    c.add_from_url(VLESS_1)
    c.switch_profile("Default")
    assert c.profile == "Default"
    assert c.configs == {}

    c.switch_profile("Work")
    assert "🇩🇪 Германия-1 G" in c.configs

    c.delete_profile()
    assert c.profile == "Default"
    assert "Work" not in c.store.get_profiles()

    c.delete_profile()
    assert env.ui.logs[-1] == ("Нельзя удалить единственный профиль", "#F39C12")


def test_initialize_restores_saved_state(env):
    c = env.controller
    c.initialize()
    c.add_from_url(VLESS_1 + "\n" + VLESS_2)
    c.make_balancer()
    c.select(AUTO_CONFIG_TAG)
    c.run_selected()
    c.toggle_proxy()
    assert c.store.load_state()["active_tag"] == AUTO_CONFIG_TAG

    # новый экземпляр поверх того же каталога
    runner2 = FakeRunner()
    proxy2 = FakeProxy()
    ui2 = RecordingUi()
    again = AppController(str(env.home), runner2, proxy2, FakeAutostart(), ui=ui2)
    again.initialize()

    assert again.active_tag == AUTO_CONFIG_TAG
    assert again.is_running()
    assert runner2.started and runner2.started[0].endswith(AUTO_CONFIG_TAG + ".json")
    assert proxy2.enabled is True and again.proxy_enabled is True
    assert ui2.running == AUTO_CONFIG_TAG
    assert again.selected_tag == AUTO_CONFIG_TAG


def test_initialize_marks_post_update_refresh(env):
    c = env.controller
    c.initialize()
    c.store.setup_profile("Default")
    # settings.json с прошлой версией
    with open(str(env.home / "settings.json"), "w", encoding="utf-8") as fh:
        json.dump({"active_profile": "Default", "app_version": "v1.39-beta"}, fh)

    again = AppController(str(env.home), FakeRunner(), FakeProxy(), FakeAutostart())
    again.initialize()
    assert again.need_post_update_refresh is True


def test_post_update_refresh_updates_subscription(env, monkeypatch):
    c = env.controller
    c.initialize()
    c.urls = ["https://subs.example.com/a"]
    c.add_from_url(VLESS_1)
    monkeypatch.setattr(
        "winloadxray.app.fetch_subscription", lambda url, timeout=15: sub_response([VLESS_2, HY2_3])
    )
    c.try_post_update_refresh()
    assert set(c.configs.keys()) >= {"🇳🇱 Нидерланды-1", "🇫🇷 Франция-1"}
    assert any("Автоконфиг" not in text and "обновляем подписку" in text for text, _ in env.ui.logs)


def test_auto_update_interval_trigger(env, monkeypatch):
    c = env.controller
    c.initialize()
    c.urls = ["https://subs.example.com/a"]
    c.auto_update_interval = 1
    c.last_update_timestamp = 0  # очень давно

    called = []
    monkeypatch.setattr(c, "update_subscription", lambda: called.append(1))
    c.check_auto_update()
    assert called == [1]

    called.clear()
    c.last_update_timestamp = 9e18
    c.check_auto_update()
    assert called == []


def test_ping_all_counts(env, monkeypatch):
    c = env.controller
    c.initialize()
    c.add_from_url(VLESS_1 + "\n" + VLESS_2)
    c.make_balancer()

    def fake_smart(host, port, sni=None, timeout=3.5):
        return (45, "OK") if host == "one.example" else (-1, "Таймаут")

    monkeypatch.setattr("winloadxray.app.smart_ping", fake_smart)
    ms, valid, total = c.ping_all()
    assert ms["🇩🇪 Германия-1 G"] == 45
    assert ms["🇳🇱 Нидерланды-1"] == -1
    assert ms[AUTO_CONFIG_TAG] == -2  # выключенный автоконфиг — прочерк
    assert valid == 1
    assert total == 2  # автоконфиг не считается


def test_ping_one(env, monkeypatch):
    c = env.controller
    c.initialize()
    c.add_from_url(VLESS_1 + "\n" + VLESS_2)

    monkeypatch.setattr("winloadxray.app.smart_ping", lambda *a, **k: (33, "OK"))
    text, check, auto_off = c.ping_one("🇩🇪 Германия-1 G")
    assert (text, check, auto_off) == ("33 ms", "TLS + HTTP Handshake", False)

    text, check, auto_off = c.ping_one(AUTO_CONFIG_TAG)
    assert (text, check, auto_off) == ("—", "Автоконфиг", True)

    c.select("🇩🇪 Германия-1 G")
    c.run_selected()
    monkeypatch.setattr("winloadxray.app.real_proxy_ping", lambda *a, **k: (12, "OK"))
    text, check, auto_off = c.ping_one("🇩🇪 Германия-1 G")
    assert (text, check, auto_off) == ("12 ms", "Туннель SOCKS5", False)


def test_autostart_toggle(env):
    c = env.controller
    c.initialize()
    assert c.autostart_enabled() is False
    c.set_autostart(True)
    assert env.autostart.enabled is True and c.autostart_enabled() is True
    assert env.ui.logs[-1] == ("Автозапуск включен", "#2ECC71")
    c.set_autostart(False)
    assert env.autostart.enabled is False
    assert env.ui.logs[-1][0] == "Автозапуск выключен"


def test_quit_stops_xray_and_proxy(env):
    c = env.controller
    c.initialize()
    c.add_from_url(VLESS_1)
    c.select("🇩🇪 Германия-1 G")
    c.run_selected()
    c.toggle_proxy()
    c.quit()
    assert not c.is_running()
    assert not env.proxy.enabled


def test_update_check_manual_and_background(env, monkeypatch):
    c = env.controller
    c.initialize()

    def fake_check(version):
        return None, None

    monkeypatch.setattr("winloadxray.platform.updater.check_for_update", fake_check)

    # фоновая проверка без обновлений ничего не пишет в статус
    c.check_for_update()
    assert env.ui.logs == []

    # ручная проверка сообщает, что версия последняя
    c.check_for_update(manual=True)
    assert env.ui.logs[-2][0] == "Проверка обновлений..."
    assert env.ui.logs[-1] == ("Установлена последняя версия ({})".format(APP_VERSION), "#2ECC71")

    # ручная проверка нашла обновление
    monkeypatch.setattr(
        "winloadxray.platform.updater.check_for_update", lambda version: ("v9.9.9", "https://dl/app.exe")
    )
    c.check_for_update(manual=True)
    assert env.ui.update_buttons == [("v9.9.9", "https://dl/app.exe")]
    assert env.ui.logs[-1] == ("Доступно обновление: v9.9.9", "#F39C12")

    # ошибка сети при ручной проверке — видно в статусе
    def boom(version):
        raise RuntimeError("net down")

    monkeypatch.setattr("winloadxray.platform.updater.check_for_update", boom)
    c.check_for_update(manual=True)
    assert "Не удалось проверить обновления: net down" in env.ui.logs[-1][0]

    # фоновая ошибка не засоряет статус
    before = len(env.ui.logs)
    c.check_for_update()
    assert len(env.ui.logs) == before
