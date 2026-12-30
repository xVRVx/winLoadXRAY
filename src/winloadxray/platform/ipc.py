"""Второй экземпляр приложения: приём ссылок по winloadxray:// через локальный сокет."""
from __future__ import annotations

import os
import socket
import threading

from .. import URL_SCHEME

URL_PREFIX = URL_SCHEME + "://add/"


def get_url_from_args(argv):
    """Ссылка из аргументов командной строки (winloadxray://add/<url>)."""
    for arg in argv:
        if arg.lower().startswith(URL_PREFIX):
            return arg[len(URL_PREFIX):]
    return None


def send_to_existing(message: str, port: int) -> bool:
    """Отправляет сообщение уже запущенному экземпляру. True — он жив и принял."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(1)
            sock.connect(("127.0.0.1", port))
            sock.sendall(message.encode("utf-8"))
        return True
    except Exception:
        return False


class UrlServer:
    """Слушает 127.0.0.1:port и отдаёт полученные строки в callback (из фонового потока)."""

    def __init__(self, port: int, callback):
        self.port = int(port)
        self.callback = callback
        self._sock = None
        self._thread = None

    def start(self) -> bool:
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.bind(("127.0.0.1", self.port))
            sock.listen(5)
            self._sock = sock
        except Exception:
            return False

        self._thread = threading.Thread(target=self._serve, name="url-server", daemon=True)
        self._thread.start()
        return True

    def _serve(self) -> None:
        while True:
            try:
                conn, _addr = self._sock.accept()
            except Exception:
                return
            try:
                data = conn.recv(4096)
                message = data.decode("utf-8", errors="ignore").strip()
                if message:
                    self.callback(message)
            except Exception:
                pass
            finally:
                try:
                    conn.close()
                except Exception:
                    pass

    def stop(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None
