"""Services: where the models come from (Ollama on this computer or another
one), Ollama and Open WebUI on this computer, and who can connect to them."""
import webbrowser

from gi.repository import Adw, Gdk, Gtk

import hardware
import overrides
import requirements
import servers
from ui.common import button, label
from ui.remote import FindDialog, sign_in

HERE = "this computer"


def where(url):
    """'this computer' for a local address, else the remote server's label."""
    host = url.split("//")[-1].rsplit(":", 1)[0]
    if host in ("127.0.0.1", "localhost", "0.0.0.0", hardware.local_ip()):
        return HERE
    for k in servers.load()["known"]:
        if k["url"].rstrip("/") == url.rstrip("/"):
            return servers.label(k)
    return host


def _set_icon(img, level):
    img.set_from_icon_name({"ok": "emblem-ok-symbolic", "warn": "dialog-warning-symbolic",
                            "bad": "dialog-error-symbolic", "off": "media-playback-pause-symbolic",
                            "wait": "content-loading-symbolic"}[level])
    for cls in ("success", "warning", "error", "dim-label"):
        img.remove_css_class(cls)
    img.add_css_class({"ok": "success", "warn": "warning", "bad": "error", "off": "dim-label",
                       "wait": "dim-label"}[level])


def _toggle(names, callback):
    """A two-way switch: names is [(name, label), ...]; callback(name) when the user flips it."""
    tg = Adw.ToggleGroup(valign=Gtk.Align.CENTER)
    for n, text in names:
        tg.add(Adw.Toggle(name=n, label=text))
    tg._quiet = False
    tg.connect("notify::active-name", lambda t, _p: None if t._quiet else callback(t.get_active_name()))
    return tg


def _set_toggle(tg, name):
    tg._quiet = True
    tg.set_active_name(name)
    tg._quiet = False


class ServicesPage:
    title = "Services"
    icon = "media-playback-start-symbolic"

    def __init__(self, win):
        self.win = win
        self.page = Adw.PreferencesPage()
        self.widget = self.page
        self.state = {}
        self.remote_info = {}     # "ollama"/"webui" -> last probe of the remote server
        self.cfg = servers.load()
        servers.apply(self.cfg)

        # ---- Model server: which Ollama everything uses
        g = Adw.PreferencesGroup(
            title="Model Server",
            description="Ollama runs the models. Open WebUI, the Models page and the coding tools "
                        "all use the one picked here.")
        row = Adw.ActionRow(title="Use Ollama on")
        self.src_toggle = _toggle([("here", "This computer"), ("remote", "Another computer")],
                                  self._on_source)
        row.add_suffix(self.src_toggle)
        g.add(row)
        self.src_row = Adw.ActionRow(title="", subtitle="")
        self.src_icon = Gtk.Image()
        self.src_row.add_prefix(self.src_icon)
        self.src_row.add_suffix(button("Change…", lambda: self._find("ollama"), ("flat",)))
        g.add(self.src_row)
        self.page.add(g)

        # ---- Ollama on this computer
        self.ollama_group, self.ollama_status = self._service(
            "Ollama on This Computer", "Runs models on this computer's own hardware: models from "
            "Ollama's library, and GGUF models from Hugging Face.",
            lambda: win.start_server("ollama"), ["ollama-stop"], "Ollama")
        self.ollama_reach, self.ollama_tg, self.ollama_copy = self._reach(
            self.ollama_group, "ollama", "ollama-net", 11434, "Ollama")

        # ---- Docker (Open WebUI runs in it)
        self.docker_group, self.docker_status = self._service(
            "Docker Engine", "Runs Open WebUI and Chat UI on this computer. Their data is kept when "
            "stopped.", ["docker-start"], ["docker-stop"], "Docker Engine")

        # ---- Open WebUI
        g = Adw.PreferencesGroup(title="Open WebUI", description="Chat with your models in the browser.")
        g.set_header_suffix(button("Open", self._open_webui, ("flat",), icon="web-browser-symbolic"))
        row = Adw.ActionRow(title="Use Open WebUI on")
        self.webui_toggle = _toggle([("here", "This computer"), ("remote", "Another computer")],
                                    self._on_webui_source)
        row.add_suffix(self.webui_toggle)
        g.add(row)
        # remote
        self.webui_remote_row = Adw.ActionRow()
        self.webui_remote_icon = Gtk.Image()
        self.webui_remote_row.add_prefix(self.webui_remote_icon)
        self.webui_signin_btn = button("Sign In…", self._webui_sign_in, ("flat",))
        self.webui_remote_row.add_suffix(self.webui_signin_btn)
        self.webui_remote_row.add_suffix(button("Change…", lambda: self._find("webui"), ("flat",)))
        g.add(self.webui_remote_row)
        # this computer
        self.webui_row = Adw.ActionRow(title="Status")
        self.webui_status = label("Checking…", ("dim-label",))
        self.webui_row.add_suffix(self.webui_status)
        self.webui_row.add_suffix(button("", lambda: win.exec_backend(["webui-start"], "Starting Open WebUI"),
                                         ("flat",), icon="media-playback-start-symbolic",
                                         tooltip="Start Open WebUI"))
        self.webui_row.add_suffix(button("", lambda: win.exec_backend(["webui-stop"], "Stopping Open WebUI"),
                                         ("flat",), icon="media-playback-stop-symbolic",
                                         tooltip="Stop Open WebUI"))
        g.add(self.webui_row)
        self.webui_reach, self.webui_tg, self.webui_copy = self._reach(g, "webui", "webui-net", 3000,
                                                                       "Open WebUI")
        # Whether this computer's Open WebUI can reach the chosen Ollama.
        self.conn_row = Adw.ActionRow(title="Connection to Ollama", subtitle="Checking…")
        self.conn_icon = Gtk.Image(icon_name="content-loading-symbolic")
        self.conn_row.add_prefix(self.conn_icon)
        self.fix_btn = button("Fix", self._fix, ("suggested-action",))
        self.fix_btn.set_visible(False)
        self.conn_row.add_suffix(self.fix_btn)
        g.add(self.conn_row)
        self.page.add(g)

        # ---- Hugging Face server and Chat UI (only on hardware that can run them)
        self.hf_group, self.hf_status = self._service(
            "Hugging Face Server", "Runs Transformers models downloaded from Hugging Face (Models › "
            "Discover › Hugging Face) on this computer's graphics card, at http://localhost:8000. "
            "GGUF models from Hugging Face run on Ollama instead.",
            lambda: win.start_server("hf"), ["hf-server-stop"], "the Hugging Face server", user=True)
        self.hf_req = self._requirement_row(self.hf_group)
        self.both_row = Adw.ActionRow(title="Ollama at the same time")
        self.both_row.add_suffix(button("Overrides…", lambda: win.show_page("overrides"), ("flat",)))
        self.hf_group.add(self.both_row)

        self.chat_group, self.chat_status = self._service(
            "Hugging Face Chat UI", "Hugging Face's own chat app, in the browser at "
            "http://localhost:3001. It chats with the models on the Hugging Face server, as Open "
            "WebUI does with Ollama.", ["chatui-start"], ["chatui-stop"], "Chat UI")
        self.chat_open = button("Open", lambda: webbrowser.open("http://localhost:3001"), ("flat",),
                                icon="web-browser-symbolic")
        self.chat_group.set_header_suffix(self.chat_open)
        self.chat_req = self._requirement_row(self.chat_group)
        self._show_sources()

    # ---------------------------------------------------------- building ----

    def _service(self, title, desc, start, stop, name, user=False):
        """start/stop: backend arguments, or a function to call."""
        group = Adw.PreferencesGroup(title=title, description=desc)
        row = Adw.ActionRow(title="Status")
        st = label("Checking…", ("dim-label",))
        row.add_suffix(st)

        def run(action, verb):
            if callable(action):
                return action
            return lambda: self.win.exec_backend(action, f"{verb} {name}", user=user)
        st._buttons = [button("", run(start, "Starting"), ("flat",),
                              icon="media-playback-start-symbolic", tooltip=f"Start {name}"),
                       button("", run(stop, "Stopping"), ("flat",),
                              icon="media-playback-stop-symbolic", tooltip=f"Stop {name}")]
        for b in st._buttons:
            row.add_suffix(b)
        group.add(row)
        self.page.add(group)
        return group, st

    @staticmethod
    def _requirement_row(group):
        row = Adw.ActionRow(title="Can't run on this computer", subtitle_selectable=True)
        icon = Gtk.Image(icon_name="dialog-warning-symbolic")
        icon.add_css_class("warning")
        row.add_prefix(icon)
        row.set_visible(False)
        group.add(row)
        return row

    def _show_requirements(self, s):
        hw = self.win.hw
        for status, req, check in ((self.hf_status, self.hf_req, requirements.hf_server),
                                   (self.chat_status, self.chat_req, requirements.chat_ui)):
            ok, why = check(hw) if hw else (True, [])
            req.set_subtitle(requirements.sentence(why) + " Installing it on AI Stack is turned off."
                             if not ok else "")
            req.set_visible(not ok)
            for b in status._buttons:
                b.set_sensitive(ok)
            if status is self.chat_status:
                self.chat_open.set_sensitive(ok and s.get("chatui") == "running")
        both, reason = requirements.both_servers(hw) if hw else (False, "")
        if both:
            self.both_row.set_subtitle(f"Allowed: {reason[:1].upper() + reason[1:]}.")
        elif overrides.load()["both_servers"]:
            self.both_row.set_subtitle("Allowed by your override, at your own risk. "
                                       f"{reason[:1].upper() + reason[1:]}.")
        else:
            self.both_row.set_subtitle("One at a time: starting one stops the other. "
                                       f"{reason[:1].upper() + reason[1:]}.")

    def _reach(self, group, key, action, port, name):
        row = Adw.ActionRow(title="Who can connect", subtitle="Checking…")
        row.set_subtitle_selectable(True)
        copy = button("", lambda: self._copy(port), ("flat",), icon="edit-copy-symbolic",
                      tooltip="Copy the address other computers use")
        copy.set_visible(False)
        row.add_suffix(copy)

        def flip(mode):
            self.win.exec_backend([action, mode], f"Sharing {name} with your network" if mode == "network"
                                  else f"Making {name} private to this computer")
        tg = _toggle([("local", "This computer"), ("network", "Your network")], flip)
        row.add_suffix(tg)
        group.add(row)
        return row, tg, copy

    # ----------------------------------------------------------- sources ----

    def _remote(self, kind):
        return self.cfg.get(kind)

    def _show_sources(self):
        o, w = self._remote("ollama"), self._remote("webui")
        _set_toggle(self.src_toggle, "remote" if o else "here")
        self.src_row.set_visible(bool(o))
        if o:
            self.src_row.set_title(servers.label(o))
            info = self.remote_info.get("ollama")
            if info is None:
                self.src_row.set_subtitle(f"{o['url']} · checking…")
                _set_icon(self.src_icon, "wait")
            elif info.get("version"):
                n = len(info.get("models") or [])
                self.src_row.set_subtitle(f"Connected · {o['url']} · Ollama {info['version']} · "
                                          f"{n} model{'s' if n != 1 else ''}")
                _set_icon(self.src_icon, "ok")
            else:
                self.src_row.set_subtitle(f"Not answering at {o['url']}. Is that computer on, with "
                                          "Ollama shared with the network?")
                _set_icon(self.src_icon, "bad")
        self.ollama_group.set_description(
            "Runs models on this computer's own hardware: models from Ollama's library, and GGUF "
            "models from Hugging Face." if not o else
            f"Not in use: the model server is {servers.label(o)}. You can still run it here, "
            "for example to share it with other computers.")

        _set_toggle(self.webui_toggle, "remote" if w else "here")
        self.webui_remote_row.set_visible(bool(w))
        for r in (self.webui_row, self.webui_reach, self.conn_row):
            r.set_visible(not w)
        self.docker_group.set_description(
            "Runs Open WebUI and Chat UI on this computer. Their data is kept when stopped." if not w
            else "Runs Open WebUI on this computer, which isn't in use now, and Chat UI.")
        if w:
            self.webui_remote_row.set_title(servers.label(w))
            info = self.remote_info.get("webui")
            if info is None:
                self.webui_remote_row.set_subtitle(f"{w['url']} · checking…")
                _set_icon(self.webui_remote_icon, "wait")
                self.webui_signin_btn.set_visible(False)
            elif info.get("error") == "signed out":
                self.webui_remote_row.set_subtitle(f"{w['url']} · not signed in")
                _set_icon(self.webui_remote_icon, "warn")
                self.webui_signin_btn.set_visible(True)
            elif info.get("error"):
                self.webui_remote_row.set_subtitle(f"{w['url']} · {info['error']}")
                _set_icon(self.webui_remote_icon, "bad")
                self.webui_signin_btn.set_visible(info.get("auth", False))
            else:
                n = len(info.get("models") or [])
                self.webui_remote_row.set_subtitle(
                    f"Signed in as {info.get('user') or 'you'} · {w['url']} · "
                    f"{n} model{'s' if n != 1 else ''}")
                _set_icon(self.webui_remote_icon, "ok")
                self.webui_signin_btn.set_visible(False)

    def _save(self):
        servers.save(self.cfg)
        servers.apply(self.cfg)
        self._show_sources()
        self.win.sources_changed()

    def _on_source(self, mode):
        if mode == "here":
            self.cfg["ollama"] = None
            self.remote_info.pop("ollama", None)
            self._save()
        else:
            self._find("ollama")

    def _on_webui_source(self, mode):
        if mode == "here":
            if self.cfg.get("webui"):
                servers.sign_out(self.cfg["webui"])     # don't keep a sign-in that isn't used
            self.cfg["webui"] = None
            self.remote_info.pop("webui", None)
            self._save()
        else:
            self._find("webui")

    def _find(self, kind):
        def pick(f):
            server = {k: f[k] for k in ("url", "host", "ip") if k in f}
            servers.remember(self.cfg, {"kind": kind, **server})
            if kind == "ollama":
                self.cfg["ollama"] = server
                self.remote_info["ollama"] = f if f.get("version") else None
                self._save()
                self.win.toast(f"Using Ollama on {servers.label(server)}")
            else:
                self._webui_sign_in(server)
        FindDialog(self.win, kind, pick, on_close=self._show_sources)

    def _webui_sign_in(self, server=None):
        server = server or self.cfg["webui"]

        def done(info):
            self.cfg["webui"] = {**server, "user": info.get("user")}
            self.remote_info["webui"] = info
            self._save()
            self.win.toast(f"Signed in to Open WebUI on {servers.label(server)}")
        sign_in(self.win, server, done, on_cancel=self._show_sources)

    def show_remote(self, kind, info):
        """Result of the window's periodic check of a remote server."""
        self.remote_info[kind] = info
        self._show_sources()

    def _open_webui(self):
        w = self._remote("webui")
        webbrowser.open(w["url"] if w else servers.LOCAL_WEBUI)

    # -------------------------------------------------- this computer ----

    def _copy(self, port):
        addr = f"http://{hardware.local_ip()}:{port}"
        Gdk.Display.get_default().get_clipboard().set(addr)
        self.win.toast(f"Copied {addr}")

    def _show_reach(self, row, copy, port, mode):
        ip = hardware.local_ip()
        offline = ip.startswith("127.")
        if mode == "network":
            row.set_subtitle(f"Any computer on your network, at http://{ip}:{port}" if not offline else
                             f"Any computer on your network, once this computer is connected "
                             f"(port {port})")
        else:
            row.set_subtitle(f"Only this computer, at http://localhost:{port}")
        copy.set_visible(mode == "network" and not offline)

    def _fix(self):
        target = servers.ollama_url(self.cfg)
        name = where(target)
        self.win.confirm(
            "Connect Open WebUI to Ollama?",
            f"Open WebUI on this computer is set to use Ollama on {name} ({target}), and saved "
            "addresses that don't answer are removed; other Ollama servers that work are kept. "
            "Open WebUI then restarts, which takes about half a minute. Chats and settings are kept.",
            "Connect", lambda: self.win.exec_backend(["webui-ollama-fix", target],
                                                     "Connecting Open WebUI to Ollama"))

    def show_connection(self, s, c):
        """s: service status; c: webui-ollama-check result, or None if not checked."""
        target = servers.ollama_url(self.cfg)
        tname = where(target)

        def show(text, sub, level, fix=None):
            self.conn_row.set_title(text)
            self.conn_row.set_subtitle(sub)
            _set_icon(self.conn_icon, level)
            self.fix_btn.set_visible(bool(fix))
            if fix:
                self.fix_btn.set_label(fix)

        if s.get("docker") != "active" or s.get("webui") != "running":
            return show("Connection to Ollama", "Start Open WebUI to check it.", "off")
        if tname == HERE and s.get("ollama") != "active":
            return show("Connection to Ollama", "Ollama on this computer is stopped, so Open WebUI "
                        "has no models. Start it above.", "off")
        if c is None:
            return show("Connection to Ollama", "Checking…", "wait")
        if c.get("error"):
            if c["error"] == "not running":
                return show("Connection to Ollama", "Open WebUI is starting…", "wait")
            return show("Couldn't check the connection", c["error"], "warn")
        if not c.get("enabled", True):
            return show("Not connected to Ollama",
                        "Ollama is turned off in Open WebUI's connection settings.", "bad", "Fix")
        models = c.get("models") or {}
        off = set(c.get("disabled") or [])
        working = {u: n for u, n in models.items() if n is not None and u not in off}
        dead = [u for u, n in models.items() if n is None]
        uses_target = any(u.rstrip("/") == target.rstrip("/") or
                          (tname == HERE and where(u) == HERE) for u in working)
        if working:
            parts = [f"Ollama on {where(u)} ({u}): {n} model{'s' if n != 1 else ''}"
                     for u, n in working.items()]
            total = sum(working.values())
            first = where(next(iter(working)))
            text = f"Connected to Ollama on {first} · {total} model{'s' if total != 1 else ''}" \
                if len(working) == 1 else \
                f"Connected to {len(working)} Ollama servers · {total} models"
            if not uses_target:
                return show(text, "; ".join(parts) + f". Not using the model server picked above, "
                                  f"on {tname}.", "warn", f"Use {tname.split(' (')[0]}" if tname != HERE else "Fix")
            if dead:
                return show(text, "; ".join(parts) + f". Also has a saved address that doesn't "
                                  f"answer ({', '.join(dead)}); Fix removes it.", "warn", "Fix")
            return show(text, "; ".join(parts), "ok")
        return show("Not connected to Ollama",
                    "Open WebUI can't reach Ollama at " + (", ".join(models) or "any address") +
                    ", so it shows no models.", "bad", "Fix")

    def show_state(self, s):
        """s: dict from the backend's status action."""
        self.state = s

        def show(lbl, text, on):
            lbl.set_label(text)
            for c in ("dim-label", "status-on", "status-off"):
                lbl.remove_css_class(c)
            lbl.add_css_class("status-on" if on else ("dim-label" if text == "Not installed" else "status-off"))

        def state(v):
            return "Running" if v == "active" else ("Not installed" if v == "missing" else "Stopped")
        docker_on = s["docker"] == "active"
        show(self.docker_status, state(s["docker"]), docker_on)
        show(self.ollama_status, state(s["ollama"]), s["ollama"] == "active")
        self.ollama_reach.set_visible(s["ollama"] != "missing")
        _set_toggle(self.ollama_tg, s["ollama_net"])
        self._show_reach(self.ollama_reach, self.ollama_copy, 11434, s["ollama_net"])
        if s["docker"] == "missing":
            show(self.webui_status, "Docker isn't installed", False)
        elif not docker_on:
            show(self.webui_status, "Docker is off", False)
        else:
            up = s["webui"] == "running"
            show(self.webui_status, "Running" if up else
                 ("Not installed" if s["webui"] == "missing" else "Stopped"), up)
        _set_toggle(self.webui_tg, s["webui_net"])
        self._show_reach(self.webui_reach, self.webui_copy, 3000, s["webui_net"])
        show(self.hf_status, state(s.get("hf", "missing")), s.get("hf") == "active")
        chat = s.get("chatui", "missing")
        if chat == "missing":
            show(self.chat_status, "Not installed", False)
        elif not docker_on:
            show(self.chat_status, "Docker is off", False)
        else:
            show(self.chat_status, "Running" if chat == "running" else "Stopped", chat == "running")
        self._show_requirements(s)
