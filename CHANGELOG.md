# Changelog

## v2.0.2 — 2026-12-30

- Блокировка рекламы расширена: правило `geosite:category-ads` заменено на `geosite:category-ads-all` (и в одиночных конфигах, и в балансире — правило общее в `core/templates.py`).
- Иконки «Конфиги» и «Проверить обновления» прижаты к правому краю нижней строки.

## v2.0.1 — 2026-12-30

- Ctrl+V в поле ввода снова работает в любой раскладке (в русской это Ctrl+М): перехват по скан-коду клавиши + keysym (`ui/widgets.py::shortcut_for_event`), вставка сразу добавляет подписку/ссылку, как раньше.
- Иконка «Проверить обновления» рядом с GitHub: проверка релизов без перезапуска программы; пишет «Установлена последняя версия» или «Доступно обновление vX».
- Иконка «Открыть конфиги»: открывает папку активного профиля с `*.json`, `links.json`, `state.json`.
- Новые иконки `assets/folder.png`, `assets/refresh.png`; скриншот в README обновлён.

## v2.0.0 — 2026-12-30

Полная переработка архитектуры. Пользовательские данные (`%APPDATA%\winLoadXRAY`) и логика работы сохранены, профили 1.x подхватываются как есть.

### Архитектура

- Один модуль `core/links.py` — единый парсер ссылок `vless://` / `hy2://` (раньше разбор был в двух местах: `func/parsing.py` и `func/configXray.py`).
- Сборка outbound'ов — `core/outbound.py`, правила роутинга/DNS/входящих — `core/templates.py` (раньше правила были скопированы трижды).
- Вся логика состояния вынесена из GUI в `app.py` (`AppController`) и покрыта тестами; окно (`ui/window.py`) общается с ним через колбэки `UiBridge`.
- Платформенные вещи разведены: `platform/system_proxy.py` (реестр Windows / gsettings Linux), `platform/autostart.py` (Run / `.desktop`), `platform/updater.py`, `platform/ipc.py`, `platform/integration.py`.

### Linux

- Версия для Debian / Ubuntu / Mint с тем же GUI (customtkinter).
- Системный прокси через `gsettings`, автозапуск через `~/.config/autostart/winLoadXRAY.desktop`, ярлык в меню приложений и обработчик `winloadxray://` создаются автоматически при первом запуске.
- Данные — в `~/.config/winLoadXRAY`, запуск — портативная папка из `winLoadXRAY-linux-x64.tar.gz`, самообновление подменяет папку без пароля.

### Исправления

- Старый парсер терял параметры `host` (xhttp) и `pcs`/`vcn` (pinning сертификата) у vless-ссылок — теперь они попадают в конфиг.
- Ядро, упавшее при старте чуть позже 0.25 с (например, занятый порт 2080), теперь определяется как ошибка и показывается в строке статуса, а не «Запущен конфиг».
- `sanitize_outbound` в миграции больше не мутирует исходный объект.

### Аудит устаревания ядра

- `python -m winloadxray --audit-core` (и `--self-test`, `--strict-core`): прогоняет наши конфиги и «зонды» потенциально устаревших возможностей (blackhole, legacy mux, старые имена сетей, observatory/leastPing, domainMatcher, dns.queryStrategy) через `xray run -test` и печатает все предупреждения ядра о deprecated/removed.
- При сборке в CI выводит `::warning`-аннотации; `--strict-core` роняет сборку, если ядро ругается на то, что используется в наших конфигах.
- Функциональная проверка блокировки рекламы (`core/blockcheck.py`, `tests/test_blockcheck.py`, входит в `--self-test`): ядро поднимается на свободном порту, `doubleclick.net` обязан уйти в `block` и быть остановлен firewall-правилом (`freedom` + `firewall`), `example.com` — не в `block`. Тест `test_block_outbound_is_freedom_firewall_not_blackhole` следит, чтобы `blackhole` не вернулся в конфиги.

### Сборка и доставка

- `scripts/fetch_core.py` — скачивает последний Xray-core (`windows-64`, `win7-64`, `linux-64`) с проверкой SHA256.
- `scripts/build.py` — PyInstaller-сборка трёх целей.
- GitHub Actions: тесты → сборка Windows / Win7 (Python 3.8) / Linux → GitHub Release по тегу `v*`.
- `--self-test` — проверка сгенерированных конфигов через `xray run -test` (есть и у исходников, и у собранных файлов).
- `app.log` (ротация) для ошибок самой программы в дополнение к `xray.log`.
