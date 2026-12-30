"""Главное окно приложения (customtkinter). Реализует UiBridge контроллера."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
import webbrowser

import customtkinter as ctk
import tkinter as tk
from PIL import Image

from .. import APP_NAME, APP_VERSION, AUTO_CONFIG_TAG
from ..app import UiBridge
from ..logs import get_logger
from ..paths import assets_dir, get_executable_path
from .config_list import ConfigList
from .widgets import ToolTip, cmd_copy, cmd_cut, cmd_select_all, shortcut_for_event

try:
    import pystray
    from pystray import MenuItem as tray_item

    HAS_TRAY = True
except Exception:  # pragma: no cover - зависит от окружения
    pystray = None
    tray_item = None
    HAS_TRAY = False

ctk.set_appearance_mode("dark")

logger = get_logger()

MAIN_BG_COLOR = "#102236"
LIST_BG_COLOR = "#1a1a1a"
BLUE_BTN = ["#3B8ED0", "#1F6AA5"]
BLUE_HOVER = ["#36719F", "#144870"]
GREEN_BTN = "#27AE60"
GREEN_HOVER = "#2ECC71"
ORANGE_BTN = "#D35400"
ORANGE_HOVER = "#A04000"

TG_URL = "https://t.me/SkyBridge_VPN_bot"
GH_URL = "https://github.com/xVRVx/winLoadXRAY/"


class MainWindow(UiBridge):
    def __init__(self, controller, xray_version="", start_hidden=False):
        self.controller = controller
        self.xray_version = xray_version
        self.tray_icon = None
        self._icon_img = None
        self._update_button = None
        self._build()

        if start_hidden:
            if HAS_TRAY:
                self.root.withdraw()
            else:
                try:
                    self.root.iconify()
                except Exception:
                    pass

        if HAS_TRAY:
            self._setup_tray()

        self._install_shutdown_handler()
        self._schedule_timers()

    # ------------------------------------------------------------------ построение окна
    def _asset(self, name):
        return os.path.join(assets_dir(), name)

    def _build(self):
        root = ctk.CTk()
        self.root = root
        title = " ".join(part for part in (APP_NAME, APP_VERSION, self.xray_version) if part)
        root.title(title)
        root.geometry("500x480")
        root.minsize(500, 480)
        self._set_icon()
        root.configure(fg_color=MAIN_BG_COLOR)

        root.bind("<Control-KeyPress>", self._keypress)
        root.bind("<Return>", self._on_return)

        bg_frame = ctk.CTkFrame(root, fg_color="transparent")
        bg_frame.pack(fill="both", expand=True)

        content_frame = ctk.CTkFrame(bg_frame, fg_color="transparent")
        content_frame.pack(fill="both", expand=True, padx=15, pady=15)
        self.content_frame = content_frame

        # --- меню профилей
        frame_prof = ctk.CTkFrame(content_frame, fg_color="transparent")
        frame_prof.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(frame_prof, text="Профиль:", text_color="white").pack(side="left", padx=(0, 5))
        self.profile_var = ctk.StringVar(value=self.controller.profile)
        self.profile_dropdown = ctk.CTkOptionMenu(
            frame_prof, variable=self.profile_var, command=self.controller.switch_profile
        )
        self.profile_dropdown.pack(side="left", fill="x", expand=True, padx=(0, 5))
        ctk.CTkButton(frame_prof, text="+", width=30, command=self._add_profile).pack(side="left", padx=(0, 5))
        ctk.CTkButton(
            frame_prof,
            text="-",
            width=30,
            fg_color="#E74C3C",
            hover_color="#C0392B",
            command=self.controller.delete_profile,
        ).pack(side="left")

        # --- строка ввода
        frame_entry = ctk.CTkFrame(content_frame, fg_color="transparent")
        frame_entry.pack(fill="x", pady=(0, 10))
        self.entry = ctk.CTkEntry(
            frame_entry, placeholder_text="URL подписки, vless или hy2 конфиг..."
        )
        self.entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
        ToolTip(self.entry, "Вставьте сюда URL подписки или конфиг (vless://, hy2://)")

        img_paste = ctk.CTkImage(Image.open(self._asset("ref.png")), size=(20, 20))
        btn_paste = ctk.CTkButton(frame_entry, image=img_paste, text="", width=30, command=self._paste_and_add)
        btn_paste.pack(side="left", padx=(0, 5))
        ToolTip(btn_paste, "Вставить из буфера обмена")

        img_update = ctk.CTkImage(Image.open(self._asset("ico.png")), size=(20, 20))
        btn_refresh = ctk.CTkButton(
            frame_entry, image=img_update, text="", width=30, command=self.controller.update_subscription
        )
        btn_refresh.pack(side="left")
        ToolTip(btn_refresh, "Обновить подписку")

        # --- список конфигов
        self.context_menu = tk.Menu(root, tearoff=0, bg="#2b2b2b", fg="white", activebackground="#3498db")
        self.context_menu.add_command(label="Проверить пинг", command=self._on_context_ping)
        self.context_menu.add_command(label="Удалить конфиг", command=self._on_context_delete)

        self.config_list = ConfigList(
            content_frame,
            fg_color=LIST_BG_COLOR,
            on_select=self.controller.select,
            on_double_click=lambda tag: self.controller.run_selected(tag),
            on_right_click=self._show_context_menu,
            width=400,
            height=150,
        )
        self.config_list.pack(fill="both", expand=True, pady=(0, 5))

        # --- кнопки, строка 1
        frame_btns1 = ctk.CTkFrame(content_frame, fg_color="transparent")
        frame_btns1.pack(fill="x", pady=(15, 10))
        self.btn_run = ctk.CTkButton(frame_btns1, text="Запустить конфиг", command=self.controller.run_selected)
        self.btn_run.pack(side="left", fill="x", expand=True, padx=(0, 5))
        ToolTip(self.btn_run, "socks5 на 2080 порту")

        self.btn_proxy = ctk.CTkButton(
            frame_btns1, text="Включить системный прокси", command=self.controller.toggle_proxy
        )
        self.btn_proxy.pack(side="right", fill="x", expand=True)
        ToolTip(
            self.btn_proxy,
            "Запустите конфиг и выключите другие прокси расширения.\nРаботает только для браузеров.",
        )

        # --- кнопки, строка 2
        frame_btns2 = ctk.CTkFrame(content_frame, fg_color="transparent")
        frame_btns2.pack(fill="x", pady=(5, 5))
        self.startup_var = ctk.BooleanVar(value=self.controller.autostart_enabled())
        ctk.CTkCheckBox(
            frame_btns2,
            text="Автозапуск",
            variable=self.startup_var,
            command=self._toggle_startup,
            text_color="white",
        ).pack(side="left")

        self.btn_ping_all = ctk.CTkButton(
            frame_btns2, text="Пинг", width=85, command=self._on_ping_all_click
        )
        self.btn_ping_all.pack(side="left", padx=(10, 5))
        ToolTip(self.btn_ping_all, "Проверить реальную задержку всех серверов без переключения")

        btn_make_balancer = ctk.CTkButton(
            frame_btns2, text="Балансир", width=85, command=self.controller.make_balancer
        )
        btn_make_balancer.pack(side="left", padx=(0, 5))
        ToolTip(
            btn_make_balancer,
            "Создать/обновить Автоконфиг с балансировкой leastPing и Gemini-роутингом",
        )

        # единый стиль служебных иконок: контурная синяя иконка на прозрачной кнопке
        img_help = ctk.CTkImage(Image.open(self._asset("question.png")), size=(18, 18))
        self.btn_info = ctk.CTkButton(
            frame_btns2,
            image=img_help,
            text="",
            width=26,
            height=22,
            fg_color="transparent",
            hover_color="#23364d",
            command=self._open_exe_folder,
        )
        self.btn_info.pack(side="right")
        ToolTip(self.btn_info, self._get_path_tooltip)

        # --- статус
        self.lbl_status = ctk.CTkLabel(
            content_frame,
            text="• Программа готова к работе",
            anchor="w",
            text_color="#BDC3C7",
            font=("Arial", 11),
        )
        self.lbl_status.pack(fill="x", pady=(6, 2))

        # --- ссылки
        self.frame_links = ctk.CTkFrame(content_frame, fg_color="transparent")
        self.frame_links.pack(fill="x", pady=(5, 0))
        lbl_tg = ctk.CTkLabel(self.frame_links, text="Наш Telegram бот", cursor="hand2", text_color="#3498db")
        lbl_tg.pack(side="left", padx=(0, 10))
        lbl_tg.bind("<Button-1>", lambda e: webbrowser.open_new(TG_URL))
        lbl_gh = ctk.CTkLabel(self.frame_links, text="GitHub", cursor="hand2", text_color="#3498db")
        lbl_gh.pack(side="left")
        lbl_gh.bind("<Button-1>", lambda e: webbrowser.open_new(GH_URL))

        img_folder = ctk.CTkImage(Image.open(self._asset("folder.png")), size=(18, 18))
        btn_cfg = ctk.CTkButton(
            self.frame_links,
            image=img_folder,
            text="",
            width=26,
            height=22,
            fg_color="transparent",
            hover_color="#23364d",
            command=self._open_configs_folder,
        )
        ToolTip(btn_cfg, "Открыть папку с профилями и сгенерированными конфигами")

        img_check = ctk.CTkImage(Image.open(self._asset("refresh.png")), size=(18, 18))
        btn_upd = ctk.CTkButton(
            self.frame_links,
            image=img_check,
            text="",
            width=26,
            height=22,
            fg_color="transparent",
            hover_color="#23364d",
            command=self._check_updates_clicked,
        )
        ToolTip(btn_upd, "Проверить обновления программы")
        # иконки у правого края строки: сначала refresh (самый правый), затем папка левее него
        btn_upd.pack(side="right")
        btn_cfg.pack(side="right", padx=(0, 6))

    def _set_icon(self):
        try:
            self.root.iconbitmap(self._asset("icon.ico"))
        except Exception:
            pass
        try:
            png = self._asset("ico.png")
            if sys.platform.startswith("linux") and os.path.exists(png):
                # tk.PhotoImage читает PNG сам (Tk 8.6+), без PIL.ImageTk и его скрытых импортов
                self._icon_img = tk.PhotoImage(file=png)
                self.root.iconphoto(True, self._icon_img)
        except Exception:
            pass

    # ------------------------------------------------------------------ UiBridge: поток → UI
    def _post(self, fn, *args):
        if threading.current_thread() is threading.main_thread():
            fn(*args)
        else:
            self.root.after(0, lambda: fn(*args))

    def call_in_main(self, fn):
        self._post(fn)

    def log(self, text, color="#BDC3C7"):
        self._post(self._set_status, text, color)

    def _set_status(self, text, color):
        self.lbl_status.configure(text="• {}".format(text), text_color=color)

    def configs_cleared(self):
        self._post(self.config_list.clear)

    def config_inserted(self, tag, config_type="XRAY", at_top=False):
        self._post(self.config_list.insert, tag, config_type, at_top)

    def config_removed(self, tag):
        self._post(self.config_list.delete, tag)

    def profile_changed(self, profile, profiles):
        self._post(self._apply_profiles, profile, profiles)

    def _apply_profiles(self, profile, profiles):
        self.profile_var.set(profile)
        self.profile_dropdown.configure(values=list(profiles))

    def entry_changed(self, text):
        self._post(self._set_entry, text)

    def _set_entry(self, text):
        self.entry.delete(0, "end")
        if text:
            self.entry.insert(0, text)

    def get_entry(self):
        return self.entry.get()

    def selection_changed(self, tag):
        self._post(self._apply_selection, tag)

    def _apply_selection(self, tag):
        self.config_list.selected_tag = tag
        self.config_list.update_colors()

    def running_changed(self, tag):
        self._post(self._apply_running, tag)

    def _apply_running(self, tag):
        self.config_list.active_tag = tag
        self.config_list.update_colors()
        if tag:
            self.btn_run.configure(text="Остановить конфиг", fg_color=GREEN_BTN, hover_color=GREEN_HOVER)
        else:
            self.btn_run.configure(text="Запустить конфиг", fg_color=BLUE_BTN, hover_color=BLUE_HOVER)

    def proxy_changed(self, enabled):
        self._post(self._apply_proxy, enabled)

    def _apply_proxy(self, enabled):
        if enabled:
            self.btn_proxy.configure(text="Выключить системный прокси", fg_color=ORANGE_BTN, hover_color=ORANGE_HOVER)
        else:
            self.btn_proxy.configure(text="Включить системный прокси", fg_color=BLUE_BTN, hover_color=BLUE_HOVER)

    def ping_updated(self, tag, text):
        self._post(self.config_list.update_ping, tag, text)

    def update_available(self, version, url):
        self._post(self._add_update_button, version, url)

    def _add_update_button(self, version, url):
        if self._update_button is not None:
            return
        self._update_button = ctk.CTkButton(
            self.frame_links,
            text="Обновить до {}".format(version),
            fg_color="#F39C12",
            hover_color="#D68910",
            text_color="white",
            height=22,
            font=("Arial", 11, "bold"),
            command=lambda: self._start_update(url, version),
        )
        self._update_button.pack(side="right", padx=5)
        ToolTip(self._update_button, "Нажмите для автоматического обновления на версию {}".format(version))

    def request_quit(self):
        self._post(lambda: self.root.after(100, self.actual_quit))

    # ------------------------------------------------------------------ действия UI
    def _keypress(self, event):
        action = shortcut_for_event(event)
        if action == "paste":
            self._paste_and_add()
        elif action == "copy":
            cmd_copy(self.root)
        elif action == "cut":
            cmd_cut(self.root)
        elif action == "select_all":
            cmd_select_all(self.root)

    def _on_return(self, event):
        if self.root.focus_get() is self.entry:
            self.controller.add_from_url()
        else:
            self.controller.run_selected()

    def _paste_and_add(self):
        try:
            clip = self.root.clipboard_get()
            self._set_entry(clip.strip())
            self.controller.add_from_url()
        except Exception:
            logger.debug("Буфер обмена пуст или недоступен")

    def _toggle_startup(self):
        self.controller.set_autostart(bool(self.startup_var.get()))

    def _add_profile(self):
        dialog = ctk.CTkInputDialog(text="Имя нового профиля:", title="Создать профиль")
        name = dialog.get_input()
        if name is not None:
            self.controller.add_profile(name)

    def _show_context_menu(self, event, tag):
        self.context_menu.tk_popup(event.x_root, event.y_root)

    def _on_context_ping(self):
        tag = self.controller.selected_tag
        if not tag:
            return

        def task():
            res_str, check_type, auto_off = self.controller.ping_one(tag)

            def update():
                self.config_list.update_ping(tag, res_str)
                if auto_off:
                    self.log("{}: замер доступен при запуске".format(tag), "#BDC3C7")
                else:
                    self.log("[{}] {}: {}".format(check_type, tag, res_str))
                self.root.after(15000, lambda: self.config_list.update_ping(tag, ""))

            self._post(update)

        threading.Thread(target=task, daemon=True).start()

    def _on_context_delete(self):
        tag = self.controller.selected_tag
        if tag:
            self.controller.delete_config(tag)

    def _on_ping_all_click(self):
        tags = self.config_list.get_all_tags()
        if not tags:
            self.log("Список серверов пуст", "#F39C12")
            return
        self.btn_ping_all.configure(state="disabled", text="Замер...")
        self.log("Замер задержки серверов (TLS/HTTP)...")

        def task():
            ms_by_tag, valid, total = self.controller.ping_all(tags)

            def update():
                for tag in tags:
                    ms = ms_by_tag.get(tag, -1)
                    if tag == AUTO_CONFIG_TAG and ms < 0:
                        res_str = "—"
                    else:
                        res_str = "{} ms".format(ms) if ms >= 0 else "Ошибка"
                    self.config_list.update_ping(tag, res_str)
                self.btn_ping_all.configure(state="normal", text="Пинг")
                self.log(
                    "Проверка завершена. Доступно: {} из {}".format(valid, total),
                    "#2ECC71" if valid else "#E74C3C",
                )
                self.root.after(15000, lambda: [self.config_list.update_ping(t, "") for t in tags])

            self._post(update)

        threading.Thread(target=task, daemon=True).start()

    def _open_folder(self, path):
        try:
            path = os.path.abspath(path)
            if not os.path.exists(path):
                return
            if sys.platform == "win32":
                os.startfile(path)
            else:
                opener = "open" if sys.platform == "darwin" else "xdg-open"
                subprocess.Popen([opener, path])
        except Exception as exc:
            self.log("Не удалось открыть папку: {}".format(exc), "#E74C3C")

    def _open_exe_folder(self):
        self._open_folder(os.path.dirname(get_executable_path()))

    def _open_configs_folder(self):
        """Открывает папку активного профиля с <tag>.json, links.json, state.json."""
        self._open_folder(self.controller.store.profile_dir)

    def _check_updates_clicked(self):
        threading.Thread(
            target=lambda: self.controller.check_for_update(manual=True), daemon=True
        ).start()

    def _get_path_tooltip(self):
        exe_path = get_executable_path()
        return "Исполняемый файл:\n{}\n\n(Нажмите, чтобы открыть папку с программой)".format(exe_path)

    # ------------------------------------------------------------------ таймеры
    def _schedule_timers(self):
        self.root.after(3000, self._check_update)
        self.root.after(10000, self._tick_auto_update)
        if self.controller.need_post_update_refresh:
            self.root.after(2500, self.controller.try_post_update_refresh)

    def _check_update(self):
        threading.Thread(target=self.controller.check_for_update, daemon=True).start()

    def _tick_auto_update(self):
        try:
            self.controller.check_auto_update()
        except Exception:
            logger.exception("Ошибка в таймере автообновления")
        finally:
            self.root.after(60000, self._tick_auto_update)

    def _start_update(self, url, version):
        threading.Thread(
            target=self.controller.download_and_install_update, args=(url, version), daemon=True
        ).start()

    # ------------------------------------------------------------------ трей / закрытие
    def _setup_tray(self):
        try:
            image = Image.open(self._asset("icon.ico"))
            menu = pystray.Menu(
                tray_item("Развернуть", self._tray_show, default=True),
                tray_item("Выход", self._tray_quit),
            )
            self.tray_icon = pystray.Icon(APP_NAME, image, APP_NAME, menu)
            threading.Thread(target=self.tray_icon.run, daemon=True).start()
        except Exception:
            logger.exception("Не удалось запустить трей")
            self.tray_icon = None

    def _tray_show(self, icon=None, item=None):
        self._post(self.restore_window)

    def _tray_quit(self, icon=None, item=None):
        if icon is not None:
            try:
                icon.stop()
            except Exception:
                pass
        self._post(lambda: self.root.after(0, self.actual_quit))

    def restore_window(self):
        try:
            self.root.deiconify()
        except Exception:
            pass
        try:
            self.root.wm_state("normal")
        except Exception:
            pass
        try:
            self.root.attributes("-topmost", True)
            self.root.attributes("-topmost", False)
        except Exception:
            pass
        try:
            self.root.focus_force()
        except Exception:
            pass

    def on_closing(self):
        if HAS_TRAY and self.tray_icon is not None:
            self.root.withdraw()
        else:
            self.actual_quit()

    def actual_quit(self):
        try:
            self.controller.quit()
        except Exception:
            logger.exception("Ошибка при выходе")
        try:
            if self.tray_icon is not None:
                self.tray_icon.stop()
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass
        os._exit(0)

    def _install_shutdown_handler(self):
        if sys.platform != "win32":
            return
        try:
            import win32api
            import win32con

            def handler(ctrl_type):
                if ctrl_type in (win32con.CTRL_SHUTDOWN_EVENT, win32con.CTRL_LOGOFF_EVENT):
                    self.actual_quit()
                    return True
                return False

            win32api.SetConsoleCtrlHandler(handler, True)
        except Exception:
            pass

    # ------------------------------------------------------------------ входящие ссылки
    def process_incoming(self, message):
        try:
            self.restore_window()
        except Exception:
            pass
        if message and message != "WAKEUP":
            self._set_entry(message)
            self.controller.add_from_url(message)

    def start(self):
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.root.mainloop()
