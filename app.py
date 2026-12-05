#!/usr/bin/env python3
import os
import socket
import subprocess
import threading
import time
import webbrowser
import tkinter as tk
from tkinter import ttk, messagebox

import versions

# The privileged helper lives next to this file, so the repo can sit anywhere.
# Its exact path must match the sudoers rule (see README).
BACKEND = os.path.join(os.path.dirname(os.path.realpath(__file__)), "ai_backend.sh")
# Stock theme icon, also used by the .desktop launcher, so the dock and the
# app grid show the same picture.
ICON_NAME = "utilities-system-monitor"
ICON_THEMES = ["Yaru", "Adwaita", "hicolor", "HighContrast"]
# Window class; must match StartupWMClass in the .desktop entry so the dock
# groups the window under the launcher and shows its icon.
WM_CLASS = "ai-control-panel"

def run_cmd(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)

def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"

class AIControlApp(tk.Tk):
    def __init__(self):
        super().__init__(className=WM_CLASS)
        self.title("Local AI & Docker Control Panel")
        self.set_icon()
        # No fixed size: the window grows to fit its widest content (the
        # Software & Updates table), whatever the font size/scaling.
        self.resizable(False, False)
        self.configure(bg="#1e1e2e")

        self.local_ip = get_local_ip()
        self.busy = False

        self.sw_rows = {}
        self.sw_checking = False
        self.check_buttons = []
        self.checked_labels = []
        self.table_notes = []
        self.webui_state = "unknown"

        self.setup_styles()
        self.build_ui()
        self.fit_window()
        self.refresh_status()
        self.refresh_versions()

    def fit_window(self):
        """Size the window to its content once, then keep it fixed.

        The tables have fixed column widths, so their natural width is known
        now; wrap the notes to it and lock the size so later status messages
        can't stretch the window.
        """
        self.update_idletasks()
        for card, note in self.table_notes:
            note.config(wraplength=card.winfo_reqwidth() - 4)
        self.update_idletasks()
        self.geometry(f"{self.winfo_reqwidth()}x{self.winfo_reqheight()}")

    def set_icon(self):
        for theme in ICON_THEMES:
            files = [f"/usr/share/icons/{theme}/{n}x{n}/apps/{ICON_NAME}.png" for n in (256, 48, 32, 16)]
            files = [f for f in files if os.path.exists(f)]
            if not files:
                continue
            try:
                self._icons = [tk.PhotoImage(file=f) for f in files]
                self.iconphoto(True, *self._icons)
                return
            except tk.TclError:
                continue

    def setup_styles(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Card.TFrame", background="#2a2a3c", relief="flat")
        style.configure("Title.TLabel", background="#1e1e2e", foreground="#cdd6f4", font=("Ubuntu", 14, "bold"))
        style.configure("Sub.TLabel", background="#1e1e2e", foreground="#a6adc8", font=("Ubuntu", 9))
        style.configure("CardTitle.TLabel", background="#2a2a3c", foreground="#ffffff", font=("Ubuntu", 11, "bold"))
        style.configure("StatusOn.TLabel", background="#2a2a3c", foreground="#a6e3a1", font=("Ubuntu", 10, "bold"))
        style.configure("StatusOff.TLabel", background="#2a2a3c", foreground="#f38ba8", font=("Ubuntu", 10, "bold"))
        style.configure("Info.TLabel", background="#2a2a3c", foreground="#bac2de", font=("Ubuntu", 9))
        style.configure("TRadiobutton", background="#2a2a3c", foreground="#cdd6f4", font=("Ubuntu", 9))
        style.configure("TNotebook", background="#1e1e2e", borderwidth=0)
        style.configure("TNotebook.Tab", background="#2a2a3c", foreground="#cdd6f4", padding=(12, 4), font=("Ubuntu", 10))
        style.map("TNotebook.Tab", background=[("selected", "#45475a")])
        style.configure("Page.TFrame", background="#1e1e2e")
        style.configure("Head.TLabel", background="#2a2a3c", foreground="#a6adc8", font=("Ubuntu", 9, "bold"))
        style.configure("Warn.TLabel", background="#2a2a3c", foreground="#f9e2af", font=("Ubuntu", 9, "bold"))
        style.configure("Ok.TLabel", background="#2a2a3c", foreground="#a6e3a1", font=("Ubuntu", 9, "bold"))

    def build_ui(self):
        header = tk.Frame(self, bg="#1e1e2e")
        header.pack(fill="x", padx=20, pady=(15, 10))

        ttk.Label(header, text="Local AI Server Control", style="Title.TLabel").pack(anchor="w")
        ttk.Label(header, text=f"Host LAN IP: {self.local_ip}", style="Sub.TLabel").pack(anchor="w")

        # Footer status bar (packed first so it keeps its space at the bottom)
        self.footer_lbl = ttk.Label(self, text="Ready", style="Sub.TLabel")
        self.footer_lbl.pack(side="bottom", anchor="w", padx=20, pady=10)

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=12)
        services = ttk.Frame(self.notebook, style="Page.TFrame", padding=(0, 6))
        software = ttk.Frame(self.notebook, style="Page.TFrame", padding=(0, 6))
        devtools = ttk.Frame(self.notebook, style="Page.TFrame", padding=(0, 6))
        self.notebook.add(services, text="Services")
        self.notebook.add(software, text="Software & Updates")
        self.notebook.add(devtools, text="Dev Tools")
        self.build_software_tab(
            software, versions.SOFTWARE,
            "Auto-update = kept current by Ubuntu's unattended-upgrades (daily). "
            "Hover a row for details. Apps are installed from their official apt "
            "repos where one exists, so Ubuntu's Software Updater handles them too.")
        self.build_software_tab(
            devtools, versions.DEV_TOOLS,
            "Common development tools, installed as Ubuntu packages (GitHub CLI from "
            "GitHub's official repo). Security fixes install automatically; other "
            "updates show here and in Software Updater. Hover a row for details.")

        # --- DOCKER CARD ---
        self.docker_card = ttk.Frame(services, style="Card.TFrame", padding=12)
        self.docker_card.pack(fill="x", padx=8, pady=6)

        top_d = tk.Frame(self.docker_card, bg="#2a2a3c")
        top_d.pack(fill="x")
        ttk.Label(top_d, text="Docker Engine", style="CardTitle.TLabel").pack(side="left")
        self.docker_status = ttk.Label(top_d, text="Checking...", style="Info.TLabel")
        self.docker_status.pack(side="left", padx=12)

        self.btn_docker_stop = tk.Button(top_d, text="Stop", bg="#f38ba8", fg="#11111b", relief="flat", width=7,
                                         command=lambda: self.exec_backend(["docker-stop"]))
        self.btn_docker_stop.pack(side="right", padx=3)
        self.btn_docker_start = tk.Button(top_d, text="Start", bg="#a6e3a1", fg="#11111b", relief="flat", width=7,
                                          command=lambda: self.exec_backend(["docker-start"]))
        self.btn_docker_start.pack(side="right", padx=3)

        # --- OLLAMA CARD ---
        self.ollama_card = ttk.Frame(services, style="Card.TFrame", padding=12)
        self.ollama_card.pack(fill="x", padx=8, pady=6)

        top_o = tk.Frame(self.ollama_card, bg="#2a2a3c")
        top_o.pack(fill="x")
        ttk.Label(top_o, text="Ollama Service", style="CardTitle.TLabel").pack(side="left")
        self.ollama_status = ttk.Label(top_o, text="Checking...", style="Info.TLabel")
        self.ollama_status.pack(side="left", padx=12)

        self.btn_ollama_stop = tk.Button(top_o, text="Stop", bg="#f38ba8", fg="#11111b", relief="flat", width=7,
                                         command=lambda: self.exec_backend(["ollama-stop"]))
        self.btn_ollama_stop.pack(side="right", padx=3)
        self.btn_ollama_start = tk.Button(top_o, text="Start", bg="#a6e3a1", fg="#11111b", relief="flat", width=7,
                                          command=lambda: self.exec_backend(["ollama-start"]))
        self.btn_ollama_start.pack(side="right", padx=3)

        net_o = tk.Frame(self.ollama_card, bg="#2a2a3c")
        net_o.pack(fill="x", pady=(8, 0))
        self.ollama_net_var = tk.StringVar(value="local")
        ttk.Radiobutton(net_o, text="Local Only (127.0.0.1:11434)", variable=self.ollama_net_var, value="local",
                        command=lambda: self.exec_backend(["ollama-net", "local"])).pack(side="left", padx=(0, 15))
        ttk.Radiobutton(net_o, text="Full Network (0.0.0.0:11434)", variable=self.ollama_net_var, value="network",
                        command=lambda: self.exec_backend(["ollama-net", "network"])).pack(side="left")

        # --- OPEN WEBUI CARD ---
        self.webui_card = ttk.Frame(services, style="Card.TFrame", padding=12)
        self.webui_card.pack(fill="x", padx=8, pady=6)

        top_w = tk.Frame(self.webui_card, bg="#2a2a3c")
        top_w.pack(fill="x")
        ttk.Label(top_w, text="Open WebUI", style="CardTitle.TLabel").pack(side="left")
        self.webui_status = ttk.Label(top_w, text="Checking...", style="Info.TLabel")
        self.webui_status.pack(side="left", padx=12)

        self.btn_webui_stop = tk.Button(top_w, text="Stop", bg="#f38ba8", fg="#11111b", relief="flat", width=7,
                                        command=lambda: self.exec_backend(["webui-stop"]))
        self.btn_webui_stop.pack(side="right", padx=3)
        self.btn_webui_start = tk.Button(top_w, text="Start", bg="#a6e3a1", fg="#11111b", relief="flat", width=7,
                                         command=lambda: self.exec_backend(["webui-start"]))
        self.btn_webui_start.pack(side="right", padx=3)
        self.btn_webui_open = tk.Button(top_w, text="Open UI", bg="#89b4fa", fg="#11111b", relief="flat", width=8,
                                        command=lambda: webbrowser.open("http://localhost:3000"))
        self.btn_webui_open.pack(side="right", padx=3)

        net_w = tk.Frame(self.webui_card, bg="#2a2a3c")
        net_w.pack(fill="x", pady=(8, 0))
        self.webui_net_var = tk.StringVar(value="local")
        ttk.Radiobutton(net_w, text="Local Only (127.0.0.1:3000)", variable=self.webui_net_var, value="local",
                        command=lambda: self.exec_backend(["webui-net", "local"])).pack(side="left", padx=(0, 15))
        ttk.Radiobutton(net_w, text="Full Network (0.0.0.0:3000)", variable=self.webui_net_var, value="network",
                        command=lambda: self.exec_backend(["webui-net", "network"])).pack(side="left")

    # ------------------------------------------- Software & Dev Tools tabs ----

    def build_software_tab(self, page, items, note_text):
        """A table of installable items with versions, auto-update and actions."""
        card = ttk.Frame(page, style="Card.TFrame", padding=12)
        card.pack(fill="x", padx=8, pady=6)

        cols = ["Software", "Installed", "Latest", "Auto-update", ""]
        for c, title in enumerate(cols):
            ttk.Label(card, text=title, style="Head.TLabel").grid(row=0, column=c, sticky="w", padx=4, pady=(0, 6))
        # Fixed widths (in characters) so names and versions are never cut off
        # and the table doesn't jump around when versions arrive. Versions are
        # shown short ("29.1.3"); hover for the full package version.
        col_chars = {0: 19, 1: 16, 2: 16, 3: 6}

        for r, item in enumerate(items, start=1):
            key = item["key"]
            name = ttk.Label(card, text=item["name"], style="CardTitle.TLabel", width=col_chars[0])
            name.grid(row=r, column=0, sticky="w", padx=4, pady=4)
            inst = ttk.Label(card, text="…", style="Info.TLabel", width=col_chars[1])
            inst.grid(row=r, column=1, sticky="w", padx=4)
            latest = ttk.Label(card, text="…", style="Info.TLabel", width=col_chars[2])
            latest.grid(row=r, column=2, sticky="w", padx=4)
            auto = ttk.Label(card, text="…", style="Info.TLabel", width=col_chars[3])
            auto.grid(row=r, column=3, sticky="w", padx=4)
            for w in (name, inst, latest, auto):
                w.bind("<Enter>", lambda e, k=key: self.show_detail(k))
                w.bind("<Leave>", lambda e: self.footer_lbl.config(text="Ready") if not self.busy else None)

            btns = tk.Frame(card, bg="#2a2a3c")
            btns.grid(row=r, column=4, sticky="e", padx=4)
            action = tk.Button(btns, text="…", bg="#45475a", fg="#11111b", relief="flat", width=8,
                               state="disabled", command=lambda it=item: self.software_action(it))
            action.pack(side="right", padx=2)
            launch = None
            if item.get("launch"):
                launch = tk.Button(btns, text="Open", bg="#89b4fa", fg="#11111b", relief="flat", width=5,
                                   command=lambda cmd=item["launch"]: self.launch_app(cmd))
                launch.pack(side="right", padx=2)
            self.sw_rows[key] = {"item": item, "installed": inst, "latest": latest, "auto": auto,
                                 "action": action, "launch": launch, "info": None}

        bar = tk.Frame(page, bg="#1e1e2e")
        bar.pack(fill="x", padx=8, pady=(6, 0))
        btn = tk.Button(bar, text="Check for updates", bg="#89b4fa", fg="#11111b", relief="flat",
                        command=self.check_for_updates)
        btn.pack(side="left")
        checked = ttk.Label(bar, text="", style="Sub.TLabel")
        checked.pack(side="left", padx=10)
        # Start narrow so the note never drives the window width; the table does.
        note = ttk.Label(page, style="Sub.TLabel", justify="left", wraplength=300, text=note_text)
        note.pack(fill="x", padx=10, pady=(10, 0))
        self.check_buttons.append(btn)
        self.checked_labels.append(checked)
        self.table_notes.append((card, note))

    def show_detail(self, key):
        row = self.sw_rows[key]
        info = row["info"]
        if not info or self.busy:
            return
        parts = []
        if info.get("installed"):
            parts.append(f"installed {info['installed']}")
        if info.get("latest") and info.get("latest") != info.get("installed"):
            parts.append(f"latest {info['latest']}")
        if info.get("missing") and info.get("installed"):
            parts.append("missing: " + ", ".join(info["missing"]))
        if info.get("auto_detail"):
            parts.append(f"auto-update: {info['auto_detail']}")
        if info.get("error"):
            parts.append(info["error"])
        self.footer_lbl.config(text=" · ".join(parts))

    def check_versions(self):
        """Read installed/latest versions in a background thread."""
        if self.sw_checking:
            return
        self.sw_checking = True

        def worker():
            results = versions.get_all()
            self.after(0, lambda: self.on_versions(results))

        threading.Thread(target=worker, daemon=True).start()

    def on_versions(self, results):
        self.sw_checking = False
        for key, row in self.sw_rows.items():
            item, info = row["item"], results[key]
            row["info"] = info
            ver_re = item.get("ver_re")
            installed = info.get("installed")
            partial = bool(installed and info.get("missing"))
            if installed:
                text = versions.short_version(installed, ver_re) + (" (partial)" if partial else "")
                row["installed"].config(text=text, style="Warn.TLabel" if partial else "Info.TLabel")
            elif key == "webui" and info.get("error"):
                row["installed"].config(text="(stopped)", style="Info.TLabel")
            else:
                row["installed"].config(text="not installed", style="StatusOff.TLabel")

            latest = info.get("latest")
            latest_text = versions.short_version(latest, ver_re) if latest else "—"
            if (info.get("update") and installed
                    and latest_text == versions.short_version(installed, ver_re)):
                latest_text += " (new build)"  # same upstream version, new package revision
            row["latest"].config(text=latest_text, style="Warn.TLabel" if info.get("update") else "Info.TLabel")
            row["auto"].config(text="● Yes" if info.get("auto") else "● No",
                               style="Ok.TLabel" if info.get("auto") else "Warn.TLabel")

            btn = row["action"]
            if info.get("update"):
                btn.config(text="Update", state="normal", bg="#f9e2af")
            elif key == "webui" and not installed and self.webui_state != "missing":
                btn.config(text="—", state="disabled", bg="#45475a")  # stopped: start it to read version
            elif not installed or partial:
                btn.config(text="Install", state="normal", bg="#a6e3a1")
            else:
                btn.config(text="Up to date", state="disabled", bg="#45475a")
            if row["launch"]:
                row["launch"].config(state="normal" if installed else "disabled")
        stamp = time.strftime("Last checked %H:%M")
        for lbl in self.checked_labels:
            lbl.config(text=stamp)

    def check_for_updates(self):
        # Refresh apt's package lists first so apt-based "Latest" is current.
        self.exec_backend(["apt-refresh"], label="Refreshing package lists")

    # Items with their own install routine in ai_backend.sh (repo setup etc.);
    # other apt items are installed with the generic apt-install action.
    SPECIAL_INSTALL = {"docker": "docker-install", "ollama": "ollama-install", "webui": "webui-install",
                       "claude": "claude-install", "vscode": "vscode-install", "gh": "gh-install",
                       "studio": "android-studio-install"}

    def software_action(self, item):
        info = self.sw_rows[item["key"]]["info"] or {}
        pkgs = item.get("pkgs", [item.get("pkg")])
        if info.get("update"):
            verb = "Update"
            if item["kind"] == "apt":
                args = ["apt-upgrade"] + list(dict.fromkeys([item["pkg"]] + pkgs))
            else:
                args = {"ollama": ["ollama-update"], "webui": ["webui-update"],
                        "android-studio": ["android-studio-install"]}[item["kind"]]
        else:
            verb = "Install"
            if item["key"] in self.SPECIAL_INSTALL:
                args = [self.SPECIAL_INSTALL[item["key"]]]
            else:
                args = ["apt-install"] + pkgs
        detail = ""
        if item["kind"] == "apt" and verb == "Install":
            detail = "\n\nPackages: " + " ".join(pkgs)
        elif item["kind"] == "android-studio":
            detail = ("\n\nDownloads about 1.6 GB from Google, checks its SHA-256 and "
                      "unpacks it to /opt/android-studio. Close Android Studio first. "
                      "Your settings and Android SDK are kept.")
            if verb == "Install":
                detail += ("\n\nAlso installs USB debugging rules and adds you to the kvm "
                           "group for the emulator (log out and back in for that to apply).")
        if not messagebox.askyesno(f"{verb} {item['name']}",
                                   f"{verb} {item['name']} now?{detail}\n\nThis can take a few minutes."):
            return
        self.exec_backend(args, label=f"{'Updating' if verb == 'Update' else 'Installing'} {item['name']}")

    def launch_app(self, cmd):
        try:
            subprocess.Popen([cmd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
        except FileNotFoundError:
            messagebox.showerror("Not installed", f"'{cmd}' was not found.")

    # ------------------------------------------------------------ backend ----

    def exec_backend(self, args, label=None):
        if self.busy:
            return
        self.busy = True
        self.footer_lbl.config(text=f"{label or 'Applying: ' + ' '.join(args)}... Please wait.")
        for b in self.check_buttons:
            b.config(state="disabled")

        def worker():
            res = subprocess.run(["sudo", "-n", BACKEND] + args, capture_output=True, text=True)
            self.after(0, lambda: self.on_exec_done(res))

        threading.Thread(target=worker, daemon=True).start()

    def on_exec_done(self, res):
        self.busy = False
        for b in self.check_buttons:
            b.config(state="normal")
        if res.returncode != 0:
            err = (res.stderr or res.stdout or "Unknown error").strip()
            messagebox.showerror("Action Failed", err[-2000:])
        self.footer_lbl.config(text="Ready")
        self.update_states()
        # Give Open WebUI a moment to come up before reading its version.
        self.after(3000, self.check_versions)

    def update_states(self):
        res = subprocess.run(["sudo", "-n", BACKEND, "status"], capture_output=True, text=True)
        if res.returncode != 0 or "|" not in res.stdout:
            return
        d_state, o_state, o_net, w_state, w_net = res.stdout.strip().split("|")
        self.webui_state = w_state if d_state == "active" else "unknown"

        d_active = (d_state == "active")
        self.docker_status.config(text="● RUNNING" if d_active else "● STOPPED",
                                  style="StatusOn.TLabel" if d_active else "StatusOff.TLabel")

        o_active = (o_state == "active")
        self.ollama_status.config(text="● RUNNING" if o_active else "● STOPPED",
                                  style="StatusOn.TLabel" if o_active else "StatusOff.TLabel")
        self.ollama_net_var.set(o_net)

        if not d_active:
            self.webui_status.config(text="● DOCKER OFF", style="StatusOff.TLabel")
        else:
            is_up = (w_state == "running")
            label = "● RUNNING" if is_up else ("● NOT INSTALLED" if w_state == "missing" else "● STOPPED")
            self.webui_status.config(text=label,
                                     style="StatusOn.TLabel" if is_up else "StatusOff.TLabel")
            self.webui_net_var.set(w_net)

    def refresh_status(self):
        if not self.busy:
            self.update_states()
        self.after(4000, self.refresh_status)

    def refresh_versions(self):
        # Latest versions are re-read every 6 hours (apt lists are refreshed
        # daily by Ubuntu itself; use "Check for updates" to force it).
        if not self.busy:
            self.check_versions()
        self.after(6 * 3600 * 1000, self.refresh_versions)

import fcntl
import sys

LOCK_FILE = "/tmp/ai-control-panel.lock"
_lock_fp = open(LOCK_FILE, "w")
try:
    fcntl.flock(_lock_fp, fcntl.LOCK_EX | fcntl.LOCK_NB)
    _lock_fp.write(str(os.getpid()))
    _lock_fp.flush()
except BlockingIOError:
    subprocess.run(["wmctrl", "-a", "Local AI & Docker Control Panel"], stderr=subprocess.DEVNULL)
    sys.exit(0)

if __name__ == "__main__":
    app = AIControlApp()
    app.mainloop()
