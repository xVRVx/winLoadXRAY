import os

from winloadxray.core.kinds import flag_country_code, split_flag
from winloadxray.paths import assets_dir


def test_flag_country_code():
    assert flag_country_code("🇩🇪") == "de"
    assert flag_country_code("🇳🇱") == "nl"
    assert flag_country_code("🇷🇺") == "ru"
    assert flag_country_code("🇬🇧") == "gb"
    assert flag_country_code("⚡") == ""
    assert flag_country_code("") == ""
    assert flag_country_code(None) == ""
    assert flag_country_code("de") == ""


def test_split_flag_then_code():
    for tag in ("🇩🇪  Германия-3 G", "🇳🇱 Нидерланды-1 NoADS", "🇷🇺  Россия-1 NoADS"):
        flag, name = split_flag(tag)
        assert len(flag_country_code(flag)) == 2
        assert name and not name.startswith(flag)
    flag, name = split_flag("⚡ Автоконфиг")
    assert flag_country_code(flag) == ""
    assert name == "Автоконфиг"


def test_flag_assets_present():
    flags_dir = os.path.join(assets_dir(), "flags")
    for code in ("ru", "de", "nl", "fr", "us", "gb", "tr", "fi", "pl", "kz", "ua", "by", "ge", "am"):
        assert os.path.exists(os.path.join(flags_dir, code + ".png")), "нет флага " + code


def test_service_icons_present():
    assets = assets_dir()
    for name in ("question.png", "folder.png", "refresh.png"):
        assert os.path.exists(os.path.join(assets, name)), name
