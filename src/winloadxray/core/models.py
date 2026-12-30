"""Единая модель ноды (сервера), получаемой из ссылки vless:// / hy2://."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict


@dataclass
class Node:
    """Параметры одного сервера.

    ``protocol`` — "vless" или "hysteria". Остальные поля — уже разобранные
    параметры ссылки, чтобы генератор конфига не занимался разбором строк.
    ``params`` хранит сырые query-параметры ссылки (нижний регистр ключей) —
    это запас на случай новых полей, которые ядро добавит в будущем.
    """

    protocol: str
    address: str
    port: int
    tag: str
    uuid: str = ""
    network: str = ""
    security: str = ""
    flow: str = ""
    encryption: str = ""
    sni: str = ""
    fp: str = ""
    pbk: str = ""
    sid: str = ""
    spx: str = ""
    path: str = ""
    mode: str = ""
    host: str = ""
    alpn: str = ""
    extra: Any = ""
    pqv: str = ""
    auth: str = ""
    obfs: str = ""
    obfs_password: str = ""
    congestion: str = ""
    up: str = ""
    down: str = ""
    pcs: str = ""
    vcn: str = ""
    link: str = ""
    params: Dict[str, str] = field(default_factory=dict)

    @property
    def is_hysteria(self) -> bool:
        proto = (self.protocol or "").lower()
        return proto in ("hysteria", "hy2", "hysteria2") or (self.network or "").lower() == "hysteria"
