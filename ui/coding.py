"""Coding Tools: keep coding in VS Code with a free model from your Ollama
model server, through Ollama's extension or GitHub Copilot Chat."""
import subprocess

from gi.repository import Adw, Gdk, Gtk

import catalog
import coding
import hardware
import origins
import servers
from ui.common import BACKEND, button, clear, group_add, label, run_async

CONTEXTS = [("default", "Ollama's default"), ("8192", "8k tokens"), ("16384", "16k tokens"),
            ("32768", "32k tokens"), ("65536", "64k tokens"), ("131072", "128k tokens")]


class CodingPage:
    title = "Coding Tools"
    icon = "applications-engineering-symbolic"

    def __init__(self, win):
        self.win = win
        self.page = Adw.PreferencesPage()
        self.widget = self.page

        intro = Adw.PreferencesGroup(
            description="When you reach your Claude limit, keep coding in VS Code's chat with a "
                        "free model from your model server (Services). It's private and costs "
                        "nothing, but it's much less capable than Claude, and slow without a "
                        "strong GPU. Claude Code and Claude Desktop keep using your subscription.")
        self.page.add(intro)

        # ---- VS Code
        g = Adw.PreferencesGroup(
            title="VS Code",
            description="Your Ollama models show up in the model picker of VS Code's chat, next "
                        "to the others. Pick one when you want to work for free; nothing to "
                        "switch back.")
        self.vs_open = button("Open VS Code", coding.open_vscode, ("flat",))
        g.set_header_suffix(self.vs_open)
        self.vs_ollama = Adw.ActionRow(title="Ollama extension")
        self.vs_ollama_btn = button("Install", self._install, ("suggested-action",))
        self.vs_ollama.add_suffix(self.vs_ollama_btn)
        g.add(self.vs_ollama)
        self.vs_copilot = Adw.ExpanderRow(title="GitHub Copilot Chat",
                                          subtitle="Can also use your Ollama models, without a "
                                                   "paid Copilot plan")
        self.vs_copilot_steps = Adw.ActionRow()
        self.vs_copilot_steps.set_subtitle_selectable(True)
        self.vs_copilot_steps.add_suffix(button("", self._copy_url, ("flat",), icon="edit-copy-symbolic",
                                                tooltip="Copy the model server's address"))
        self.vs_copilot.add_row(self.vs_copilot_steps)
        g.add(self.vs_copilot)
        self.vs_models = Adw.ActionRow(title="Models on your model server")
        self.vs_models.add_prefix(Gtk.Image(icon_name="dialog-information-symbolic"))
        g.add(self.vs_models)
        self.vs_group = g
        self.page.add(g)

        # ---- Context length (this computer's Ollama only)
        g = Adw.PreferencesGroup(
            title="Context Length",
            description="How much text a model can keep in mind at once. Coding tools need 64k "
                        "tokens or more, or they lose track of files and tools. More uses more "
                        "memory, so a model that fits at the default may run slower or spill out "
                        "of the GPU at 64k.")
        self.ctx = Adw.ComboRow(title="For every model on this computer's Ollama",
                                model=Gtk.StringList.new([t for _, t in CONTEXTS]))
        self.ctx._quiet = True
        self.ctx.connect("notify::selected", self._on_ctx)
        g.add(self.ctx)
        self.saver = Adw.SwitchRow(
            title="Memory saver",
            subtitle="Flash attention and an 8-bit context cache: the context takes about half "
                     "the memory, with almost no loss in quality.")
        self.saver._quiet = True
        self.saver.connect("notify::active", self._on_saver)
        g.add(self.saver)
        self.ctx_group = g
        self.page.add(g)
        self._ctx_value = None

        # ---- How the installed models fit with that context
        self.fit_group = Adw.PreferencesGroup(title="Your Models with This Context")
        self.page.add(self.fit_group)

    # ------------------------------------------------------------ helpers ----

    def _url(self):
        return servers.ollama_url()

    def _where(self):
        o = servers.load().get("ollama")
        return servers.label(o) if o else "this computer"

    def _copy_url(self):
        Gdk.Display.get_default().get_clipboard().set(self._url())
        self.win.toast(f"Copied {self._url()}")

    # ------------------------------------------------------------ refresh ----

    def on_show(self):
        self.refresh()

    def refresh(self):
        def read():
            try:
                installed = catalog.installed()
                reachable = True
            except Exception:
                installed, reachable = [], False
            names = [m["name"] for m in installed]
            ctx = None
            if not servers.load().get("ollama"):
                r = subprocess.run(["sudo", "-n", BACKEND, "ollama-context-get"], capture_output=True,
                                   text=True, timeout=10)
                ctx = r.stdout.strip() or "default"
                if self.win.hw:   # the context and cache type the ratings use
                    self.win.hw["ollama"] = hardware.ollama_settings()
            return {"models": names, "reachable": reachable, "vs": coding.vscode(), "ctx": ctx,
                    "installed": installed}
        run_async(read, self._show)

    def _show(self, d, err):
        if err:
            self.win.toast(f"Couldn't read the coding tools' settings: {err}")
            return
        where = self._where()
        vs = d["vs"]

        # VS Code
        self.vs_group.set_sensitive(vs["installed"])
        if not vs["installed"]:
            self.vs_group.set_description("VS Code isn't installed (Dev Tools).")
        self.vs_open.set_visible(vs["installed"])
        have = coding.VSCODE_EXT.lower() in vs["extensions"]
        remote = servers.load().get("ollama")
        self.vs_ollama.set_subtitle(("Installed. " if have else "") +
                                    "Adds your Ollama models to the model picker in VS Code's chat. Free." +
                                    (f" It looks for Ollama on this computer; for the model server on "
                                     f"{where}, use Copilot Chat below." if remote else ""))
        self.vs_ollama_btn.set_visible(not have)
        names = d["models"]
        if not d["reachable"]:
            self.vs_models.set_subtitle(f"Ollama on {where} isn't answering (Services).")
        elif not names:
            self.vs_models.set_subtitle("None yet. Download one in Models; a model marked Fast works best.")
        else:
            self.vs_models.set_subtitle(f"On {where}: " + ", ".join(names) + ". Bigger models "
                                        "handle code and tools much better, if they run well here.")
        self.vs_copilot_steps.set_subtitle(
            "In VS Code's chat, open the model picker, choose Manage Models, and pick Ollama. "
            + (f"Set its address to {self._url()}." if remote else
               "It finds this computer's Ollama by itself."))

        # Context length
        self.ctx_group.set_visible(d["ctx"] is not None)
        if d["ctx"] is not None:
            self._ctx_value = d["ctx"]
            names = [n for n, _ in CONTEXTS]
            self.ctx._quiet = True
            self.ctx.set_selected(names.index(d["ctx"]) if d["ctx"] in names else 0)
            self.ctx._quiet = False
            low = d["ctx"] == "default" or int(d["ctx"]) < coding.CONTEXT_NEEDED
            self.ctx.set_subtitle("Below the 64k coding tools need" if low else "Enough for coding tools")
            self.saver._quiet = True
            self.saver.set_active(catalog.kv_cache_type(self.win.hw or {}) != "f16")
            self.saver._quiet = False
        else:
            self.ctx_group.set_description(f"Set it on {where}, where the model server runs.")
        self._show_fit(d)

    def _show_fit(self, d):
        """Each installed model's badge at the rated context: what VS Code's
        chat will get. Only for this computer's Ollama (the panel knows its hardware)."""
        clear(self.fit_group)
        hw = self.win.hw
        show = d["ctx"] is not None and bool(d["installed"]) and bool(hw)
        self.fit_group.set_visible(show)
        self.vs_models.set_visible(not show)   # the list below says it better
        if not show:
            return
        ctx = catalog.rated_context(hw)
        self.fit_group.set_description(
            f"Rated for a {catalog.ktokens(ctx)} context, with the memory saver "
            f"{'on' if catalog.kv_cache_type(hw) != 'f16' else 'off'}. The context's memory "
            "depends on how a model is built, not just its size: two models of the same size "
            "can need very different amounts. A model marked Fast replies quickly in VS Code.")
        order = {lvl: i for i, lvl in enumerate(catalog.FIT_LABELS)}
        rows = []
        for m in d["installed"]:
            level, why = catalog.installed_fit(m, hw)
            rows.append((order.get(level, 9), m["name"], level, why))
        for _o, name, level, why in sorted(rows):
            row = Adw.ActionRow(title=name, subtitle=why[:1].upper() + why[1:], use_markup=False)
            o = origins.origin(name)
            flag = label(o["flag"], ("flag",))
            flag.set_valign(Gtk.Align.CENTER)
            flag.set_tooltip_text(origins.describe(o))
            row.add_prefix(flag)
            b = label(catalog.FIT_LABELS[level], ("badge", level if level != "disk" else "ok"))
            b.set_valign(Gtk.Align.CENTER)
            row.add_suffix(b)
            group_add(self.fit_group, row)

    # ------------------------------------------------------------ actions ----

    def _on_saver(self, *_):
        if self.saver._quiet:
            return
        on = self.saver.get_active()
        self.win.confirm(
            "Turn on the memory saver?" if on else "Turn off the memory saver?",
            "Ollama restarts, which stops any chat that's answering right now.",
            "Turn On" if on else "Turn Off",
            lambda: self.win.exec_backend(["ollama-memory-saver", "on" if on else "off"],
                                          "Changing Ollama's memory saver", then=self.refresh),
            cancel=self.refresh)

    def _on_ctx(self, *_):
        if self.ctx._quiet:
            return
        value = CONTEXTS[self.ctx.get_selected()][0]
        if value == self._ctx_value:
            return
        self.win.confirm(
            "Change the context length?",
            "Ollama restarts, which stops any chat that's answering right now.",
            "Change", lambda: self.win.exec_backend(["ollama-context", value], "Changing context length",
                                                    then=self.refresh),
            cancel=self.refresh)

    def _install(self):
        self.win.toast("Installing the Ollama extension…")

        def done(_res, err):
            if err:
                self.win.error("Couldn't install the Ollama extension", str(err))
            else:
                self.win.toast("Installed the Ollama extension. Restart VS Code if it's open.")
            self.refresh()
        run_async(lambda: coding.install_extension(coding.VSCODE_EXT), done)
