"""Запуск ядра Xray, миграция конфигов под формат 26.12+ и проверка конфигов."""
from __future__ import annotations

import json
import os
import subprocess
import time

from .outbound import migrate_config_dict

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


class XrayRunner:
    """Обёртка над процессом ядра. Один экземпляр на приложение."""

    def __init__(self, exe_path: str, log_path: str, startup_timeout: float = 0.8):
        self.exe_path = os.path.abspath(exe_path)
        self.asset_dir = os.path.dirname(self.exe_path)
        self.log_path = log_path
        self.startup_timeout = startup_timeout

    def exists(self) -> bool:
        return os.path.exists(self.exe_path)

    def _env(self):
        env = os.environ.copy()
        env["XRAY_LOCATION_ASSET"] = self.asset_dir
        return env

    def _log_text(self) -> str:
        try:
            with open(self.log_path, "r", encoding="utf-8", errors="ignore") as fh:
                return fh.read()
        except Exception:
            return ""

    def log_has_failure(self) -> bool:
        """В логе ядра есть признак того, что оно не смогло стартовать."""
        return "Failed to start" in self._log_text()

    def migrate_config_file(self, config_path: str) -> bool:
        """Переводит файл конфига на диске в формат Xray 26.12+ (если надо)."""
        try:
            with open(config_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            new_data, changed = migrate_config_dict(data)
            if changed:
                with open(config_path, "w", encoding="utf-8") as fh:
                    json.dump(new_data, fh, indent=2, ensure_ascii=False)
            return changed
        except Exception:
            return False

    def start(self, config_path: str):
        """Запускает ядро. Возвращает (process | None, текст ошибки | None)."""
        if not self.exists():
            return None, "Файл {} не найден".format(os.path.basename(self.exe_path))

        self.migrate_config_file(config_path)
        os.makedirs(os.path.dirname(self.log_path), exist_ok=True)
        try:
            log_fh = open(self.log_path, "w", encoding="utf-8", errors="ignore")
            try:
                proc = subprocess.Popen(
                    [self.exe_path, "run", "-c", config_path],
                    cwd=self.asset_dir,
                    env=self._env(),
                    stdout=log_fh,
                    stderr=subprocess.STDOUT,
                    creationflags=CREATE_NO_WINDOW,
                )
            finally:
                log_fh.close()

            # Ждём немного и смотрим, не упало ли ядро (ошибка bind занятого порта,
            # битый конфиг и т.п. видны либо в коде возврата, либо в xray.log).
            deadline = time.time() + self.startup_timeout
            while time.time() < deadline:
                time.sleep(0.05)
                if proc.poll() is not None:
                    return None, self.last_error()

            if self.log_has_failure():
                self.stop(proc, timeout=1.5)
                return None, self.last_error()

            return proc, None
        except Exception as exc:
            return None, str(exc)

    def last_error(self) -> str:
        """Последняя осмысленная строка ошибки из xray.log."""
        err_line = "Неизвестная ошибка (см. xray.log)"
        try:
            with open(self.log_path, "r", encoding="utf-8", errors="ignore") as fh:
                lines = [line.strip() for line in fh if line.strip()]
            for line in reversed(lines):
                if "Failed to start" in line or "common/errors" in line or "error" in line.lower():
                    err_line = line
                    break
            else:
                if lines:
                    err_line = lines[-1]
            if " > " in err_line:
                err_line = err_line.split(" > ")[-1].strip()
        except Exception:
            pass
        return err_line

    @staticmethod
    def is_running(proc) -> bool:
        return proc is not None and proc.poll() is None

    @staticmethod
    def stop(proc, timeout: float = 3.0) -> None:
        if proc is None:
            return
        if proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=timeout)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

    def validate(self, config_path: str):
        """Проверка конфига без запуска: ``xray run -test -c``. Возвращает (ok, вывод)."""
        if not self.exists():
            return False, "xray не найден: {}".format(self.exe_path)
        try:
            result = subprocess.run(
                [self.exe_path, "run", "-test", "-c", config_path],
                cwd=self.asset_dir,
                env=self._env(),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=60,
                creationflags=CREATE_NO_WINDOW,
            )
            output = result.stdout or b""
            if isinstance(output, bytes):
                output = output.decode("utf-8", errors="ignore")
            return result.returncode == 0, output.strip()
        except Exception as exc:
            return False, str(exc)
