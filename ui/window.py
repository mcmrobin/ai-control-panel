"""Main window: a sidebar of pages, a header with progress, and the shared
plumbing (backend actions, version checks, dialogs, toasts)."""
import json
import subprocess
import time

from gi.repository import Adw, GLib, Gtk

import overrides
import requirements
import versions
import servers
from ui.coding import CodingPage
from ui.finance import FinancePage
from ui.common import APP_TITLE, BACKEND, USER_ACTIONS, label, run_async
from ui.machine import MachinePage
from ui.models import ModelsPage
from ui.overrides import OverridesPage
from ui.services import ServicesPage
from ui.software import GROUPS, SoftwarePage

STATUS_EVERY = 4            # seconds between service status reads
CONN_EVERY = 30             # seconds between Open WebUI -> Ollama connection checks
REMOTE_EVERY = 20           # seconds between checks of servers on other computers
VERSIONS_EVERY = 6 * 3600   # seconds between version checks (apt lists refresh daily anyway)


class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title=APP_TITLE, default_width=1080, default_height=760)
        self.set_size_request(520, 480)
        self.busy = False
        self.hw = None
        self.webui_state = "unknown"
        self.checking = False
        self.conn = None             # last Open WebUI -> Ollama check
        self.conn_at = 0.0
        self.conn_key = None         # service states the check was made under
        self.conn_checking = False
        self.remote_at = 0.0
        self.remote_checking = False

        self.pages = {
            "machine": MachinePage(self),
            "services": ServicesPage(self),
            "models": ModelsPage(self),
            "coding": CodingPage(self),
            "finance": FinancePage(self),
            "overrides": OverridesPage(self),
        }
        for key, title, icon, items, note in GROUPS:
            p = SoftwarePage(self, key, title, icon, items, note)
            self.pages[key] = p
        self.software = [self.pages[g[0]] for g in GROUPS]

        # ---- content: a stack of pages under a header bar
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        for key, p in self.pages.items():
            self.stack.add_named(p.widget, key)
        self.header = Adw.HeaderBar()
        self.title_widget = Adw.WindowTitle(title="")
        self.header.set_title_widget(self.title_widget)
        self.spinner = Adw.Spinner(visible=False)
        self.busy_label = label("", ("dim-label",))
        self.header.pack_end(self.busy_label)
        self.header.pack_end(self.spinner)
        content_view = Adw.ToolbarView(content=self.stack)
        content_view.add_top_bar(self.header)
        self.toasts = Adw.ToastOverlay(child=content_view)
        content = Adw.NavigationPage(title=APP_TITLE, child=self.toasts, tag="content")

        # ---- sidebar
        self.nav = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.nav.add_css_class("navigation-sidebar")
        self.nav_keys = []
        self.status = {}
        sections = [(None, ["machine", "services", "models", "coding", "finance", "overrides"]),
                    ("Software", [g[0] for g in GROUPS])]
        for heading, keys in sections:
            for i, key in enumerate(keys):
                p = self.pages[key]
                box = Gtk.Box(spacing=12, margin_top=6, margin_bottom=6, margin_start=6)
                box.append(Gtk.Image(icon_name=p.icon))
                box.append(label(p.title))
                row = Gtk.ListBoxRow(child=box)
                row._heading = heading if i == 0 else None
                self.nav.append(row)
                self.nav_keys.append(key)
        self.nav.set_header_func(self._nav_header)
        self.nav.connect("row-selected", self._on_nav)
        side_view = Adw.ToolbarView(content=Gtk.ScrolledWindow(child=self.nav, vexpand=True))
        side_view.add_top_bar(Adw.HeaderBar(title_widget=Adw.WindowTitle(title=APP_TITLE)))
        sidebar = Adw.NavigationPage(title=APP_TITLE, child=side_view, tag="sidebar")

        self.split = Adw.NavigationSplitView(sidebar=sidebar, content=content,
                                             min_sidebar_width=200, max_sidebar_width=240)
        self.set_content(self.split)
        # Narrow window: show one pane at a time.
        bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 640sp"))
        bp.add_setter(self.split, "collapsed", True)
        self.add_breakpoint(bp)

        self.connect("close-request", self._on_close)
        self.show_page("machine")
        self.pages["machine"].refresh()
        self.update_status()
        GLib.timeout_add_seconds(STATUS_EVERY, self._status_tick)
        self.check_versions()
        GLib.timeout_add_seconds(VERSIONS_EVERY, self._versions_tick)

    # ---------------------------------------------------------- navigation ----

    def _nav_header(self, row, _before):
        if row._heading:
            h = label(row._heading, ("heading", "dim-label"))
            h.set_margin_top(18)
            h.set_margin_start(12)
            h.set_margin_bottom(6)
            row.set_header(h)
        else:
            row.set_header(None)

    def _on_nav(self, _lb, row):
        if row is None:
            return
        key = self.nav_keys[row.get_index()]
        page = self.pages[key]
        self.stack.set_visible_child_name(key)
        if key == "models":
            self.header.set_title_widget(page.switcher)
        else:
            self.title_widget.set_title(page.title)
            self.header.set_title_widget(self.title_widget)
        self.split.set_show_content(True)
        page.on_show() if hasattr(page, "on_show") else None

    def show_page(self, key):
        self.nav.select_row(self.nav.get_row_at_index(self.nav_keys.index(key)))

    # -------------------------------------------------------------- shared ----

    def set_hardware(self, hw):
        self.hw = hw
        self.pages["models"].on_hardware()
        self.pages["overrides"].refresh()
        for p in self.software:
            p.on_hardware()
        if self.status:
            self.pages["services"].show_state(self.status)

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=4))

    def error(self, heading, body):
        d = Adw.AlertDialog(heading=heading, body=body[-2000:])
        d.add_response("ok", "OK")
        d.present(self)

    def confirm(self, heading, body, action, callback, destructive=False, cancel=None):
        d = Adw.AlertDialog(heading=heading, body=body)
        d.add_response("cancel", "Cancel")
        d.add_response("go", action)
        d.set_response_appearance("go", Adw.ResponseAppearance.DESTRUCTIVE if destructive
                                  else Adw.ResponseAppearance.SUGGESTED)
        d.set_default_response("go")
        d.set_close_response("cancel")
        d.connect("response", lambda _d, r: callback() if r == "go" else (cancel and cancel()))
        d.present(self)

    def _on_close(self, _w):
        if self.pages["models"].has_downloads():
            self.confirm("Stop downloads and quit?",
                         "Downloads in progress stop. Downloading the model again resumes it.",
                         "Quit", self.get_application().quit, destructive=True)
            return True
        return False

    # ------------------------------------------------------------- backend ----

    def exec_backend(self, args, text=None, user=False, then=None):
        """Run an ai_backend.sh action (sudo) or a user_actions.sh action;
        then() runs afterwards, whether it worked or not."""
        if self.busy:
            self.toast("Wait for the current action to finish")
            then and then()
            return
        self._set_busy(True, text or "Working")
        cmd = [USER_ACTIONS] if user else ["sudo", "-n", BACKEND]

        def done(res, err):
            self._set_busy(False)
            if err or res.returncode != 0:
                msg = str(err) if err else (res.stderr or res.stdout or "Unknown error").strip()
                self.error(f"{text or 'Action'} failed", msg)
            self.conn_at = 0.0          # re-check the Open WebUI -> Ollama connection
            self.update_status()
            then and then()
            # Give Open WebUI a moment to come up before reading its version.
            GLib.timeout_add_seconds(3, lambda: (self.check_versions(), False)[1])
        run_async(lambda: subprocess.run(cmd + args, capture_output=True, text=True), done)

    def _set_busy(self, busy, text=""):
        self.busy = busy
        self.spinner.set_visible(busy)
        self.busy_label.set_label(f"{text}…" if busy else "")
        for p in self.software:
            p.set_busy(busy)

    def update_status(self):
        def read():
            res = subprocess.run(["sudo", "-n", BACKEND, "status"], capture_output=True, text=True,
                                 timeout=15)
            if res.returncode != 0 or "|" not in res.stdout:
                return None
            parts = res.stdout.strip().split("|") + ["stopped"]
            d, o, onet, w, wnet, chat = parts[:6]
            hf = subprocess.run([USER_ACTIONS, "hf-server-status"], capture_output=True, text=True,
                                timeout=10).stdout.strip() or "inactive"
            return {"docker": d, "ollama": o, "ollama_net": onet, "webui": w, "webui_net": wnet,
                    "chatui": chat, "hf": hf}

        def done(s, err):
            if not s:
                return
            changed = {k: s.get(k) for k in ("ollama", "hf")} != \
                {k: self.status.get(k) for k in ("ollama", "hf")}
            self.status = s
            if changed:      # installed or removed: the download buttons follow
                self.pages["models"].apply_filters()
            self.webui_state = s["webui"] if s["docker"] == "active" else "unknown"
            self.pages["services"].show_state(s)
            self._check_connection(s)
            if not servers.load().get("ollama"):
                self.pages["models"].show_server(None, s["ollama"] == "active", s["ollama"])
        run_async(read, done)
        self._check_remote()

    # ------------------------------------------------------- model servers ----

    def start_server(self, kind):
        """Start Ollama ("ollama") or the Hugging Face server ("hf"). Only one
        runs at a time unless this computer can hold both, or you allowed it on
        Overrides: starting one then offers to stop the other first."""
        names = {"ollama": "Ollama", "hf": "the Hugging Face server"}
        actions = {"ollama": (["ollama-start"], ["ollama-stop"], False),
                   "hf": (["hf-server-start"], ["hf-server-stop"], True)}
        other = "hf" if kind == "ollama" else "ollama"
        start, _stop, user = actions[kind]
        go = lambda: self.exec_backend(start, f"Starting {names[kind]}", user=user)
        if self.status.get(other) != "active" or overrides.both_servers_allowed(self.hw):
            go()
            return
        _ok, reason = requirements.both_servers(self.hw)
        _s, stop, other_user = actions[other]
        self.confirm(f"Stop {names[other]} and start {names[kind]}?",
                     f"Only one model server runs at a time on this computer: {reason}. Stopping "
                     f"{names[other]} ends any chats or coding sessions using it.\n\nYou can let "
                     "both run at once on Overrides, at your own risk.",
                     "Stop and Start", lambda: self.exec_backend(
                         stop, f"Stopping {names[other]}", user=other_user, then=go))

    def sources_changed(self):
        """The model server or Open WebUI moved (Services): re-check and refresh what uses them."""
        self.conn, self.conn_key, self.remote_at = None, None, 0.0
        self.update_status()
        self.pages["models"].refresh_installed()
        self.pages["coding"].refresh()

    def _check_remote(self):
        """Every REMOTE_EVERY s: is the remote Ollama answering, is the remote Open WebUI signed in."""
        cfg = servers.load()
        o, w = cfg.get("ollama"), cfg.get("webui")
        if not (o or w) or self.remote_checking or time.time() - self.remote_at < REMOTE_EVERY:
            return
        self.remote_checking = True

        def read():
            return ((servers.probe_ollama(o["url"]) or {}) if o else None,
                    servers.webui_check(w) if w else None)

        def done(res, err):
            self.remote_checking, self.remote_at = False, time.time()
            if err:
                return
            oi, wi = res
            services = self.pages["services"]
            if o and servers.load().get("ollama") == o:
                services.show_remote("ollama", oi)
                self.pages["models"].show_server(servers.label(o), bool(oi.get("version")), None)
            if w and servers.load().get("webui") == w:
                services.show_remote("webui", wi)
        run_async(read, done)

    def _check_connection(self, s):
        """Check that Open WebUI reaches Ollama: on a state change, then every CONN_EVERY s."""
        services = self.pages["services"]
        key = (s["docker"], s["ollama"], s["webui"])
        if key != self.conn_key:
            self.conn, self.conn_key = None, key
        services.show_connection(s, self.conn)
        local = not servers.load().get("ollama")
        if s["docker"] != "active" or s["webui"] != "running" or (local and s["ollama"] != "active"):
            return
        if self.conn_checking or (self.conn is not None and time.time() - self.conn_at < CONN_EVERY):
            return
        self.conn_checking = True

        def read():
            res = subprocess.run(["sudo", "-n", BACKEND, "webui-ollama-check"], capture_output=True,
                                 text=True, timeout=30)
            try:
                return json.loads(res.stdout.strip().splitlines()[-1])
            except (ValueError, IndexError):
                return {"error": (res.stderr or res.stdout or "no answer").strip()[-300:]}

        def done(c, err):
            self.conn_checking = False
            self.conn, self.conn_at = (c if not err else {"error": str(err)}), time.time()
            if self.conn_key == key:
                services.show_connection(s, self.conn)
        run_async(read, done)

    def _status_tick(self):
        if not self.busy:
            self.update_status()
        return True

    # ------------------------------------------------------------ versions ----

    def check_versions(self):
        if self.checking:
            return
        self.checking = True

        def done(results, err):
            self.checking = False
            if err:
                self.toast(f"Version check failed: {err}")
                return
            for p in self.software:
                p.show_versions(results)
        run_async(versions.get_all, done)

    def check_for_updates(self):
        # Refresh apt's package lists first so apt-based "Latest" is current.
        self.exec_backend(["apt-refresh"], "Refreshing package lists")

    def _versions_tick(self):
        if not self.busy:
            self.check_versions()
        return True
