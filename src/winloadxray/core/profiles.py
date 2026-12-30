"""Хранилище профилей на диске.

Структура полностью совместима со старой версией приложения::

    <home>/settings.json                 {"active_profile": ..., "app_version": ...}
    <home>/xray.log                      вывод ядра xray
    <home>/app.log                       ошибки самой программы
    <home>/profiles/<профиль>/<tag>.json готовый Xray-конфиг ноды
    <home>/profiles/<профиль>/links.json [URL подписки]
    <home>/profiles/<профиль>/state.json {active_tag, selected_tag, proxy_enabled, ...}
"""
from __future__ import annotations

import json
import os
from typing import Dict, List

from .. import APP_NAME, APP_VERSION, AUTO_CONFIG_TAG
from .kinds import sanitize_filename

RESERVED_FILES = ("links.json", "state.json")
_AUTO_FILENAME = sanitize_filename(AUTO_CONFIG_TAG) + ".json"


class ProfileStore:
    def __init__(self, home: str):
        self.home = home
        self.profiles_dir = os.path.join(home, "profiles")
        os.makedirs(self.profiles_dir, exist_ok=True)
        self.active_profile = "Default"
        self.profile_dir = os.path.join(self.profiles_dir, "Default")

    # ------------------------------------------------------------------ профили
    def get_profiles(self) -> List[str]:
        try:
            names = [
                name
                for name in os.listdir(self.profiles_dir)
                if os.path.isdir(os.path.join(self.profiles_dir, name))
            ]
        except OSError:
            names = []
        return sorted(names) if names else ["Default"]

    def setup_profile(self, name: str) -> None:
        self.active_profile = name
        self.profile_dir = os.path.join(self.profiles_dir, name)
        os.makedirs(self.profile_dir, exist_ok=True)
        self.save_settings()

    def profile_exists(self, name: str) -> bool:
        return os.path.isdir(os.path.join(self.profiles_dir, name))

    # ---------------------------------------------------------------- настройки
    @property
    def _settings_path(self) -> str:
        return os.path.join(self.home, "settings.json")

    def load_settings(self) -> Dict:
        try:
            with open(self._settings_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def save_settings(self) -> None:
        self._write_json(
            self._settings_path, {"active_profile": self.active_profile, "app_version": APP_VERSION}
        )

    # ------------------------------------------------------------------ конфиги
    def config_path(self, tag: str) -> str:
        return os.path.join(self.profile_dir, sanitize_filename(tag) + ".json")

    def config_exists(self, tag: str) -> bool:
        return os.path.exists(self.config_path(tag))

    def save_config(self, tag: str, config: Dict) -> None:
        self._write_json(self.config_path(tag), config)

    def load_config(self, tag: str):
        path = self.config_path(tag)
        if not os.path.exists(path):
            return None
        try:
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            return None

    def load_configs(self) -> Dict[str, Dict]:
        """Все конфиги профиля; «Автоконфиг» всегда первый."""
        configs: Dict[str, Dict] = {}

        auto_path = self.config_path(AUTO_CONFIG_TAG)
        if os.path.exists(auto_path):
            try:
                with open(auto_path, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                configs[data.get("tag", AUTO_CONFIG_TAG)] = data
            except Exception:
                pass

        try:
            names = sorted(os.listdir(self.profile_dir))
        except OSError:
            names = []

        for filename in names:
            if not filename.endswith(".json"):
                continue
            if filename in RESERVED_FILES or filename == _AUTO_FILENAME:
                continue
            try:
                with open(os.path.join(self.profile_dir, filename), "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                tag = data.get("tag", os.path.splitext(filename)[0])
                configs[tag] = data
            except Exception:
                continue
        return configs

    def delete_config(self, tag: str) -> None:
        try:
            os.remove(self.config_path(tag))
        except OSError:
            pass

    def clear_configs(self) -> None:
        try:
            names = os.listdir(self.profile_dir)
        except OSError:
            return
        for filename in names:
            if filename.endswith(".json") and filename not in RESERVED_FILES:
                try:
                    os.remove(os.path.join(self.profile_dir, filename))
                except OSError:
                    pass

    def delete_profile(self, name: str) -> None:
        import shutil

        shutil.rmtree(os.path.join(self.profiles_dir, name), ignore_errors=True)

    # ------------------------------------------------------------------- ссылки
    @property
    def _links_path(self) -> str:
        return os.path.join(self.profile_dir, "links.json")

    def load_links(self) -> List[str]:
        try:
            with open(self._links_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def save_links(self, urls: List[str]) -> None:
        self._write_json(self._links_path, list(urls))

    # -------------------------------------------------------------- состояние UI
    @property
    def _state_path(self) -> str:
        return os.path.join(self.profile_dir, "state.json")

    def load_state(self) -> Dict:
        try:
            with open(self._state_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def save_state(self, state: Dict) -> None:
        self._write_json(self._state_path, state)

    # ------------------------------------------------------------------ служебное
    @staticmethod
    def _write_json(path: str, data) -> None:
        tmp = path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, ensure_ascii=False)
            os.replace(tmp, path)
        except Exception:
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except OSError:
                pass
            raise

    def __repr__(self) -> str:
        return "ProfileStore(home={!r}, active={!r})".format(self.home, self.active_profile)


__all__ = ["ProfileStore", "APP_NAME"]
