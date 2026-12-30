from types import SimpleNamespace

import pytest

from winloadxray.ui.widgets import shortcut_for_event


def ev(keysym="", keycode=0):
    return SimpleNamespace(keysym=keysym, keycode=keycode)


@pytest.mark.parametrize(
    "event,expected",
    [
        (ev("v", 86), "paste"),
        (ev("Cyrillic_em", 86), "paste"),  # русская раскладка: Ctrl+М
        (ev("c", 67), "copy"),
        (ev("Cyrillic_es", 67), "copy"),  # Ctrl+С
        (ev("x", 88), "cut"),
        (ev("Cyrillic_ha", 88), "cut"),  # Ctrl+Ч
        (ev("a", 65), "select_all"),
        (ev("Cyrillic_ef", 65), "select_all"),  # Ctrl+Ф
        (ev("q", 81), None),
        (ev("", 0), None),
    ],
)
def test_shortcuts_windows_layouts(event, expected):
    assert shortcut_for_event(event, "win32") == expected


@pytest.mark.parametrize(
    "event,expected",
    [
        (ev("v", 55), "paste"),
        (ev("Cyrillic_em", 55), "paste"),
        (ev("c", 54), "copy"),
        (ev("x", 53), "cut"),
        (ev("a", 38), "select_all"),
        (ev("q", 24), None),
    ],
)
def test_shortcuts_x11(event, expected):
    assert shortcut_for_event(event, "linux") == expected


def test_shortcut_by_keysym_only_when_no_keycode():
    assert shortcut_for_event(ev("v", 0), "win32") == "paste"
    assert shortcut_for_event(ev("v", 0), "linux") == "paste"
