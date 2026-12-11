"""Dialogs for using Ollama or Open WebUI on another computer: find them on the
network (or type an address), and sign in to Open WebUI."""
import re

from gi.repository import Adw, Gtk

import servers
from ui.common import button, run_async

KINDS = {"ollama": ("Ollama", servers.OLLAMA_PORT),
         "webui": ("Open WebUI", servers.WEBUI_PORTS[0])}


def _url(text, port):
    """'192.168.1.20', 'desk-pc:8080' or 'http://desk-pc:3000/' -> 'http://host:port'."""
    t = text.strip().rstrip("/")
    if not re.match(r"^https?://", t):
        t = "http://" + t
    m = re.match(r"^(https?)://([A-Za-z0-9.-]+)(?::(\d{1,5}))?$", t)
    if not m:
        return None
    return f"{m.group(1)}://{m.group(2)}:{m.group(3) or port}"


def _summary(f):
    if f["kind"] == "ollama":
        if f.get("auth"):
            return "Asks for a key, which the panel doesn't support"
        n = len(f.get("models") or [])
        return f"Ollama {f.get('version') or ''} · {n} model{'s' if n != 1 else ''}".replace("  ", " ")
    return f"{f.get('name') or 'Open WebUI'} {f.get('version') or ''}".strip()


class FindDialog:
    """Scan the network for `kind` ("ollama" or "webui") and let the user pick
    one, or type an address. on_pick(server dict) runs on a pick; on_close()
    whenever the dialog closes without one."""

    def __init__(self, win, kind, on_pick, on_close=None):
        self.win, self.kind, self.on_pick, self.on_close = win, kind, on_pick, on_close
        self.picked = False
        name, port = KINDS[kind]
        self.port = port
        self.dialog = Adw.Dialog(title=f"{name} on Another Computer", content_width=560,
                                 content_height=560)
        tv = Adw.ToolbarView()
        tv.add_top_bar(Adw.HeaderBar())
        page = Adw.PreferencesPage()
        tv.set_content(page)
        self.dialog.set_child(tv)
        self.dialog.connect("closed", lambda *_: (not self.picked and self.on_close and self.on_close()))

        self.found = Adw.PreferencesGroup(
            title="On your network",
            description=f"Computers on this network that share {name}. "
                        + ("Ollama has no sign-in: anyone on the network can use a shared one."
                           if kind == "ollama" else "You sign in with your account on that Open WebUI."))
        self.rescan = button("", self.scan, ("flat",), icon="view-refresh-symbolic", tooltip="Search again")
        self.found.set_header_suffix(self.rescan)
        page.add(self.found)
        self.rows = []

        manual = Adw.PreferencesGroup(
            title="Or type its address",
            description=f"Its name or IP address, with the port if it isn't {port}.")
        self.entry = Adw.EntryRow(title=f"Address, such as 192.168.1.20 or desk-pc:{port}")
        self.entry.set_show_apply_button(True)
        self.entry.connect("apply", lambda *_: self._try_address())
        manual.add(self.entry)
        page.add(manual)
        self.dialog.present(win)
        self.scan()

    def _clear(self):
        for r in self.rows:
            self.found.remove(r)
        self.rows = []

    def _add(self, row):
        self.found.add(row)
        self.rows.append(row)

    def scan(self):
        self._clear()
        row = Adw.ActionRow(title="Searching this network…",
                            subtitle="Takes up to half a minute.")
        row.add_prefix(Adw.Spinner())
        self._add(row)
        self.rescan.set_sensitive(False)

        def done(found, err):
            self.rescan.set_sensitive(True)
            self._clear()
            if err:
                self._add(Adw.ActionRow(title="Couldn't search the network", subtitle=str(err)))
                return
            mine = [f for f in found if f["kind"] == self.kind]
            if not mine:
                nets = ", ".join(str(n) for n in servers.local_networks()[0]) or "none"
                self._add(Adw.ActionRow(
                    title=f"No {KINDS[self.kind][0]} found",
                    subtitle=f"Searched {nets}. On the other computer it has to be shared with the "
                             "network (in this panel: Who can connect › Your network), and its "
                             "firewall has to allow the port."))
            for f in mine:
                r = Adw.ActionRow(title=servers.label(f), subtitle=f"{f['url']} · {_summary(f)}")
                r.add_prefix(Gtk.Image(icon_name="network-server-symbolic"))
                b = button("Use", lambda f=f: self._pick(f), ("suggested-action",))
                b.set_sensitive(not f.get("auth"))
                r.add_suffix(b)
                self._add(r)
            for k in servers.load()["known"]:
                if k.get("kind") == self.kind and k["url"] not in {f["url"] for f in mine}:
                    r = Adw.ActionRow(title=servers.label(k), subtitle=f"{k['url']} · used before, "
                                                                       "not answering now")
                    r.add_prefix(Gtk.Image(icon_name="network-offline-symbolic"))
                    r.add_suffix(button("Use", lambda k=k: self._pick(k), ("flat",)))
                    self._add(r)
        run_async(servers.discover, done)

    def _try_address(self):
        url = _url(self.entry.get_text(), self.port)
        if not url:
            self.win.toast("That isn't an address")
            return
        self.entry.set_sensitive(False)
        probe = servers.probe_ollama if self.kind == "ollama" else servers.probe_webui

        def done(info, err):
            self.entry.set_sensitive(True)
            if err or not info:
                self.win.toast(f"No {KINDS[self.kind][0]} answers at {url}")
                return
            if info.get("auth"):
                self.win.toast("That Ollama asks for a key, which the panel doesn't support")
                return
            host = url.split("//")[1].rsplit(":", 1)[0]
            self._pick({"kind": self.kind, "url": url, "host": host, "ip": host, **info})
        run_async(lambda: probe(url), done)

    def _pick(self, f):
        self.picked = True
        self.dialog.close()
        self.on_pick(f)


def sign_in(win, server, on_done, on_cancel=None):
    """Ask for an Open WebUI account (or API key), sign in, and keep only the
    session token, in the keyring. on_done(info) with {"user", "models", ...}."""
    d = Adw.AlertDialog(heading=f"Sign in to Open WebUI on {servers.label(server)}",
                        body="Use your account on that Open WebUI. The panel keeps only the "
                             "sign-in it gets back, in your keyring, not your password. Or paste "
                             "an API key (Settings › Account there).")
    group = Adw.PreferencesGroup()
    email = Adw.EntryRow(title="Email")
    password = Adw.PasswordEntryRow(title="Password")
    key = Adw.PasswordEntryRow(title="Or an API key")
    for r in (email, password, key):
        group.add(r)
    d.set_extra_child(group)
    d.add_response("cancel", "Cancel")
    d.add_response("go", "Sign In")
    d.set_response_appearance("go", Adw.ResponseAppearance.SUGGESTED)
    d.set_default_response("go")
    d.set_close_response("cancel")
    url = server["url"]

    def work():
        token = key.get_text().strip()
        if not token:
            token = servers.webui_sign_in(url, email.get_text().strip(), password.get_text())
        info = servers.webui_session(url, token)
        servers.set_secret(f"webui:{url}", f"Open WebUI sign-in ({url})", token)
        return info

    def on_response(_d, r):
        if r != "go":
            on_cancel and on_cancel()
            return
        if not key.get_text().strip() and not (email.get_text().strip() and password.get_text()):
            win.toast("Enter your email and password, or an API key")
            on_cancel and on_cancel()
            return

        def done(info, err):
            if err:
                win.error("Couldn't sign in", str(err))
                on_cancel and on_cancel()
                return
            on_done(info)
        run_async(work, done)
    d.connect("response", on_response)
    d.present(win)
    email.grab_focus()
