"""Контроллер приложения: состояние, профили, подписки, запуск ядра, пинги.

Не зависит от tkinter: GUI общается с ним через :class:`UiBridge` (набор колбэков)
и вызывает его методы. Благодаря этому логика тестируется без окна.
"""
from __future__ import annotations

import concurrent.futures
import json
import os
import threading
import time

from . import APP_NAME, APP_VERSION, AUTO_CONFIG_TAG, SOCKS_PORT
from .core import detect
from .core.builder import build_balancer, build_single_config
from .core.kinds import is_supported_link, sanitize_filename
from .core.links import parse_url
from .core.profiles import ProfileStore
from .core.subscription import (
    fetch_subscription,
    json_item_tag,
    parse_subscription_text,
    profile_title,
    update_interval_from_headers,
)
from .logs import get_logger
from .platform.net import real_proxy_ping, smart_ping

logger = get_logger()


class UiBridge:
    """Колбэки контроллера → GUI. Базовая реализация ничего не делает (для тестов/CLI)."""

    def log(self, text, color="#BDC3C7"):
        pass

    def call_in_main(self, fn):
        fn()

    def configs_cleared(self):
        pass

    def config_inserted(self, tag, config_type="XRAY", at_top=False):
        pass

    def config_removed(self, tag):
        pass

    def profile_changed(self, profile, profiles):
        pass

    def entry_changed(self, text):
        pass

    def selection_changed(self, tag):
        pass

    def running_changed(self, tag):
        pass

    def proxy_changed(self, enabled):
        pass

    def ping_updated(self, tag, text):
        pass

    def update_available(self, version, url):
        pass

    def request_quit(self):
        pass

    def get_entry(self):
        return ""


class AppController:
    def __init__(self, home, runner, proxy, autostart, ui=None, socks_port=SOCKS_PORT):
        self.home = home
        self.store = ProfileStore(home)
        self.runner = runner
        self.proxy = proxy
        self.autostart = autostart
        self.ui = ui or UiBridge()
        self.socks_port = socks_port

        self.profile = "Default"
        self.configs = {}
        self.urls = []
        self.active_tag = None
        self.selected_tag = None
        self.proxy_enabled = False
        self.auto_update_interval = 0
        self.last_update_timestamp = 0.0
        self.need_post_update_refresh = False
        self.xray_process = None

    # ------------------------------------------------------------------ запуск
    def initialize(self):
        self._load_initial_profile()
        self.ui.profile_changed(self.profile, self.store.get_profiles())
        self._load_configs()
        self._load_state(initial=True)

    def _load_initial_profile(self):
        settings_path = os.path.join(self.home, "settings.json")
        settings = self.store.load_settings() if os.path.exists(settings_path) else {}
        prof = settings.get("active_profile", "Default")
        if settings and settings.get("app_version") != APP_VERSION:
            self.need_post_update_refresh = True
        if not prof or not self.store.profile_exists(prof):
            prof = "Default"
        self.profile = prof
        self.store.setup_profile(prof)

    def _load_configs(self):
        self.configs = self.store.load_configs()
        self.ui.configs_cleared()
        for tag, config in self.configs.items():
            self.ui.config_inserted(tag, detect.config_type(config), at_top=(tag == AUTO_CONFIG_TAG))
        self.urls = self.store.load_links()
        self.ui.entry_changed(self.urls[0] if self.urls else "")

    def _load_state(self, initial=False):
        if not initial:
            self.active_tag = None
            self.selected_tag = None
            self.ui.selection_changed(None)
            self.ui.running_changed(None)
            self.ui.proxy_changed(self.proxy_enabled)

        state = self.store.load_state()
        if not state:
            return

        saved_active = state.get("active_tag")
        saved_selected = state.get("selected_tag") or saved_active
        saved_proxy = bool(state.get("proxy_enabled", False))
        self.auto_update_interval = state.get("update_interval", 0) or 0
        self.last_update_timestamp = state.get("last_update", 0) or 0

        if initial:
            if saved_proxy and not self.proxy_enabled:
                self.toggle_proxy()

            if saved_active and saved_active in self.configs:
                self.select(saved_active)
                if self.store.config_exists(saved_active):
                    proc, err = self.runner.start(self.store.config_path(saved_active))
                    if proc:
                        self.xray_process = proc
                        self.active_tag = saved_active
                        self.save_state()
                        self.ui.running_changed(saved_active)
                        self.ui.log("Конфиг '{}' запущен".format(saved_active), "#2ECC71")
                    else:
                        self.active_tag = None
                        self.save_state()
                        self.ui.running_changed(None)
                        self.ui.log("Xray не запустился: {}".format(str(err)[:100]), "#E74C3C")
            elif saved_selected and saved_selected in self.configs:
                self.select(saved_selected)
        else:
            tag = saved_selected if saved_selected in self.configs else None
            self.select(tag)

    # ------------------------------------------------------------------ служебное
    def is_running(self) -> bool:
        return self.runner.is_running(self.xray_process)

    def save_state(self):
        tag_to_save = self.active_tag if self.active_tag else self.selected_tag
        self.store.save_state(
            {
                "active_tag": self.active_tag,
                "selected_tag": tag_to_save,
                "proxy_enabled": self.proxy_enabled,
                "update_interval": self.auto_update_interval,
                "last_update": self.last_update_timestamp,
            }
        )

    def select(self, tag):
        if tag is not None and tag not in self.configs:
            tag = None
        self.selected_tag = tag
        self.ui.selection_changed(tag)

    # ------------------------------------------------------------------ прокси
    def toggle_proxy(self):
        try:
            if not self.proxy_enabled:
                self.proxy.enable()
                self.proxy_enabled = True
                self.ui.log("Системный прокси включен", "#2ECC71")
            else:
                self.proxy.disable()
                self.proxy_enabled = False
                self.ui.log("Системный прокси выключен")
            self.save_state()
            self.ui.proxy_changed(self.proxy_enabled)
        except Exception as exc:
            logger.exception("Не удалось переключить прокси")
            self.ui.log("Не удалось переключить прокси: {}".format(exc), "#E74C3C")

    def disable_proxy(self, is_quitting=False):
        try:
            self.proxy.disable()
        except Exception:
            pass
        if not is_quitting:
            self.proxy_enabled = False
            self.ui.proxy_changed(self.proxy_enabled)
            self.save_state()

    # ------------------------------------------------------------------ ядро
    def run_selected(self, tag=None):
        tag = tag if tag is not None else self.selected_tag
        if not tag:
            self.ui.log("Конфиг не выбран", "#F39C12")
            return

        if self.is_running():
            is_same = self.active_tag == tag
            self.stop_xray()
            if is_same:
                return

        config_path = self.store.config_path(tag)
        if not os.path.exists(config_path):
            self.ui.log("Файл конфига не найден", "#E74C3C")
            return

        proc, err = self.runner.start(config_path)
        if proc:
            self.xray_process = proc
            self.active_tag = tag
            self.save_state()
            self.ui.running_changed(tag)
            self.ui.log("Запущен конфиг: {}".format(tag), "#2ECC71")
        else:
            self.xray_process = None
            self.active_tag = None
            self.save_state()
            self.ui.running_changed(None)
            self.ui.log("Xray не запустился: {}".format(str(err)[:100]), "#E74C3C")

    def stop_xray(self, is_quitting=False):
        self.runner.stop(self.xray_process)
        self.xray_process = None
        if not is_quitting:
            self.active_tag = None
            self.save_state()
            self.ui.running_changed(None)
            self.ui.log("Конфиг остановлен")

    def quit(self):
        self.stop_xray(is_quitting=True)
        self.disable_proxy(is_quitting=True)

    # ------------------------------------------------------------------ конфиги
    def _store_and_show(self, tag, config):
        self.configs[tag] = config
        self.store.save_config(tag, config)
        self.ui.config_inserted(tag, detect.config_type(config))

    def _clear_configs(self):
        self.configs.clear()
        self.ui.configs_cleared()
        self.store.clear_configs()

    def delete_config(self, tag):
        if not tag or tag not in self.configs:
            return
        if self.active_tag == tag:
            self.stop_xray()
            self.disable_proxy()
        self.store.delete_config(tag)
        self.configs.pop(tag, None)
        self.ui.config_removed(tag)
        self.ui.log("Конфиг '{}' удален".format(tag), "#F39C12")

    def rebuild_balancer(self):
        """Пересобирает «Автоконфиг» из текущих нод. Возвращает (ok, info)."""
        entries = [(tag, cfg) for tag, cfg in self.configs.items() if tag != AUTO_CONFIG_TAG]
        config, info = build_balancer(entries, self.socks_port)
        if not config:
            return False, info
        self.configs[AUTO_CONFIG_TAG] = config
        self.store.save_config(AUTO_CONFIG_TAG, config)
        self.ui.config_inserted(AUTO_CONFIG_TAG, detect.config_type(config), at_top=True)
        return True, info

    def make_balancer(self):
        ok, info = self.rebuild_balancer()
        if ok:
            seconds = str(info.get("interval", "")).replace("s", "с")
            if info.get("g", 0) > 0:
                self.ui.log(
                    "⚡ Автоконфиг успешно создан/обновлен (Gemini -> G-ноды: {}, интервал: {})".format(
                        info["g"], seconds
                    ),
                    "#2ECC71",
                )
            else:
                self.ui.log(
                    "⚡ Автоконфиг успешно создан/обновлен (интервал: {})".format(seconds), "#2ECC71"
                )
        else:
            self.ui.log("Для балансировщика нужно минимум 2 сервера", "#F39C12")

    # ------------------------------------------------------------------ ввод ссылок
    def add_from_url(self, text=None, is_refresh=False):
        input_text = (self.ui.get_entry() if text is None else text).strip()
        if not input_text:
            self.ui.log("Поле ввода пусто", "#F39C12")
            return

        was_running = self.is_running()
        saved_tag = self.active_tag
        was_proxy = self.proxy_enabled
        had_balancer = self.store.config_exists(AUTO_CONFIG_TAG)

        if any(input_text.startswith(scheme) for scheme in ("vless://", "hy2://", "hysteria2://")):
            self.stop_xray()
            self.disable_proxy()
            lines = [line.strip() for line in input_text.splitlines() if is_supported_link(line)]
            added = 0
            for line in lines:
                try:
                    node = parse_url(line)
                    if not node:
                        continue
                    config = build_single_config(node, self.socks_port)
                    self._store_and_show(node.tag, config)
                    added += 1
                except Exception:
                    logger.exception("Не удалось добавить ссылку")

            balancer_rebuilt = False
            info = {"g": 0}
            if had_balancer and added > 1:
                balancer_rebuilt, info = self.rebuild_balancer()

            if added > 0 and not is_refresh:
                g_str = ", G-нод: {}".format(info.get("g", 0)) if info.get("g") else ""
                balancer_info = " + Автоконфиг пересобран{}".format(g_str) if balancer_rebuilt else ""
                self.ui.log("Добавлено конфигов в профиль: {}{}".format(added, balancer_info), "#2ECC71")
            return

        if input_text.startswith("http"):
            self._add_subscription(input_text, is_refresh, was_running, saved_tag, was_proxy)
            return

        if not is_refresh:
            self.ui.log("Неверный формат ссылки", "#E74C3C")

    def _add_subscription(self, url, is_refresh, was_running, saved_tag, was_proxy):
        try:
            if not is_refresh:
                self.ui.log("Загрузка подписки...")

            response = fetch_subscription(url)

            interval = update_interval_from_headers(response.headers)
            if interval:
                self.auto_update_interval = interval
            elif not is_refresh:
                self.auto_update_interval = 0
            self.last_update_timestamp = time.time()

            items = parse_subscription_text(response.text)
            if not items:
                self.save_state()
                if not is_refresh:
                    self.ui.log("Не удалось распарсить подписку", "#E74C3C")
                else:
                    self.ui.log("Сбой парсинга подписки", "#E74C3C")
                return

            if not is_refresh:
                prof_name = self._unique_profile_name(profile_title(response.headers, url), url)
                if prof_name != self.profile:
                    self.stop_xray()
                    self.disable_proxy()
                    self._enter_profile(prof_name)

            self.stop_xray()
            if not is_refresh:
                self.disable_proxy()

            had_balancer = self.store.config_exists(AUTO_CONFIG_TAG)
            self._clear_configs()
            self.urls = [url]
            self.store.save_links(self.urls)

            added = 0
            for item_type, item_data in items:
                try:
                    if item_type == "node":
                        config = build_single_config(item_data, self.socks_port)
                        self._store_and_show(item_data.tag, config)
                        added += 1
                    else:
                        tag = json_item_tag(item_data, "import_{}".format(added))
                        self._store_and_show(tag, item_data)
                        added += 1
                except Exception:
                    logger.exception("Не удалось сохранить элемент подписки")

            balancer_rebuilt = False
            info = {"g": 0}
            if had_balancer and added > 1:
                balancer_rebuilt, info = self.rebuild_balancer()

            self.save_state()

            if was_running:
                tag_to_run = None
                if saved_tag and saved_tag in self.configs:
                    tag_to_run = saved_tag
                elif AUTO_CONFIG_TAG in self.configs:
                    tag_to_run = AUTO_CONFIG_TAG
                elif self.configs:
                    tag_to_run = next(iter(self.configs))
                if tag_to_run:
                    self.select(tag_to_run)
                    self.run_selected(tag_to_run)
                elif was_proxy:
                    self.disable_proxy()

            interval_info = (
                ", автообновление: {}ч".format(self.auto_update_interval)
                if self.auto_update_interval > 0
                else ""
            )
            g_str = ", G-нод: {}".format(info.get("g", 0)) if info.get("g") else ""
            balancer_info = " + Автоконфиг пересобран{}".format(g_str) if balancer_rebuilt else ""
            self.ui.log(
                "Подписка обновлена ({} серверов{}{})".format(added, balancer_info, interval_info),
                "#2ECC71",
            )
        except Exception as exc:
            logger.exception("Ошибка загрузки подписки")
            self.last_update_timestamp = time.time()
            self.save_state()
            retry_text = (
                ", повтор через {}ч".format(self.auto_update_interval)
                if self.auto_update_interval > 0
                else ""
            )
            if is_refresh:
                self.ui.log("Сервер подписки недоступен{}".format(retry_text), "#F39C12")
            else:
                self.ui.log("Ошибка загрузки подписки: {}".format(exc), "#E74C3C")

    def _unique_profile_name(self, base_name, url):
        name = base_name or "Subscription"
        base = name
        counter = 2
        while True:
            prof_dir = os.path.join(self.store.profiles_dir, name)
            links_file = os.path.join(prof_dir, "links.json")
            if os.path.exists(prof_dir):
                try:
                    with open(links_file, "r", encoding="utf-8") as fh:
                        existing = json.load(fh)
                    if isinstance(existing, list) and existing and existing[0] == url:
                        break
                except Exception:
                    pass
                name = "{} ({})".format(base, counter)
                counter += 1
            else:
                break
        return sanitize_filename(name)

    # ------------------------------------------------------------------ подписка
    def update_subscription(self):
        if not self.urls:
            self.ui.log("Нет подписок для обновления в этом профиле", "#F39C12")
            return
        url = self.urls[0]
        self.ui.entry_changed(url)
        self.add_from_url(is_refresh=True)

    def check_auto_update(self):
        try:
            if self.auto_update_interval > 0 and self.urls:
                if time.time() - self.last_update_timestamp >= self.auto_update_interval * 3600:
                    self.ui.log(
                        "Автообновление подписки по расписанию ({}ч)...".format(self.auto_update_interval)
                    )
                    self.update_subscription()
        except Exception:
            logger.exception("Ошибка автообновления")

    def try_post_update_refresh(self):
        try:
            if self.proxy_enabled and not self.is_running():
                self.disable_proxy()

            if self.urls:
                self.ui.log("Обновление программы завершено — обновляем подписку...", "#3498DB")
                self.update_subscription()
            elif self.store.config_exists(AUTO_CONFIG_TAG):
                was_auto = self.is_running() and self.active_tag == AUTO_CONFIG_TAG
                if was_auto:
                    self.stop_xray()
                self.rebuild_balancer()
                if was_auto:
                    self.select(AUTO_CONFIG_TAG)
                    self.run_selected(AUTO_CONFIG_TAG)
                self.ui.log("Обновление программы завершено — Автоконфиг пересобран", "#2ECC71")
        except Exception:
            logger.exception("Ошибка обновления после апдейта")

    # ------------------------------------------------------------------ профили
    def _enter_profile(self, prof_name):
        self.profile = prof_name
        self.store.setup_profile(prof_name)
        self.ui.profile_changed(prof_name, self.store.get_profiles())

    def switch_profile(self, new_profile):
        if new_profile == self.profile:
            return
        self.stop_xray()
        self.disable_proxy()
        self._enter_profile(new_profile)
        self._load_configs()
        self._load_state(initial=False)
        self.ui.log("Профиль изменен: {}".format(new_profile))

    def add_profile(self, name):
        name = sanitize_filename((name or "").strip())
        if not name:
            return
        self.stop_xray()
        self.disable_proxy()
        self._enter_profile(name)
        self._load_configs()
        self._load_state(initial=False)
        self.ui.log("Создан профиль: {}".format(name), "#2ECC71")

    def delete_profile(self):
        if len(self.store.get_profiles()) <= 1:
            self.ui.log("Нельзя удалить единственный профиль", "#F39C12")
            return
        deleted_name = self.profile
        self.stop_xray()
        self.disable_proxy()
        self.store.delete_profile(deleted_name)

        profiles = self.store.get_profiles()
        if not profiles:
            profiles = ["Default"]
        new_prof = profiles[0]
        self.profile = new_prof
        self.store.setup_profile(new_prof)
        self.ui.profile_changed(new_prof, profiles)
        self._load_configs()
        self._load_state(initial=False)
        self.ui.log("Профиль '{}' удален".format(deleted_name), "#F39C12")

    # ------------------------------------------------------------------ пинг
    def ping_tag(self, tag):
        """(мс, статус). -2 — «Автоконфиг» не запущен (в списке будет прочерк)."""
        if self.is_running() and self.active_tag == tag:
            return real_proxy_ping("127.0.0.1", self.socks_port, timeout=4.0)
        if tag == AUTO_CONFIG_TAG:
            return -2, ""
        config = self.configs.get(tag)
        host, port, sni = detect.server_endpoint(config) if config else (None, None, None)
        if host and port:
            return smart_ping(host, port, sni, timeout=3.5)
        return -1, "No Host"

    def ping_all(self, tags=None):
        """Параллельный пинг всех нод. Возвращает (ms_by_tag, valid_count, nodes_to_count)."""
        tags = list(tags) if tags is not None else list(self.configs.keys())
        if not tags:
            return {}, 0, 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            results = list(executor.map(lambda t: (t, self.ping_tag(t)[0]), tags))
        ms_by_tag = dict(results)
        valid = sum(1 for ms in ms_by_tag.values() if ms >= 0)
        running_auto = self.is_running() and self.active_tag == AUTO_CONFIG_TAG
        nodes_to_count = [t for t in tags if not (t == AUTO_CONFIG_TAG and not running_auto)]
        return ms_by_tag, valid, len(nodes_to_count)

    def ping_one(self, tag):
        """Пинг одной ноды для контекстного меню: (текст, тип проверки, автоконфиг выключен?)."""
        running = self.is_running() and self.active_tag == tag
        if running:
            ms, status = real_proxy_ping("127.0.0.1", self.socks_port, timeout=4.0)
            return ("{} ms".format(ms) if ms >= 0 else status), "Туннель SOCKS5", False
        if tag == AUTO_CONFIG_TAG:
            return "—", "Автоконфиг", True
        config = self.configs.get(tag)
        host, port, sni = detect.server_endpoint(config) if config else (None, None, None)
        if host and port:
            ms, status = smart_ping(host, port, sni, timeout=3.5)
            return ("{} ms".format(ms) if ms >= 0 else status), (
                "TLS + HTTP Handshake" if sni else "TCP пинг"
            ), False
        return "No Host", "Ошибка", False

    # ------------------------------------------------------------------ автозапуск
    def autostart_enabled(self):
        from .paths import get_executable_path

        try:
            return self.autostart.is_enabled(APP_NAME, get_executable_path())
        except Exception:
            return False

    def set_autostart(self, enabled):
        from .paths import get_executable_path

        exe_path = get_executable_path()
        try:
            if enabled:
                self.autostart.enable(APP_NAME, exe_path)
                self.ui.log("Автозапуск включен", "#2ECC71")
            else:
                self.autostart.disable(APP_NAME, exe_path)
                self.ui.log("Автозапуск выключен")
        except Exception as exc:
            logger.exception("Ошибка автозапуска")
            self.ui.log("Ошибка автозапуска: {}".format(exc), "#E74C3C")

    # ------------------------------------------------------------------ обновление программы
    def check_for_update(self, manual=False):
        """Проверка новой версии на GitHub (вызывать из фонового потока).

        manual=True — пользователь нажал «Проверить обновления»: тогда сообщаем и о том,
        что обновлений нет (или что проверка не удалась), а не молчим.
        """
        from .platform.updater import check_for_update

        if manual:
            self.ui.log("Проверка обновлений...")
        try:
            version, url = check_for_update(APP_VERSION)
        except Exception as exc:
            logger.exception("Не удалось проверить обновления")
            if manual:
                self.ui.log("Не удалось проверить обновления: {}".format(exc), "#E74C3C")
            return

        if version and url:
            self.ui.log("Доступно обновление: {}".format(version), "#F39C12")
            self.ui.update_available(version, url)
        elif manual:
            self.ui.log("Установлена последняя версия ({})".format(APP_VERSION), "#2ECC71")

    def download_and_install_update(self, url, version, on_downloaded=None):
        """Скачивание и установка обновления (вызывать из фонового потока)."""
        from .platform.updater import install_update

        try:
            should_quit = install_update(url, version, self.ui.log)
            if should_quit:
                if on_downloaded:
                    on_downloaded()
                else:
                    self.ui.call_in_main(self.ui.request_quit)
        except Exception as exc:
            logger.exception("Ошибка обновления")
            self.ui.log("Ошибка обновления: {}".format(exc), "#E74C3C")

    # ------------------------------------------------------------------ для потоков
    def start_background(self, func, name="worker"):
        thread = threading.Thread(target=func, name=name, daemon=True)
        thread.start()
        return thread
