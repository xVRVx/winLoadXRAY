"""winLoadXRAY — обёртка над ядром Xray-core для Windows и Linux.

Пакет разделён на слои:
  * ``winloadxray.core``     — чистая логика (без GUI и без платформенных API):
    разбор ссылок, генерация конфигов, балансир, подписки, профили, запуск ядра.
  * ``winloadxray.platform`` — платформенные вещи: системный прокси, автозапуск,
    обновление, IPC, сетевые проверки (ping).
  * ``winloadxray.app``      — контроллер приложения (состояние + действия).
  * ``winloadxray.ui``       — интерфейс на customtkinter.
"""

APP_NAME = "winLoadXRAY"
APP_VERSION = "v2.0.2"
GITHUB_REPO = "xVRVx/winLoadXRAY"
AUTO_CONFIG_TAG = "⚡ Автоконфиг"
IPC_PORT = 20810
SOCKS_PORT = 2080
URL_SCHEME = "winloadxray"

__all__ = [
    "APP_NAME",
    "APP_VERSION",
    "GITHUB_REPO",
    "AUTO_CONFIG_TAG",
    "IPC_PORT",
    "SOCKS_PORT",
    "URL_SCHEME",
]
