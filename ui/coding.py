"""Coding Tools: keep coding in VS Code with a free model from your Ollama
model server, through Ollama's extension or GitHub Copilot Chat."""
import subprocess

from gi.repository import Adw, Gdk, Gtk

import catalog
import coding
import servers
from ui.common import BACKEND, button, run_async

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
        self.ctx_group = g
        self.page.add(g)
        self._ctx_value = None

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
                names = [m["name"] for m in catalog.installed()]
                reachable = True
            except Exception:
                names, reachable = [], False
            ctx = None
            if not servers.load().get("ollama"):
                r = subprocess.run(["sudo", "-n", BACKEND, "ollama-context-get"], capture_output=True,
                                   text=True, timeout=10)
                ctx = r.stdout.strip() or "default"
            return {"models": names, "reachable": reachable, "vs": coding.vscode(), "ctx": ctx}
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
            self.ctx.set_subtitle("Below what coding tools need" if low else "")
        else:
            self.ctx_group.set_description(f"Set it on {where}, where the model server runs.")

    # ------------------------------------------------------------ actions ----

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
