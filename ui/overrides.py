"""Overrides: the panel's safe defaults, and the switches that go past them.
Each switch asks you to accept the risk before it turns on."""
from gi.repository import Adw, Gtk

import overrides
import requirements
from ui import risk


class OverridesPage:
    title = "Overrides"
    icon = "dialog-warning-symbolic"

    def __init__(self, win):
        self.win = win
        self.page = Adw.PreferencesPage(
            description="The panel's defaults keep you on the safe side. These switches go past "
                        "them, at your own risk: each asks you to accept that risk first, and "
                        "every acceptance is logged in ~/.config/ai-control-panel/acknowledgements.log.")
        self.widget = self.page
        self._quiet = False

        g = Adw.PreferencesGroup(
            title="Model Servers",
            description="Ollama and the Hugging Face server share this computer's graphics card and "
                        "memory. By default only one runs at a time, unless this computer has enough "
                        "for both: starting one stops the other.")
        self.both = Adw.SwitchRow(title="Let both model servers run at once")
        self.both.connect("notify::active", self._on_both)
        g.add(self.both)
        self.page.add(g)

        g = Adw.PreferencesGroup(
            title="Models",
            description="Only models made in the United States are listed by default. This is off "
                        "again every time the panel starts.")
        self.foreign = Adw.SwitchRow(title="Show models made outside the United States",
                                     subtitle="At your own risk: you alone are liable for downloading "
                                              "and using them.")
        self.foreign.connect("notify::active", self._on_foreign)
        g.add(self.foreign)
        self.page.add(g)

        g = Adw.PreferencesGroup(
            title="Minimum Requirements",
            description="These can't be overridden: software this computer can't run stays listed, "
                        "but can't be installed or started.")
        self.req_rows = {}
        for key, name in (("hf-server", "Hugging Face server"), ("chat-ui", "Hugging Face Chat UI")):
            row = Adw.ActionRow(title=name, subtitle="Checking…", subtitle_selectable=True)
            icon = Gtk.Image()
            row.add_prefix(icon)
            row._icon = icon
            g.add(row)
            self.req_rows[key] = row
        self.page.add(g)

    def _set(self, row, value):
        self._quiet = True
        row.set_active(value)
        self._quiet = False

    def refresh(self):
        hw = self.win.hw
        if not hw:
            return
        ok, reason = requirements.both_servers(hw)
        reason = reason[:1].upper() + reason[1:] + "."
        if ok:
            self._set(self.both, True)
            self.both.set_sensitive(False)
            self.both.set_subtitle(f"Allowed on this computer, no override needed. {reason}")
        else:
            self._set(self.both, overrides.load()["both_servers"])
            self.both.set_sensitive(True)
            self.both.set_subtitle(f"{reason} On at your own risk: models and apps may run out of "
                                   "memory or crash.")
        for key, check in (("hf-server", requirements.hf_server), ("chat-ui", requirements.chat_ui)):
            met, why = check(hw)
            row = self.req_rows[key]
            row.set_subtitle("Met: it can be installed on AI Stack." if met else requirements.sentence(why))
            row._icon.set_from_icon_name("emblem-ok-symbolic" if met else "dialog-warning-symbolic")
            row._icon.remove_css_class("success" if not met else "warning")
            row._icon.add_css_class("success" if met else "warning")
        self.sync_foreign()

    def sync_foreign(self):
        self._set(self.foreign, self.win.pages["models"].show_foreign)

    def _on_both(self, row, _p):
        if self._quiet:
            return
        data = overrides.load()
        if not row.get_active():
            data["both_servers"] = False
            overrides.save(data)
            self.refresh()
            self.win.update_status()
            return

        def accept():
            data["both_servers"] = True
            overrides.save(data)
            self.refresh()
            self.win.update_status()
        _ok, reason = requirements.both_servers(self.win.hw)
        risk.confirm_both(self.win, reason, accept, lambda: self._set(row, False))

    def _on_foreign(self, row, _p):
        if self._quiet:
            return
        models = self.win.pages["models"]
        if not row.get_active():
            models._set_foreign(False)
            return
        risk.confirm_show(self.win, lambda: models._set_foreign(True),
                          lambda: self._set(row, False))

    def on_show(self):
        self.refresh()
