"""Services: start/stop Docker, Ollama and Open WebUI, and who can reach them."""
import webbrowser

from gi.repository import Adw, Gdk, Gtk

import hardware
from ui.common import button, label


class ServicesPage:
    title = "Services"
    icon = "media-playback-start-symbolic"

    def __init__(self, win):
        self.win = win
        self.page = Adw.PreferencesPage()
        self.widget = self.page
        self._updating = False  # set while showing backend state, so toggles don't fire
        self.status = {}
        self.net = {}
        self.net_rows = {}   # key -> (row, port, copy button)

        self._service("docker", "Docker Engine", "Runs Open WebUI. Its volumes are kept when stopped.",
                      "docker-start", "docker-stop")
        self._service("ollama", "Ollama", "Runs the models. Other apps talk to it on port 11434.",
                      "ollama-start", "ollama-stop", net=("ollama-net", "11434"))
        g = self._service("webui", "Open WebUI", "Chat with your models in the browser, on port 3000.",
                          "webui-start", "webui-stop", net=("webui-net", "3000"))
        g.set_header_suffix(button("Open", lambda: webbrowser.open("http://localhost:3000"),
                                   ("flat",), icon="web-browser-symbolic"))
        # Whether Open WebUI can actually reach Ollama (it lists no models if not).
        self.conn_row = Adw.ActionRow(title="Connected to Ollama", subtitle="Checking…")
        self.conn_icon = Gtk.Image(icon_name="content-loading-symbolic")
        self.conn_row.add_prefix(self.conn_icon)
        self.fix_btn = button("Fix", self._fix, ("suggested-action",),
                              tooltip="Point Open WebUI at this laptop's Ollama and remove saved "
                                      "addresses that don't answer, then restart Open WebUI")
        self.fix_btn.set_visible(False)
        self.conn_row.add_suffix(self.fix_btn)
        g.add(self.conn_row)

    def _service(self, key, title, desc, start, stop, net=None):
        group = Adw.PreferencesGroup(title=title, description=desc)
        row = Adw.ActionRow(title="Status")
        st = label("Checking…", ("dim-label",))
        row.add_suffix(st)
        row.add_suffix(button("", lambda: self.win.exec_backend([start], f"Starting {title}"),
                              ("flat",), icon="media-playback-start-symbolic", tooltip=f"Start {title}"))
        row.add_suffix(button("", lambda: self.win.exec_backend([stop], f"Stopping {title}"),
                              ("flat",), icon="media-playback-stop-symbolic", tooltip=f"Stop {title}"))
        group.add(row)
        self.status[key] = st
        if net:
            action, port = net
            nrow = Adw.ActionRow(title="Reachable from", subtitle="Checking…")
            nrow.set_subtitle_selectable(True)
            copy = button("", lambda k=key: self._copy(k), ("flat",), icon="edit-copy-symbolic",
                          tooltip="Copy the address other devices use")
            copy.set_visible(False)
            nrow.add_suffix(copy)
            self.net_rows[key] = (nrow, port, copy)
            tg = Adw.ToggleGroup(valign=Gtk.Align.CENTER)
            tg.add(Adw.Toggle(name="local", label="Laptop"))
            tg.add(Adw.Toggle(name="network", label="Network"))
            tg.connect("notify::active-name", self._on_net, action, title)
            nrow.add_suffix(tg)
            group.add(nrow)
            self.net[key] = tg
        self.page.add(group)
        return group

    def _fix(self):
        self.win.confirm(
            "Connect Open WebUI to Ollama?",
            "Open WebUI's Ollama connections are set to this laptop's Ollama "
            "(http://127.0.0.1:11434), and saved addresses that don't answer are removed; "
            "other Ollama servers that work are kept. Open WebUI then restarts, which takes "
            "about half a minute. Chats and settings are kept.",
            "Fix", lambda: self.win.exec_backend(["webui-ollama-fix"], "Connecting Open WebUI to Ollama"))

    def show_connection(self, s, c):
        """s: service status; c: webui-ollama-check result, or None if not checked."""
        def show(text, sub, level, fix=False):
            self.conn_row.set_title(text)
            self.conn_row.set_subtitle(sub)
            icon = {"ok": "emblem-ok-symbolic", "warn": "dialog-warning-symbolic",
                    "bad": "dialog-error-symbolic", "off": "media-playback-pause-symbolic"}[level]
            self.conn_icon.set_from_icon_name(icon)
            for cls in ("success", "warning", "error", "dim-label"):
                self.conn_icon.remove_css_class(cls)
            self.conn_icon.add_css_class({"ok": "success", "warn": "warning", "bad": "error",
                                          "off": "dim-label"}[level])
            self.fix_btn.set_visible(fix)

        if s.get("docker") != "active" or s.get("webui") != "running":
            return show("Connection to Ollama", "Start Open WebUI to check it.", "off")
        if s.get("ollama") != "active":
            return show("Connection to Ollama", "Ollama is stopped, so Open WebUI has no models. "
                        "Start Ollama above.", "off")
        if c is None:
            return show("Connection to Ollama", "Checking…", "off")
        if c.get("error"):
            if c["error"] == "not running":
                return show("Connection to Ollama", "Open WebUI is starting…", "off")
            return show("Couldn't check the connection", c["error"], "warn")
        if not c.get("enabled", True):
            return show("Not connected to Ollama",
                        "Ollama is turned off in Open WebUI's connection settings.", "bad", True)
        models = c.get("models") or {}
        off = set(c.get("disabled") or [])
        working = {u: n for u, n in models.items() if n is not None and u not in off}
        dead = [u for u, n in models.items() if n is None]
        if working:
            n = max(working.values())
            text = f"Connected to Ollama · {n} model{'s' if n != 1 else ''}"
            if dead:
                return show(text, f"Also has a saved address that doesn't answer ({', '.join(dead)}). "
                                  "Fix removes it.", "warn", True)
            return show(text, "via " + ", ".join(working), "ok")
        return show("Not connected to Ollama",
                    "Open WebUI can't reach Ollama at " + (", ".join(models) or "any address") +
                    ", so it shows no models.", "bad", True)

    def _address(self, key):
        port = self.net_rows[key][1]
        return f"http://{hardware.local_ip()}:{port}"

    def _copy(self, key):
        Gdk.Display.get_default().get_clipboard().set(self._address(key))
        self.win.toast(f"Copied {self._address(key)}")

    def _show_reach(self, key, mode):
        row, port, copy = self.net_rows[key]
        ip = hardware.local_ip()
        offline = ip.startswith("127.")
        if mode == "network":
            row.set_subtitle(f"Any device on your network: {self._address(key)}" if not offline else
                             f"Any device on your network, once this laptop is connected "
                             f"(listening on 0.0.0.0:{port})")
        else:
            row.set_subtitle(f"This laptop only: http://localhost:{port}. Switch to Network to use "
                             f"it from other devices" + ("" if offline else f" at {ip}:{port}") + ".")
        copy.set_visible(mode == "network" and not offline)

    def _on_net(self, tg, _pspec, action, title):
        if self._updating:
            return
        mode = tg.get_active_name()
        self.win.exec_backend([action, mode], f"Switching {title} to "
                              f"{'full network' if mode == 'network' else 'local only'}")

    def show_state(self, s):
        """s: dict from the backend's status action."""
        self._updating = True
        try:
            def show(key, text, on):
                lbl = self.status[key]
                lbl.set_label(text)
                for c in ("dim-label", "status-on", "status-off"):
                    lbl.remove_css_class(c)
                lbl.add_css_class("status-on" if on else "status-off")

            docker_on = s["docker"] == "active"
            show("docker", "Running" if docker_on else "Stopped", docker_on)
            show("ollama", "Running" if s["ollama"] == "active" else "Stopped", s["ollama"] == "active")
            self.net["ollama"].set_active_name(s["ollama_net"])
            self._show_reach("ollama", s["ollama_net"])
            if not docker_on:
                show("webui", "Docker is off", False)
                self._show_reach("webui", s["webui_net"])
            else:
                up = s["webui"] == "running"
                show("webui", "Running" if up else ("Not installed" if s["webui"] == "missing" else "Stopped"), up)
                self.net["webui"].set_active_name(s["webui_net"])
                self._show_reach("webui", s["webui_net"])
        finally:
            self._updating = False
