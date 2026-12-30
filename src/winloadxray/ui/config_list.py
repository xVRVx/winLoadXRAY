"""Список конфигов (нод) с флагом, типом и пингом."""
from __future__ import annotations

import customtkinter as ctk

from ..core.kinds import split_flag

ACTIVE_COLOR = "#2ECC71"
SELECTED_COLOR = "#3498DB"


class ConfigList(ctk.CTkScrollableFrame):
    def __init__(self, master, on_select=None, on_double_click=None, on_right_click=None, **kwargs):
        super().__init__(master, **kwargs)
        self.on_select = on_select
        self.on_double_click = on_double_click
        self.on_right_click = on_right_click
        self.rows = {}
        self.selected_tag = None
        self.active_tag = None
        self.emoji_font = ctk.CTkFont(family="Segoe UI Emoji", size=16)

    def insert(self, tag, config_type="XRAY", at_top=False):
        if tag in self.rows:
            self.delete(tag)

        row_frame = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0, border_width=0)

        flag, name = split_flag(tag)

        lbl_flag = ctk.CTkLabel(
            row_frame, text=flag, width=30, font=self.emoji_font, anchor="center", text_color="white"
        )
        lbl_flag.pack(side="left", padx=(5, 0))

        lbl_name = ctk.CTkLabel(row_frame, text=name, anchor="w", text_color="white")
        lbl_name.pack(side="left", fill="x", expand=True, padx=5)

        lbl_ping = ctk.CTkLabel(row_frame, text="", width=65, anchor="e", text_color="white")
        lbl_ping.pack(side="right", padx=(0, 10))

        lbl_type = ctk.CTkLabel(row_frame, text=config_type, width=105, anchor="w", text_color="gray")
        lbl_type.pack(side="right", padx=(5, 5))

        for widget in (row_frame, lbl_flag, lbl_name, lbl_ping, lbl_type):
            widget.bind("<Button-1>", lambda e, t=tag: self._click(t))
            widget.bind("<Button-3>", lambda e, t=tag: self._right_click(e, t))
            widget.bind("<Double-Button-1>", lambda e, t=tag: self._double_click(t))
            widget.configure(cursor="hand2")

        row = {
            "frame": row_frame,
            "lbl_name": lbl_name,
            "lbl_ping": lbl_ping,
            "lbl_type": lbl_type,
            "lbl_flag": lbl_flag,
        }

        if at_top and self.rows:
            first_frame = next(iter(self.rows.values()))["frame"]
            row_frame.pack(fill="x", padx=2, pady=1, before=first_frame)
            self.rows = {tag: row, **self.rows}
        else:
            row_frame.pack(fill="x", padx=2, pady=1)
            self.rows[tag] = row

        self.update_colors()

    def update_colors(self):
        for tag, widgets in self.rows.items():
            if tag == self.active_tag:
                bg = ACTIVE_COLOR
                widgets["frame"].configure(fg_color=bg)
                widgets["lbl_name"].configure(text_color="black", fg_color=bg)
                widgets["lbl_ping"].configure(text_color="black", fg_color=bg)
                widgets["lbl_type"].configure(text_color="#1E5631", fg_color=bg)
                widgets["lbl_flag"].configure(text_color="black", fg_color=bg)
            elif tag == self.selected_tag:
                bg = SELECTED_COLOR
                widgets["frame"].configure(fg_color=bg)
                widgets["lbl_name"].configure(text_color="white", fg_color=bg)
                widgets["lbl_ping"].configure(text_color="white", fg_color=bg)
                widgets["lbl_type"].configure(text_color="#D5D8DC", fg_color=bg)
                widgets["lbl_flag"].configure(text_color="white", fg_color=bg)
            else:
                widgets["frame"].configure(fg_color="transparent")
                widgets["lbl_name"].configure(text_color=["white", "gray90"], fg_color="transparent")
                widgets["lbl_ping"].configure(text_color=["white", "gray90"], fg_color="transparent")
                widgets["lbl_type"].configure(text_color="gray", fg_color="transparent")
                widgets["lbl_flag"].configure(text_color=["white", "gray90"], fg_color="transparent")

    def update_ping(self, tag, ping_text):
        if tag in self.rows:
            self.rows[tag]["lbl_ping"].configure(text=ping_text)

    def delete(self, tag):
        if tag in self.rows:
            self.rows[tag]["frame"].destroy()
            del self.rows[tag]
            if self.selected_tag == tag:
                self.selected_tag = None

    def clear(self):
        for widget in self.rows.values():
            widget["frame"].destroy()
        self.rows.clear()
        self.selected_tag = None

    def _click(self, tag):
        if self.on_select:
            self.on_select(tag)

    def _double_click(self, tag):
        if self.on_double_click:
            self.on_double_click(tag)

    def _right_click(self, event, tag):
        if self.on_select:
            self.on_select(tag)
        if self.on_right_click:
            self.on_right_click(event, tag)

    def get_all_tags(self):
        return list(self.rows.keys())
