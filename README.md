# winLoadXRAY

VPN-клиент (обёртка над ядром [Xray-core](https://github.com/XTLS/Xray-core)) для **Windows 7/10/11** и **Linux (Debian / Ubuntu / Mint)**.

Умеет: vless raw tls/reality (vision), vless xhttp tls, hysteria2, готовые JSON-конфиги, подписки (несколько профилей), автообновление подписки, «Автоконфиг»-балансир (`leastPing`, отдельный пул G-нод для Gemini), пинг нод, системный прокси, автозапуск, автообновление самой программы.

![Скриншот](screen.png)

## Возможности

- **Ссылки и подписки.** Вставляете `vless://…`, `hy2://…` или URL подписки (base64-список ссылок либо JSON-массив конфигов). Каждая подписка = отдельный профиль; профили переключаются в верхнем меню.
- **Автоконфиг (балансир).** Кнопка «Балансир» собирает все ноды профиля в один конфиг с `leastPing`-балансировкой. Ноды, название которых заканчивается на `G` (например `🇩🇪 Германия-3 G`), попадают в отдельный пул, и трафик Gemini идёт только через них. Сервисы РФ идут напрямую (`geoip:ru`, `geosite:category-ru`, …), реклама блокируется, торренты — мимо прокси.
- **Автообновление подписки.** Интервал берётся из заголовка `profile-update-interval` подписки (часы). Обновление идёт фоном раз в минуту проверяется, не пора ли; активный конфиг после обновления перезапускается сам.
- **Пинг.** Кнопка «Пинг» проверяет все ноды параллельно (TLS+HTTP рукопожатие, для активной ноды — реальный запрос через туннель SOCKS5). Правый клик по ноде — «Проверить пинг» / «Удалить конфиг».
- **Системный прокси.** Windows — реестр (`ProxyEnable/ProxyServer`), Linux — `gsettings` (GNOME/Cinnamon/MATE).
- **Автозапуск.** Windows — `HKCU\…\Run`, Linux — `~/.config/autostart/winLoadXRAY.desktop`.
- **Автообновление программы.** Проверка GitHub Releases раз в запуск; на Windows exe подменяется bat-скриптом, на Linux — распаковывается новый tar.gz и папка подменяется sh-скриптом.
- **Горячие клавиши.** Ctrl+V / Ctrl+C / Ctrl+X / Ctrl+A работают в любой раскладке (в русской Ctrl+V — это Ctrl+М); вставка в поле ввода сразу добавляет ссылку/подписку.
- **Быстрый доступ (иконки внизу окна):** папка — открыть каталог активного профиля с конфигами; круговая стрелка — проверить обновления программы, не перезапуская её.
- **Логи.** `xray.log` — вывод ядра (ошибки старта видны в строке статуса), `app.log` — ошибки самой программы (ротация 512 КБ × 2).

## Установка

### Windows 10/11

Скачайте `winLoadXRAY.exe` из [Releases](../../releases) и запустите.

### Windows 7

Скачайте `winLoadXRAY-win7.exe`. Он собран на Python 3.8 и с ядром `Xray-win7-64.zip`.

### Linux (Debian / Ubuntu / Mint)

```bash
mkdir -p ~/Apps && cd ~/Apps
tar -xzf winLoadXRAY-linux-x64.tar.gz        # появится папка winLoadXRAY-linux-x64
mv winLoadXRAY-linux-x64 winLoadXRAY
./winLoadXRAY/winLoadXRAY
```

При первом запуске программа сама создаёт ярлык в меню приложений (`~/.local/share/applications/winloadxray.desktop`) — дальше можно запускать из меню. Автозапуск включается галочкой в окне.

> Системный прокси на Linux работает через `gsettings` (GNOME, Cinnamon, MATE и производные). Если в системе нет `gsettings`, кнопка прокси сообщит об ошибке в строке статуса — при этом SOCKS5 на `127.0.0.1:2080` всё равно работает, и прокси можно прописать вручную в браузере.

## Где лежат данные

| | Windows | Linux |
|---|---|---|
| Каталог данных | `%APPDATA%\winLoadXRAY` | `~/.config/winLoadXRAY` |
| Профили | `profiles\<имя>\<тег>.json` | `profiles/<имя>/<тег>.json` |
| Подписка профиля | `profiles\<имя>\links.json` | `profiles/<имя>/links.json` |
| Состояние | `profiles\<имя>\state.json` | `profiles/<имя>/state.json` |
| Логи | `xray.log`, `app.log` | `xray.log`, `app.log` |

Формат полностью совместим с версией 1.x: профили и настройки переносятся как есть. Каталог данных можно переопределить флагом `--config-dir` или переменной `WINLOADXRAY_HOME`.

## Архитектура

```
src/winloadxray/
  __init__.py            константы: имя, версия, тег автоконфига, порты
  paths.py               пути к ресурсам и каталогу данных
  logs.py                настройка app.log
  app.py                 AppController — вся логика состояния (без tkinter)
                         UiBridge — колбэки контроллер → GUI
  main.py                аргументы, «один экземпляр», --self-test, запуск окна
  core/
    kinds.py             sanitize_filename, split_flag, is_g_node
    models.py            Node — единое представление ноды
    links.py             ЕДИНЫЙ парсер vless:// / hy2:// → Node
    outbound.py          Node → outbound Xray; sanitize/миграция JSON под Xray 26.12+
    templates.py         DNS, входящие, правила роутинга (один источник правил РФ)
    builder.py           build_single_config(), build_balancer()
    detect.py            тип конфига для UI, адрес/SNI для пинга
    subscription.py      загрузка и разбор подписки, заголовки profile-*
    profiles.py          ProfileStore — профили/конфиги/состояние на диске
    xray.py              XrayRunner — запуск/остановка ядра, xray run -test
  platform/
    net.py               tcp_ping / tls_ping / smart_ping / real_proxy_ping
    system_proxy.py      WindowsSystemProxy / LinuxSystemProxy (gsettings)
    autostart.py         WindowsAutostart / LinuxAutostart (.desktop)
    updater.py           проверка релизов и установка обновления
    ipc.py               приём ссылок winloadxray:// от второго экземпляра
    integration.py       ярлык в меню (Linux), регистрация схемы winloadxray://
  ui/
    window.py            MainWindow — окно, реализует UiBridge
    config_list.py       список нод (флаг, имя, тип, пинг, подсветка)
    widgets.py           ToolTip, copy/cut/select-all
  assets/                иконки и картинки
scripts/
  fetch_core.py          скачать последний Xray-core в vendor/xray/<target>/
  build.py               сборка PyInstaller (windows-64 / win7-64 / linux-64)
  launcher.py            точка входа для PyInstaller
tests/                   pytest: парсинг, генерация, балансир, подписки, контроллер, платформа
.github/workflows/build.yml  CI: тесты + сборка трёх целей + GitHub Release по тегу
```

**Где что править:**

- новая ссылка/протокол — `core/links.py` (разбор) + `core/outbound.py` (сборка outbound'а);
- правила роутинга, DNS, порт SOCKS — `core/templates.py`;
- балансир, пул G-нод — `core/builder.py` + `core/kinds.py::is_g_node`;
- интерфейс — `ui/window.py`, `ui/config_list.py`;
- системный прокси/автозапуск — `platform/system_proxy.py`, `platform/autostart.py`;
- обновление программы — `platform/updater.py`.

## Разработка

```bash
python -m venv .venv
.venv/Scripts/activate            # Linux: source .venv/bin/activate
pip install -e ".[dev]"

python scripts/fetch_core.py --target windows-64   # или linux-64 / all
python -m pytest                                    # тесты (без ядра и сети)
python -m winloadxray --self-test                   # генерация + проверка конфигов ядром
WINLOADXRAY_XRAY_DIR=vendor/xray/windows-64 python -m winloadxray --self-test
python scripts/build.py --target windows-64         # dist/winLoadXRAY.exe
```

`--self-test` генерирует конфиги для эталонных ссылок (vless reality vision, vless xhttp tls, hysteria2) и балансир, затем проверяет их через `xray run -test -c`. Тот же флаг есть у собранного exe/бинаря.

### Аудит устаревания ядра

Ядро Xray периодически помечает возможности как deprecated/removed (например, `blackhole`-outbound устарел, legacy `mux` и `allowInsecure` уже не работают). Чтобы не пропустить это при обновлении ядра, при каждой сборке запускается аудит:

```bash
python -m winloadxray --audit-core                 # только аудит (зонды + наши конфиги)
python -m winloadxray --audit-core --strict-core   # код 1, если ядро ругается на НАШИ конфиги
python -m winloadxray --self-test --strict-core    # self-test + аудит
```

Что делает аудит (`core/coreaudit.py`):

- прогоняет через `xray run -test` **наши** сгенерированные конфиги и печатает строки ядра со словами `deprecated` / `has been removed` / `is ignored` — если они появились, пора править `core/builder.py` / `core/outbound.py`;
- прогоняет **зонды** — минимальные конфиги с потенциально устаревшими возможностями (blackhole, legacy mux, старое имя сети `tcp`, `splithttp`, `domainMatcher`, `dns.queryStrategy`, `observatory` + `leastPing`). Новые предупреждения в зондах показывают, что поменялось в ядре;
- в GitHub Actions печатает `::warning`-аннотации (видны в Summary запуска), а `--strict-core` роняет сборку, если предупреждение касается наших конфигов.

Пример вывода на ядре v26.12.22:

```
Аудит устаревших возможностей ядра Xray v26.12.22:
  [WARN] block: blackhole: ... This feature "blackhole" outbound is deprecated, will be removed soon ...
  [WARN] outbound: legacy mux: ... The legacy "mux" setting is ignored ...
  Наши конфиги: предупреждений об устаревании нет.
```

Свои конфиги можно проверить и вручную: `xray run -test -c профиль.json`.

### Проверка блокировки рекламы

`--self-test` дополнительно поднимает ядро на свободном порту и проверяет, что реклама реально блокируется: рекламный домен `doubleclick.net` (`geosite:category-ads-all`) должен уйти в outbound `block` и быть остановлен правилом `firewall` (в логе ядра — `taking detour [block]` и `target blocked by a firewall rule ... blackholing connection`), а обычный `example.com` — НЕ в `block`. Это же делает тест `tests/test_blockcheck.py` (запускается, если ядро скачано в `vendor/xray/`).

Зачем: раньше для блокировки использовался протокол `blackhole`, но в новых ядрах он помечен как deprecated — блокировка переведена на `freedom` + `firewall rule`. Проверка гарантирует, что после обновления ядра реклама по-прежнему режется, и что в наших конфигах не осталось `blackhole` (`test_block_outbound_is_freedom_firewall_not_blackhole`).

```
Блокировка рекламы: OK (doubleclick.net -> [block] + firewall; example.com -> [default])
```

## Сборка и релиз

`.github/workflows/build.yml`:

- `test` — pytest на каждом push/PR;
- `build-windows` (Python 3.11) → `winLoadXRAY.exe`;
- `build-win7` (Python 3.8) → `winLoadXRAY-win7.exe`;
- `build-linux` (Ubuntu 22.04, glibc 2.35) → `winLoadXRAY-linux-x64.tar.gz`; сборка намеренно на старой Ubuntu: бинарь требует ту glibc, на которой собран, поэтому артефакт с 22.04 работает на Ubuntu 22.04+, Debian 12+, Mint 21+, а сборка на ubuntu-latest (26.04) отрезала бы их;
- `release` — по тегу `v*` создаёт GitHub Release с тремя ассетами.

Ядро при каждой сборке скачивается заново свежее (`scripts/fetch_core.py` берёт `releases/latest`), поэтому достаточно создать тег — новые версии Xray попадут в сборку автоматически.

```bash
git tag v2.0.0 && git push origin v2.0.0
```

## Заметки

- В сборку кладётся только `xray`-бинарник и `geoip.dat`/`geosite.dat`; `wintun.dll` не используется (TUN-режим не включён).
- Shadowsocks-конфиги из JSON-подписок пропускаются.
- Linux-бинарь собран как `--onedir` (портативная папка): так он работает на Ubuntu 24.04/Mint 22, где AppArmor блокирует однофайловые PyInstaller-бинари, и самообновление может подменить папку без пароля.
