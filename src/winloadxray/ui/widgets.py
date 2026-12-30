"""Всплывающие подсказки, операции с буфером обмена и распознавание горячих клавиш."""
from __future__ import annotations

import sys
import tkinter as tk

# Скан-коды физических клавиш (не зависят от раскладки: в русской Ctrl+М — это та же
# клавиша V). Windows: V=86, C=67, X=88, A=65; X11 (Linux): V=55, C=54, X=53, A=38.
_WIN_KEYCODES = {"paste": 86, "copy": 67, "cut": 88, "select_all": 65}
_X11_KEYCODES = {"paste": 55, "copy": 54, "cut": 53, "select_all": 38}
_KEYSYMS = {
    "paste": ("v", "cyrillic_em"),
    "copy": ("c", "cyrillic_es"),
    "cut": ("x", "cyrillic_ha"),
    "select_all": ("a", "cyrillic_ef"),
}


def shortcut_for_event(event, platform=None):
    """Определяет действие для Ctrl+клавиша по keysym или по скан-коду (любая раскладка).

    Возвращает 'paste' | 'copy' | 'cut' | 'select_all' | None.
    """
    platform = platform or sys.platform
    codes = _WIN_KEYCODES if platform == "win32" else _X11_KEYCODES
    keycode = getattr(event, "keycode", 0) or 0
    keysym = str(getattr(event, "keysym", "") or "").lower()

    for action, syms in _KEYSYMS.items():
        if keycode == codes[action] or keysym in syms:
            return action
    return None


class ToolTip:
    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.tipwindow = None
        self.widget.bind("<Enter>", self.show_tip)
        self.widget.bind("<Leave>", self.hide_tip)

    def show_tip(self, event=None):
        if self.tipwindow:
            return
        content = self.text() if callable(self.text) else self.text
        if not content:
            return

        self.tipwindow = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        label = tk.Label(
            tw,
            text=content,
            background="#ffffe0",
            relief="solid",
            borderwidth=1,
            font=("Segoe UI", 10, "normal"),
            justify="left",
        )
        label.pack(ipadx=8, ipady=6)

        tw.update_idletasks()
        tip_w = tw.winfo_reqwidth()
        screen_w = tw.winfo_screenwidth()

        x = self.widget.winfo_rootx() + 20
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 5
        if x + tip_w > screen_w - 10:
            x = screen_w - tip_w - 10
        if x < 10:
            x = 10

        tw.wm_geometry("+{}+{}".format(x, y))

    def hide_tip(self, event=None):
        if self.tipwindow:
            self.tipwindow.destroy()
            self.tipwindow = None


def cmd_copy(root):
    try:
        widget = root.focus_get()
        selected_text = widget.selection_get()
        root.clipboard_clear()
        root.clipboard_append(selected_text)
    except Exception:
        pass


def cmd_cut(root):
    try:
        widget = root.focus_get()
        selected_text = widget.selection_get()
        root.clipboard_clear()
        root.clipboard_append(selected_text)
        if hasattr(widget, "delete"):
            try:
                widget.delete("sel.first", "sel.last")
            except Exception:
                pass
    except Exception:
        pass


def cmd_select_all(root):
    try:
        widget = root.focus_get()
        if hasattr(widget, "tag_add"):
            widget.tag_add("sel", "1.0", "end")
        elif hasattr(widget, "select_range"):
            widget.select_range(0, "end")
            widget.icursor("end")
    except Exception:
        pass
