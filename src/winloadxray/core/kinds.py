"""Общие строковые утилиты, используемые и парсером ссылок, и хранилищем профилей."""
import re

_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*]')

SUPPORTED_SCHEMES = ("vless://", "hy2://", "hysteria2://")


def sanitize_filename(name):
    """Убирает символы, недопустимые в имени файла (Windows и Linux)."""
    cleaned = _INVALID_FILENAME_CHARS.sub("_", str(name)).strip()
    # на Linux дополнительно опасны управляющие символы и имена "." / ".."
    cleaned = cleaned.replace("\x00", "").strip()
    if cleaned in (".", ".."):
        cleaned = "_"
    return cleaned


def split_flag(tag):
    """Разделяет эмодзи-флаг страны и название: '🇩🇪 Германия-1 G' -> ('🇩🇪', 'Германия-1 G')."""
    if len(tag) >= 2 and "\U0001F1E6" <= tag[0] <= "\U0001F1FF" and "\U0001F1E6" <= tag[1] <= "\U0001F1FF":
        return tag[:2], tag[2:].strip()
    if len(tag) >= 1 and ord(tag[0]) > 0x2500 and not (0x4E00 <= ord(tag[0]) <= 0x9FFF):
        return tag[0], tag[1:].strip()
    return "", tag


def flag_country_code(flag):
    """'🇩🇪' (два региональных индикатора) -> 'de'; для прочих эмодзи и пустого — ''."""
    flag = flag or ""
    if len(flag) == 2 and all("\U0001F1E6" <= ch <= "\U0001F1FF" for ch in flag):
        return "".join(chr(ord(ch) - 0x1F1E6 + ord("a")) for ch in flag)
    return ""


def is_g_node(tag_name):
    """True, если название ноды оканчивается на 'G' — такие ноды идут в отдельный пул Gemini."""
    return bool(re.search(r"(\s|[-_0-9]|^)[Gg]$", str(tag_name).strip()))


def is_supported_link(line):
    line = line.strip()
    return any(line.startswith(scheme) for scheme in SUPPORTED_SCHEMES)
