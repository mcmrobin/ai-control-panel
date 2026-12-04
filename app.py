#!/usr/bin/env python3
import os
import socket
import subprocess
import threading
import webbrowser
import tkinter as tk
from tkinter import ttk, messagebox

BACKEND = os.path.expanduser("~/ai-control-panel/ai_backend.sh")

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
        super().__init__()
        self.title("Local AI & Docker Control Panel")
        self.geometry("540x430")
        self.resizable(False, False)
        self.configure(bg="#1e1e2e")

        self.local_ip = get_local_ip()
        self.busy = False

        self.setup_styles()
        self.build_ui()
        self.refresh_status()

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

    def build_ui(self):
        header = tk.Frame(self, bg="#1e1e2e")
        header.pack(fill="x", padx=20, pady=(15, 10))

        ttk.Label(header, text="Local AI Server Control", style="Title.TLabel").pack(anchor="w")
        ttk.Label(header, text=f"Host LAN IP: {self.local_ip}", style="Sub.TLabel").pack(anchor="w")

        # --- DOCKER CARD ---
        self.docker_card = ttk.Frame(self, style="Card.TFrame", padding=12)
        self.docker_card.pack(fill="x", padx=20, pady=6)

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
        self.ollama_card = ttk.Frame(self, style="Card.TFrame", padding=12)
        self.ollama_card.pack(fill="x", padx=20, pady=6)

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
        self.webui_card = ttk.Frame(self, style="Card.TFrame", padding=12)
        self.webui_card.pack(fill="x", padx=20, pady=6)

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

        # Footer status bar
        self.footer_lbl = ttk.Label(self, text="Ready", style="Sub.TLabel")
        self.footer_lbl.pack(side="bottom", anchor="w", padx=20, pady=10)

    def exec_backend(self, args):
        if self.busy:
            return
        self.busy = True
        self.footer_lbl.config(text=f"Applying: {' '.join(args)}... Please wait.")

        def worker():
            res = subprocess.run(["sudo", "-n", BACKEND] + args, capture_output=True, text=True)
            self.after(0, lambda: self.on_exec_done(res))

        threading.Thread(target=worker, daemon=True).start()

    def on_exec_done(self, res):
        self.busy = False
        if res.returncode != 0:
            messagebox.showerror("Action Failed", res.stderr or res.stdout or "Unknown error")
        self.footer_lbl.config(text="Ready")
        self.update_states()

    def update_states(self):
        res = subprocess.run(["sudo", "-n", BACKEND, "status"], capture_output=True, text=True)
        if res.returncode != 0 or "|" not in res.stdout:
            return
        d_state, o_state, o_net, w_state, w_net = res.stdout.strip().split("|")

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
            self.webui_status.config(text="● RUNNING" if is_up else "● STOPPED",
                                     style="StatusOn.TLabel" if is_up else "StatusOff.TLabel")
            self.webui_net_var.set(w_net)

    def refresh_status(self):
        if not self.busy:
            self.update_states()
        self.after(4000, self.refresh_status)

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
