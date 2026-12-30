"""Загрузка и разбор подписок (base64-список ссылок или массив Xray-конфигов)."""
from __future__ import annotations

import base64
import json
import re
from typing import Any, Dict, List, Tuple
from urllib.parse import urlparse

import requests

from .. import APP_NAME, APP_VERSION
from .kinds import sanitize_filename
from .links import parse_links
from .outbound import sanitize_config

USER_AGENT = "{}/{}".format(APP_NAME, APP_VERSION)


def safe_b64decode(text: str) -> str:
    text = (text or "").strip()
    return base64.b64decode(text + "=" * (-len(text) % 4)).decode("utf-8", errors="ignore")


def fetch_subscription(url: str, timeout: int = 15):
    """GET подписки. Возвращает объект ответа requests."""
    response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout)
    response.raise_for_status()
    return response


def update_interval_from_headers(headers) -> int:
    """Часы автообновления из заголовка profile-update-interval (0 — не задано)."""
    value = headers.get("profile-update-interval") if headers else None
    if not value:
        return 0
    match = re.search(r"\d+", str(value))
    return int(match.group(0)) if match else 0


def profile_title(headers, url: str) -> str:
    """Имя профиля из заголовка profile-title (поддерживает base64:) или домена."""
    title = headers.get("profile-title") if headers else None
    name = ""
    if title:
        if title.startswith("base64:"):
            try:
                name = safe_b64decode(title.split("base64:", 1)[1])
            except Exception:
                name = ""
        else:
            name = title
    if not name:
        name = urlparse(url).netloc
    name = sanitize_filename(name)
    return name or "Subscription"


def parse_subscription_text(text: str) -> List[Tuple[str, Any]]:
    """Разбирает тело подписки в список ("node", Node) / ("json", config).

    Сначала пробуем base64-список ссылок (vless/hy2), затем — JSON-массив
    готовых Xray-конфигов. Shadowsocks-конфиги пропускаются (не поддерживаются).
    """
    items: List[Tuple[str, Any]] = []

    decoded = ""
    try:
        decoded = safe_b64decode(text)
    except Exception:
        decoded = ""

    if decoded:
        for node in parse_links(decoded):
            items.append(("node", node))

    if items:
        return items

    clean = re.sub(r"<[^>]+>", "", text or "").strip()
    try:
        loaded = json.loads(clean)
    except Exception:
        return items

    raw_items = loaded if isinstance(loaded, list) else [loaded]
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        if item.get("protocol") == "shadowsocks":
            continue
        outbounds = item.get("outbounds") or []
        if outbounds and isinstance(outbounds[0], dict) and outbounds[0].get("protocol") == "shadowsocks":
            continue
        sanitize_config(item)
        items.append(("json", item))
    return items


def json_item_tag(item: Dict[str, Any], fallback: str) -> str:
    """Тег для JSON-конфига из подписки: remarks/tag или import_N."""
    from urllib.parse import unquote

    return sanitize_filename(unquote(str(item.get("remarks", item.get("tag", fallback)))))
