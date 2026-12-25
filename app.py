import ctypes
import ctypes.wintypes
import json
import os
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

# --- Windows hotkey constants ---
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
PM_REMOVE = 0x0001

user32 = ctypes.windll.user32

APP_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(APP_DIR, "config.json")

# Virtual-key codes for A-Z and 0-9
VK_MAP = {}
for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    VK_MAP[c] = ord(c)
for c in "0123456789":
    VK_MAP[c] = ord(c)

# Themes
LIGHT = {
    "name": "light",
    "bg": "#F5F6FA",
    "surface": "#FFFFFF",
    "surface_alt": "#EEF1F6",
    "fg": "#1F2430",
    "muted": "#5C6575",
    "accent": "#3A7BFF",
    "accent_fg": "#FFFFFF",
    "accent_hover": "#2F67D6",
    "danger": "#E05252",
    "danger_fg": "#FFFFFF",
    "border": "#D8DEE8",
    "entry_bg": "#FFFFFF",
    "entry_fg": "#1F2430",
    "select_bg": "#DCE8FF",
    "select_fg": "#1F2430",
    "badge_bg": "#E8F0FF",
    "badge_fg": "#2F67D6",
    "switch_off": "#C7CFDB",
    "switch_on": "#3A7BFF",
}
DARK = {
    "name": "dark",
    "bg": "#171A21",
    "surface": "#1F2430",
    "surface_alt": "#262C3A",
    "fg": "#E8ECF3",
    "muted": "#A6B0C2",
    "accent": "#5B93FF",
    "accent_fg": "#FFFFFF",
    "accent_hover": "#4A7FE3",
    "danger": "#E06A6A",
    "danger_fg": "#FFFFFF",
    "border": "#343C4D",
    "entry_bg": "#262C3A",
    "entry_fg": "#E8ECF3",
    "select_bg": "#33415E",
    "select_fg": "#E8ECF3",
    "badge_bg": "#2A3550",
    "badge_fg": "#8BB0FF",
    "switch_off": "#4A5366",
    "switch_on": "#5B93FF",
}


def load_config():
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return {"dark_mode": False, "hotkeys": {}}
            data.setdefault("dark_mode", False)
            data.setdefault("hotkeys", {})
            if not isinstance(data["hotkeys"], dict):
                data["hotkeys"] = {}
            return data
        except Exception:
            return {"dark_mode": False, "hotkeys": {}}
    return {"dark_mode": False, "hotkeys": {}}


def save_config(config):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def normalize_key(key):
    key = (key or "").strip().upper()
    if len(key) == 1 and key in VK_MAP:
        return key
    return ""


def friendly_name(path):
    name = os.path.basename(path)
    if not name:
        return path
    root, _ = os.path.splitext(name)
    return root.replace("-", " ").replace("_", " ").strip() or name


class HotkeyApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Atajos rápidos - Ctrl+Shift + tecla")
        self.root.geometry("820x560")
        self.root.minsize(720, 480)

        self.config = load_config()
        self.theme = DARK if self.config.get("dark_mode") else LIGHT
        self.hotkey_ids = {}  # id -> key
        self.next_id = 1
        self._msg = ctypes.wintypes.MSG()

        self._build_ui()
        self.apply_theme()
        self.refresh_list()
        self.register_all_hotkeys()
        self.root.after(60, self._poll_hotkeys)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        # Icon-like feel: center window
        self.root.update_idletasks()
        self._center_window()

    def _center_window(self):
        w = self.root.winfo_width()
        h = self.root.winfo_height()
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 3)
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    # ---------- UI ----------
    def _build_ui(self):
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)

        # Header
        self.header = tk.Frame(self.root, padx=24, pady=18)
        self.header.grid(row=0, column=0, sticky="ew")
        self.header.columnconfigure(1, weight=1)

        title_wrap = tk.Frame(self.header)
        title_wrap.grid(row=0, column=0, sticky="w")

        self.title_label = tk.Label(
            title_wrap,
            text="Atajos de teclado",
            font=("Segoe UI", 20, "bold"),
            anchor="w",
        )
        self.title_label.pack(anchor="w")

        self.subtitle_label = tk.Label(
            title_wrap,
            text="Abre tus aplicaciones al instante con Ctrl + Shift + una tecla.",
            font=("Segoe UI", 10),
            anchor="w",
        )
        self.subtitle_label.pack(anchor="w", pady=(4, 0))

        # Dark mode toggle
        toggle_wrap = tk.Frame(self.header)
        toggle_wrap.grid(row=0, column=2, sticky="e")

        self.mode_label = tk.Label(
            toggle_wrap, text="Modo oscuro", font=("Segoe UI", 10, "bold")
        )
        self.mode_label.pack(side="left", padx=(0, 10))

        self.mode_switch = tk.Canvas(
            toggle_wrap, width=52, height=28, highlightthickness=0, bd=0, cursor="hand2"
        )
        self.mode_switch.pack(side="left")
        self.mode_switch.bind("<Button-1>", lambda e: self.toggle_dark_mode())

        # Main card
        self.main = tk.Frame(self.root, padx=24, pady=0)
        self.main.grid(row=1, column=0, sticky="nsew")
        self.main.columnconfigure(0, weight=1)
        self.main.rowconfigure(1, weight=1)

        # Add form card
        self.form_card = tk.Frame(self.main, padx=18, pady=16)
        self.form_card.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        for i in range(6):
            self.form_card.columnconfigure(i, weight=0)
        self.form_card.columnconfigure(4, weight=1)

        self.form_title = tk.Label(
            self.form_card,
            text="Nuevo atajo",
            font=("Segoe UI", 11, "bold"),
        )
        self.form_title.grid(row=0, column=0, columnspan=6, sticky="w", pady=(0, 10))

        self.key_label = tk.Label(self.form_card, text="Tecla", font=("Segoe UI", 9))
        self.key_label.grid(row=1, column=0, sticky="w")

        self.key_var = tk.StringVar()
        self.key_entry = tk.Entry(
            self.form_card,
            textvariable=self.key_var,
            width=6,
            font=("Segoe UI", 11),
            justify="center",
        )
        self.key_entry.grid(row=2, column=0, sticky="w", padx=(0, 12))
        self.key_entry.bind("<KeyRelease>", self._limit_key_input)

        self.plus_label = tk.Label(
            self.form_card, text="Ctrl + Shift +", font=("Segoe UI", 10, "bold")
        )
        self.plus_label.grid(row=2, column=1, sticky="w", padx=(0, 12))

        self.app_label = tk.Label(self.form_card, text="Aplicación", font=("Segoe UI", 9))
        self.app_label.grid(row=1, column=2, sticky="w")

        self.app_var = tk.StringVar()
        self.app_entry = tk.Entry(
            self.form_card,
            textvariable=self.app_var,
            font=("Segoe UI", 10),
        )
        self.app_entry.grid(row=2, column=2, columnspan=2, sticky="ew", padx=(0, 8))

        self.browse_btn = tk.Button(
            self.form_card,
            text="Buscar...",
            command=self.browse_app,
            font=("Segoe UI", 9),
            padx=12,
            pady=6,
            relief="flat",
            cursor="hand2",
        )
        self.browse_btn.grid(row=2, column=4, sticky="w", padx=(0, 8))

        self.add_btn = tk.Button(
            self.form_card,
            text="Guardar atajo",
            command=self.add_or_update_hotkey,
            font=("Segoe UI", 9, "bold"),
            padx=14,
            pady=6,
            relief="flat",
            cursor="hand2",
        )
        self.add_btn.grid(row=2, column=5, sticky="w")

        self.hint_label = tk.Label(
            self.form_card,
            text="Consejo: escribe una letra (ej. N) y elige el programa (.exe o acceso directo).",
            font=("Segoe UI", 9),
            anchor="w",
        )
        self.hint_label.grid(row=3, column=0, columnspan=6, sticky="w", pady=(10, 0))

        # List card
        self.list_card = tk.Frame(self.main, padx=18, pady=16)
        self.list_card.grid(row=1, column=0, sticky="nsew")
        self.list_card.columnconfigure(0, weight=1)
        self.list_card.rowconfigure(1, weight=1)

        list_header = tk.Frame(self.list_card)
        list_header.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        list_header.columnconfigure(0, weight=1)

        self.list_title = tk.Label(
            list_header,
            text="Tus atajos",
            font=("Segoe UI", 11, "bold"),
        )
        self.list_title.grid(row=0, column=0, sticky="w")

        self.count_label = tk.Label(
            list_header, text="0 atajos", font=("Segoe UI", 9)
        )
        self.count_label.grid(row=0, column=1, sticky="e")

        # Treeview
        tree_wrap = tk.Frame(self.list_card)
        tree_wrap.grid(row=1, column=0, sticky="nsew")
        tree_wrap.columnconfigure(0, weight=1)
        tree_wrap.rowconfigure(0, weight=1)

        columns = ("key", "app", "path")
        self.tree = ttk.Treeview(
            tree_wrap, columns=columns, show="headings", selectmode="browse", height=10
        )
        self.tree.heading("key", text="Atajo")
        self.tree.heading("app", text="Aplicación")
        self.tree.heading("path", text="Ruta / comando")
        self.tree.column("key", width=140, anchor="center", stretch=False)
        self.tree.column("app", width=200, anchor="w", stretch=False)
        self.tree.column("path", width=360, anchor="w", stretch=True)
        self.tree.grid(row=0, column=0, sticky="nsew")
        self.tree.bind("<<TreeviewSelect>>", self.on_select)

        self.scrollbar = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.tree.yview)
        self.scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=self.scrollbar.set)

        # Action buttons
        actions = tk.Frame(self.list_card)
        actions.grid(row=2, column=0, sticky="ew", pady=(12, 0))
        actions.columnconfigure(2, weight=1)

        self.delete_btn = tk.Button(
            actions,
            text="Eliminar seleccionado",
            command=self.delete_selected,
            font=("Segoe UI", 9),
            padx=12,
            pady=6,
            relief="flat",
            cursor="hand2",
        )
        self.delete_btn.grid(row=0, column=0, padx=(0, 8))

        self.run_btn = tk.Button(
            actions,
            text="Probar atajo",
            command=self.run_selected,
            font=("Segoe UI", 9),
            padx=12,
            pady=6,
            relief="flat",
            cursor="hand2",
        )
        self.run_btn.grid(row=0, column=1, padx=(0, 8))

        self.reset_btn = tk.Button(
            actions,
            text="Resetear todo",
            command=self.reset_all,
            font=("Segoe UI", 9, "bold"),
            padx=12,
            pady=6,
            relief="flat",
            cursor="hand2",
        )
        self.reset_btn.grid(row=0, column=3, sticky="e")

        # Status bar
        self.status_bar = tk.Frame(self.root, padx=24, pady=10)
        self.status_bar.grid(row=2, column=0, sticky="ew")
        self.status_label = tk.Label(
            self.status_bar,
            text="Listo. Los atajos funcionan incluso con esta ventana minimizada.",
            font=("Segoe UI", 9),
            anchor="w",
        )
        self.status_label.pack(fill="x")

    def _limit_key_input(self, _event=None):
        val = self.key_var.get().upper()
        # keep only last valid char
        filtered = "".join(ch for ch in val if ch in VK_MAP)
        if len(filtered) > 1:
            filtered = filtered[-1]
        if filtered != self.key_var.get():
            self.key_var.set(filtered)

    # ---------- Theme ----------
    def apply_theme(self):
        t = self.theme
        self.root.configure(bg=t["bg"])
        for frame in (self.header, self.main, self.status_bar):
            frame.configure(bg=t["bg"])

        # header
        for w in (self.title_label, self.subtitle_label):
            w.configure(bg=t["bg"], fg=t["fg"] if w == self.title_label else t["muted"])
        # toggle area
        for w in (self.mode_label,):
            w.configure(bg=t["bg"], fg=t["fg"])
        # find toggle_wrap parent frame
        toggle_wrap = self.mode_label.master
        toggle_wrap.configure(bg=t["bg"])
        title_wrap = self.title_label.master
        title_wrap.configure(bg=t["bg"])

        # cards
        for card in (self.form_card, self.list_card):
            card.configure(bg=t["surface"], highlightthickness=1, highlightbackground=t["border"])

        for lbl in (self.form_title, self.list_title, self.key_label, self.app_label,
                    self.plus_label, self.hint_label, self.count_label):
            lbl.configure(bg=t["surface"], fg=t["fg"] if lbl in (self.form_title, self.list_title, self.plus_label) else t["muted"])

        for entry in (self.key_entry, self.app_entry):
            entry.configure(
                bg=t["entry_bg"],
                fg=t["entry_fg"],
                insertbackground=t["fg"],
                relief="flat",
                highlightthickness=1,
                highlightbackground=t["border"],
                highlightcolor=t["accent"],
            )

        self._style_button(self.browse_btn, t["surface_alt"], t["fg"], t["border"])
        self._style_button(self.add_btn, t["accent"], t["accent_fg"], t["accent"])
        self._style_button(self.delete_btn, t["surface_alt"], t["fg"], t["border"])
        self._style_button(self.run_btn, t["surface_alt"], t["fg"], t["border"])
        self._style_button(self.reset_btn, t["danger"], t["danger_fg"], t["danger"])

        # list header/actions frames
        for fr in (self.list_title.master, self.delete_btn.master, self.tree.master):
            fr.configure(bg=t["surface"])

        self.status_bar.configure(bg=t["bg"])
        self.status_label.configure(bg=t["bg"], fg=t["muted"])

        self._style_treeview()
        self._draw_switch()

    def _style_button(self, btn, bg, fg, border):
        btn.configure(
            bg=bg,
            fg=fg,
            activebackground=bg,
            activeforeground=fg,
            highlightthickness=1,
            highlightbackground=border,
            bd=0,
        )

    def _style_treeview(self):
        t = self.theme
        style = ttk.Style(self.root)
        # use clam as a base that respects colors on Windows
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure(
            "Treeview",
            background=t["surface_alt"],
            fieldbackground=t["surface_alt"],
            foreground=t["fg"],
            bordercolor=t["border"],
            lightcolor=t["surface_alt"],
            darkcolor=t["surface_alt"],
            rowheight=32,
            font=("Segoe UI", 9),
        )
        style.configure(
            "Treeview.Heading",
            background=t["surface"],
            foreground=t["muted"],
            bordercolor=t["border"],
            font=("Segoe UI", 9, "bold"),
            relief="flat",
        )
        style.map(
            "Treeview",
            background=[("selected", t["select_bg"])],
            foreground=[("selected", t["select_fg"])],
        )
        style.map(
            "Treeview.Heading",
            background=[("active", t["surface_alt"])],
            foreground=[("active", t["fg"])],
        )
        style.configure(
            "Vertical.TScrollbar",
            background=t["surface_alt"],
            troughcolor=t["surface"],
            bordercolor=t["surface"],
            arrowcolor=t["muted"],
        )

    def _draw_switch(self):
        t = self.theme
        c = self.mode_switch
        c.delete("all")
        c.configure(bg=t["bg"])
        on = bool(self.config.get("dark_mode"))
        track = t["switch_on"] if on else t["switch_off"]
        # track
        c.create_oval(2, 2, 26, 26, fill=track, outline=track)
        c.create_oval(26, 2, 50, 26, fill=track, outline=track)
        c.create_rectangle(14, 2, 38, 26, fill=track, outline=track)
        # knob
        kx = 28 if on else 4
        c.create_oval(kx, 4, kx + 20, 24, fill="#FFFFFF", outline="#FFFFFF")

    def toggle_dark_mode(self):
        self.config["dark_mode"] = not self.config.get("dark_mode", False)
        self.theme = DARK if self.config["dark_mode"] else LIGHT
        save_config(self.config)
        self.apply_theme()
        state = "activado" if self.config["dark_mode"] else "desactivado"
        self.set_status(f"Modo oscuro {state}.")

    # ---------- Actions ----------
    def browse_app(self):
        path = filedialog.askopenfilename(
            title="Selecciona una aplicación",
            filetypes=[
                ("Aplicaciones y accesos directos", "*.exe *.lnk *.bat *.cmd *.url"),
                ("Todos los archivos", "*.*"),
            ],
        )
        if path:
            self.app_var.set(path)
            # if key empty, suggest from name
            if not self.key_var.get().strip():
                name = friendly_name(path)
                for ch in name.upper():
                    if ch in VK_MAP and ch not in self.config.get("hotkeys", {}):
                        self.key_var.set(ch)
                        break

    def add_or_update_hotkey(self):
        key = normalize_key(self.key_var.get())
        path = self.app_var.get().strip().strip('"')
        if not key:
            messagebox.showwarning(
                "Falta la tecla",
                "Escribe una letra o número para el atajo (por ejemplo: N).",
                parent=self.root,
            )
            self.key_entry.focus_set()
            return
        if not path:
            messagebox.showwarning(
                "Falta la aplicación",
                "Selecciona la aplicación o escribe la ruta/comando que quieres abrir.",
                parent=self.root,
            )
            self.app_entry.focus_set()
            return

        existing = self.config["hotkeys"].get(key)
        if existing and existing != path:
            replace = messagebox.askyesno(
                "Reemplazar atajo",
                f"La tecla {key} ya está asignada a:\n{existing}\n\n¿Quieres reemplazarla?",
                parent=self.root,
            )
            if not replace:
                return

        # Unregister old binding for this key if present
        self._unregister_key(key)

        self.config["hotkeys"][key] = path
        save_config(self.config)
        ok = self._register_key(key)
        self.refresh_list()
        self.select_key(key)
        self.key_var.set("")
        self.app_var.set("")
        if ok:
            self.set_status(f"Atajo guardado: Ctrl + Shift + {key} → {friendly_name(path)}")
        else:
            self.set_status(
                f"Atajo guardado, pero no se pudo registrar Ctrl + Shift + {key}. Puede estar en uso por otra app."
            )

    def delete_selected(self):
        key = self._selected_key()
        if not key:
            messagebox.showinfo("Selecciona un atajo", "Elige un atajo de la lista para eliminarlo.", parent=self.root)
            return
        path = self.config["hotkeys"].get(key, "")
        if not messagebox.askyesno(
            "Eliminar atajo",
            f"¿Eliminar el atajo Ctrl + Shift + {key}?\n\n{path}",
            parent=self.root,
        ):
            return
        self._unregister_key(key)
        self.config["hotkeys"].pop(key, None)
        save_config(self.config)
        self.refresh_list()
        self.set_status(f"Atajo Ctrl + Shift + {key} eliminado.")

    def run_selected(self):
        key = self._selected_key()
        if not key:
            messagebox.showinfo("Selecciona un atajo", "Elige un atajo de la lista para probarlo.", parent=self.root)
            return
        self.launch_for_key(key)

    def reset_all(self):
        if not self.config.get("hotkeys") and not self.config.get("dark_mode"):
            messagebox.showinfo("Nada que resetear", "La configuración ya está en su estado inicial.", parent=self.root)
            return
        if not messagebox.askyesno(
            "Resetear todo",
            "Esto eliminará todos los atajos y restaurará el tema claro.\n\n¿Quieres continuar?",
            icon="warning",
            parent=self.root,
        ):
            return
        self.unregister_all_hotkeys()
        self.config = {"dark_mode": False, "hotkeys": {}}
        save_config(self.config)
        self.theme = LIGHT
        self.key_var.set("")
        self.app_var.set("")
        self.apply_theme()
        self.refresh_list()
        self.set_status("Configuración restablecida.")

    def on_select(self, _event=None):
        key = self._selected_key()
        if not key:
            return
        path = self.config["hotkeys"].get(key, "")
        self.key_var.set(key)
        self.app_var.set(path)

    def _selected_key(self):
        sel = self.tree.selection()
        if not sel:
            return ""
        values = self.tree.item(sel[0], "values")
        if not values:
            return ""
        # value is like "Ctrl + Shift + N"
        label = str(values[0])
        key = label.replace("Ctrl + Shift +", "").strip().upper()
        return key if key in self.config.get("hotkeys", {}) else ""

    def select_key(self, key):
        for item in self.tree.get_children():
            values = self.tree.item(item, "values")
            if values and str(values[0]).endswith(f" {key}"):
                self.tree.selection_set(item)
                self.tree.see(item)
                return

    def refresh_list(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        items = sorted(self.config.get("hotkeys", {}).items(), key=lambda kv: kv[0])
        for key, path in items:
            self.tree.insert(
                "",
                "end",
                values=(f"Ctrl + Shift + {key}", friendly_name(path), path),
            )
        n = len(items)
        self.count_label.configure(text=f"{n} atajo" if n == 1 else f"{n} atajos")

    def set_status(self, text):
        self.status_label.configure(text=text)

    # ---------- Hotkey registration ----------
    def register_all_hotkeys(self):
        self.unregister_all_hotkeys()
        failed = []
        for key in sorted(self.config.get("hotkeys", {}).keys()):
            if not self._register_key(key):
                failed.append(key)
        if failed:
            self.set_status(
                "Algunos atajos no se pudieron registrar (pueden estar en uso): "
                + ", ".join(f"Ctrl+Shift+{k}" for k in failed)
            )

    def _register_key(self, key):
        key = normalize_key(key)
        if not key or key in self.hotkey_ids.values():
            # already registered
            return True
        vk = VK_MAP.get(key)
        if not vk:
            return False
        hotkey_id = self.next_id
        self.next_id += 1
        ok = user32.RegisterHotKey(None, hotkey_id, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, vk)
        if ok:
            self.hotkey_ids[hotkey_id] = key
            return True
        else:
            return False

    def _unregister_key(self, key):
        key = normalize_key(key)
        to_remove = [hid for hid, k in self.hotkey_ids.items() if k == key]
        for hid in to_remove:
            try:
                user32.UnregisterHotKey(None, hid)
            except Exception:
                pass
            self.hotkey_ids.pop(hid, None)

    def unregister_all_hotkeys(self):
        for hid in list(self.hotkey_ids.keys()):
            try:
                user32.UnregisterHotKey(None, hid)
            except Exception:
                pass
        self.hotkey_ids.clear()

    def _poll_hotkeys(self):
        # Drain WM_HOTKEY messages from the thread queue
        try:
            while user32.PeekMessageW(ctypes.byref(self._msg), None, WM_HOTKEY, WM_HOTKEY, PM_REMOVE):
                hotkey_id = int(self._msg.wParam)
                key = self.hotkey_ids.get(hotkey_id)
                if key:
                    self.launch_for_key(key)
        except Exception:
            # Never crash the UI because of a polling issue
            pass
        finally:
            if self.root.winfo_exists():
                self.root.after(60, self._poll_hotkeys)

    def launch_for_key(self, key):
        path = self.config.get("hotkeys", {}).get(key)
        if not path:
            self.set_status(f"No hay aplicación asignada a Ctrl + Shift + {key}.")
            return
        try:
            self._launch_path(path)
            self.set_status(f"Abriendo: {friendly_name(path)} (Ctrl + Shift + {key})")
        except Exception as e:
            messagebox.showerror(
                "No se pudo abrir",
                f"No se pudo abrir la aplicación asignada a Ctrl + Shift + {key}.\n\nRuta: {path}\n\nDetalle: {e}",
                parent=self.root,
            )
            self.set_status(f"Error al abrir el atajo Ctrl + Shift + {key}.")

    def _launch_path(self, path):
        # Support quoted paths with arguments
        path = os.path.expandvars(os.path.expanduser(path))
        if os.path.exists(path):
            os.startfile(path)  # type: ignore[attr-defined]
            return
        # If not a plain file, try as a command (e.g. "notepad.exe" or command with args)
        subprocess.Popen(path, shell=True)

    def on_close(self):
        self.unregister_all_hotkeys()
        self.root.destroy()


def main():
    # Single-instance guard (best-effort)
    root = tk.Tk()
    # Set app id for Windows taskbar grouping (nice to have)
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("opencode.atajos.teclado")
    except Exception:
        pass

    # Optional: set DPI awareness for crisp text
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

    app = HotkeyApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
