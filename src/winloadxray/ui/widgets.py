"""Всплывающие подсказки и операции с буфером обмена."""
from __future__ import annotations

import tkinter as tk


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
