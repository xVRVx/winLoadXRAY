"""Точка входа: аргументы, «один экземпляр», запуск GUI или самопроверка --self-test."""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile

from . import APP_NAME, APP_VERSION, IPC_PORT, SOCKS_PORT
from . import logs, paths
from . import platform as platform_pkg  # noqa: F401  (пакет существует и на Linux, и на Windows)
from .platform import integration, ipc

# Эталонные ссылки для --self-test: покрывают все поддерживаемые типы нод.
SELF_TEST_LINKS = [
    "vless://11111111-2222-3333-4444-555555555555@example.com:443"
    "?type=raw&security=reality&pbk=abcdefghijklmnopqrstuvwxyz0123456789ABCDEFG&fp=chrome"
    "&sni=www.example.com&sid=ab12&spx=%2F&flow=xtls-rprx-vision#Test Reality",
    "vless://11111111-2222-3333-4444-555555555555@example.org:443"
    "?type=xhttp&security=tls&sni=example.org&fp=firefox&path=%2Fabc&host=cdn.example.org"
    "&mode=auto&alpn=h2%2Chttp%2F1.1#Test XHTTP",
    "hy2://secret-password@example.net:8443/?sni=example.net&obfs=salamander&obfs-password=pp"
    "&congestion=bbr#Test HY2",
]


def build_parser():
    parser = argparse.ArgumentParser(prog=APP_NAME, description="VPN-клиент на базе ядра Xray")
    parser.add_argument("--version", action="store_true", help="показать версию и выйти")
    parser.add_argument("--config-dir", default=None, help="каталог данных (профили, логи)")
    parser.add_argument("--ipc-port", type=int, default=None, help="порт IPC для ссылок winloadxray://")
    parser.add_argument("--socks-port", type=int, default=None, help="локальный порт SOCKS5")
    parser.add_argument("--autostart", action="store_true", help="запуск из автозагрузки (свёрнуто)")
    parser.add_argument("--self-test", action="store_true", help="проверить генерацию конфигов ядром и выйти")
    parser.add_argument(
        "--audit-core",
        action="store_true",
        help="проверить, какие возможности ядра помечены как устаревшие/удалённые, и выйти",
    )
    parser.add_argument(
        "--strict-core",
        action="store_true",
        help="с --self-test/--audit-core: вернуть код 1, если ядро предупреждает о НАШИХ конфигах",
    )
    parser.add_argument("--xray-dir", default=None, help="каталог с ядром (вместо WINLOADXRAY_XRAY_DIR / сборки)")
    return parser


def _own_sample_configs():
    """Эталонные конфиги, сгенерированные из SELF_TEST_LINKS (используются в тестах/аудите)."""
    from .core.builder import build_single_config
    from .core.links import parse_url

    configs = {}
    for line in SELF_TEST_LINKS:
        node = parse_url(line)
        if node is not None:
            configs[node.tag] = build_single_config(node)
    return configs


def _print_audit(report, strict):
    print(format_report(report, paths.xray_version()))
    if os.environ.get("GITHUB_ACTIONS") == "true":
        for annotation in github_annotations(report):
            print(annotation)
    return 1 if (strict and has_used_warnings(report)) else 0


def self_test(strict_core: bool = False) -> int:
    """Генерирует конфиги для эталонных ссылок, проверяет их через ``xray run -test`` и аудит ядра."""
    from .core.builder import build_balancer, build_single_config
    from .core.coreaudit import audit_core, github_annotations, has_used_warnings
    from .core.coreaudit import format_report
    from .core.detect import config_type
    from .core.links import parse_url
    from .core.xray import XrayRunner

    runner = XrayRunner(paths.xray_binary_path(), os.path.join(tempfile.gettempdir(), "winloadxray-selftest.log"))
    print("Ядро: {}".format(runner.exe_path))
    if not runner.exists():
        print("FAIL: ядро не найдено")
        return 2
    print("Версия ядра: {}".format(paths.xray_version() or "неизвестна"))

    tmpdir = tempfile.mkdtemp(prefix="winloadxray-selftest-")
    configs = []
    ok = True

    for line in SELF_TEST_LINKS:
        node = parse_url(line)
        if node is None:
            print("FAIL разбор ссылки: {}".format(line[:60]))
            ok = False
            continue
        config = build_single_config(node)
        path = os.path.join(tmpdir, "{}_node.json".format(len(configs)))
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(config, fh, ensure_ascii=False)
        valid, output = runner.validate(path)
        print("{} {} [{}]".format("OK  " if valid else "FAIL", config_type(config), node.tag))
        if not valid:
            print(output)
            ok = False
        configs.append((node.tag, config))

    balancer, info = build_balancer(configs)
    if balancer and info.get("total", 0) >= 2:
        path = os.path.join(tmpdir, "balancer.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(balancer, fh, ensure_ascii=False)
        valid, output = runner.validate(path)
        print("{} БАЛАНСИР (нод: {}, G-нод: {})".format("OK  " if valid else "FAIL", info["total"], info.get("g", 0)))
        if not valid:
            print(output)
            ok = False
    else:
        print("FAIL: балансир не собрался")
        ok = False

    # Функциональная проверка блокировки рекламы (аналог устаревшего blackhole)
    if configs:
        from .core.blockcheck import check_block, format_block_report

        block_result = check_block(runner, configs[0][1])
        print(format_block_report(block_result))
        if not block_result.get("ok"):
            ok = False

    own = {tag: cfg for tag, cfg in configs}
    report = audit_core(runner, own)
    print(format_report(report, paths.xray_version()))
    if os.environ.get("GITHUB_ACTIONS") == "true":
        for annotation in github_annotations(report):
            print(annotation)

    if strict_core and has_used_warnings(report):
        ok = False
        print("FAIL: ядро предупреждает об устаревании возможностей, которые есть в наших конфигах")

    print("ИТОГ: {}".format("OK" if ok else "FAIL"))
    return 0 if ok else 1


def _configure_stdio():
    """UTF-8 для stdout/stderr: на Windows-консоли cp1251/cp1252 падают на кириллице и эмодзи."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def main(argv=None) -> int:
    _configure_stdio()
    raw_args = list(sys.argv) if argv is None else [sys.argv[0]] + list(argv)
    arg_list = raw_args[1:]
    ns = build_parser().parse_args(arg_list)

    if ns.version:
        print("{} {}".format(APP_NAME, APP_VERSION))
        return 0

    if ns.xray_dir:
        os.environ["WINLOADXRAY_XRAY_DIR"] = ns.xray_dir

    home = paths.app_home(ns.config_dir)
    logs.setup_logging(home)
    logger = logs.get_logger()

    if ns.audit_core:
        from .core.coreaudit import audit_core, github_annotations, has_used_warnings, format_report
        from .core.xray import XrayRunner

        runner = XrayRunner(paths.xray_binary_path(), os.path.join(tempfile.gettempdir(), "winloadxray-audit.log"))
        if not runner.exists():
            print("FAIL: ядро не найдено: {}".format(runner.exe_path))
            return 2
        report = audit_core(runner, _own_sample_configs())
        print(format_report(report, paths.xray_version()))
        if os.environ.get("GITHUB_ACTIONS") == "true":
            for annotation in github_annotations(report):
                print(annotation)
        if ns.strict_core and has_used_warnings(report):
            print("FAIL: ядро предупреждает об устаревании возможностей, которые есть в наших конфигах")
            return 1
        return 0

    if ns.self_test:
        return self_test(strict_core=ns.strict_core)

    ipc_port = ns.ipc_port or int(os.environ.get("WINLOADXRAY_IPC_PORT", IPC_PORT))
    socks_port = ns.socks_port or int(os.environ.get("WINLOADXRAY_SOCKS_PORT", SOCKS_PORT))

    url_from_args = ipc.get_url_from_args(raw_args)
    message = url_from_args or "WAKEUP"
    if ipc.send_to_existing(message, ipc_port):
        return 0

    os.makedirs(home, exist_ok=True)
    try:
        integration.register_url_protocol()
    except Exception:
        logger.exception("Не удалось зарегистрировать протокол")

    from .app import AppController
    from .core.xray import XrayRunner
    from .platform.autostart import create_autostart
    from .platform.system_proxy import create_system_proxy

    runner = XrayRunner(paths.xray_binary_path(), os.path.join(home, "xray.log"))
    controller = AppController(
        home,
        runner,
        create_system_proxy("127.0.0.1", socks_port),
        create_autostart(),
        socks_port=socks_port,
    )

    from .ui.window import MainWindow

    window = MainWindow(
        controller, xray_version=paths.xray_version(), start_hidden="--autostart" in arg_list
    )
    controller.ui = window

    server = ipc.UrlServer(ipc_port, lambda msg: window.root.after(0, lambda: window.process_incoming(msg)))
    server.start()

    try:
        controller.initialize()
    except Exception:
        logger.exception("Ошибка инициализации")
        raise

    if url_from_args:
        window.root.after(200, lambda: window.process_incoming(url_from_args))

    window.start()
    return 0


if __name__ == "__main__":
    sys.exit(main())
