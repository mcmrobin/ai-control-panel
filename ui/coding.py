"""Coding Tools: pick, per tool, whether it uses Claude (your subscription) or
a model from your Ollama model server (free)."""
import subprocess

from gi.repository import Adw, Gdk, Gtk

import catalog
import coding
import servers
from ui.common import BACKEND, button, run_async

CONTEXTS = [("default", "Ollama's default"), ("8192", "8k tokens"), ("16384", "16k tokens"),
            ("32768", "32k tokens"), ("65536", "64k tokens"), ("131072", "128k tokens")]


def _toggle(callback):
    tg = Adw.ToggleGroup(valign=Gtk.Align.CENTER)
    tg.add(Adw.Toggle(name="claude", label="Claude"))
    tg.add(Adw.Toggle(name="local", label="Local model"))
    tg._quiet = False
    tg.connect("notify::active-name", lambda t, _p: None if t._quiet else callback(t.get_active_name()))
    return tg


def _set(tg, name):
    tg._quiet = True
    tg.set_active_name(name)
    tg._quiet = False


class CodingPage:
    title = "Coding Tools"
    icon = "applications-engineering-symbolic"

    def __init__(self, win):
        self.win = win
        self.models = []          # model names on the chosen Ollama server
        self.page = Adw.PreferencesPage()
        self.widget = self.page

        intro = Adw.PreferencesGroup(
            description="Pick where each tool gets its model. Claude uses your Claude "
                        "subscription: it counts toward your plan's usage limits, with no extra "
                        "charge. Local model uses a model from your model server (Services): "
                        "free and private, but much less capable than Claude, and slow without a "
                        "strong GPU.")
        self.page.add(intro)

        # ---- Claude Code
        g = Adw.PreferencesGroup(
            title="Claude Code",
            description="The claude command, its VS Code extension, and the Code tab in Claude "
                        "Desktop. Applies to sessions started after you switch.")
        row = Adw.ActionRow(title="Model from")
        self.cc_toggle = _toggle(self._on_cc)
        row.add_suffix(self.cc_toggle)
        g.add(row)
        self.cc_model = Adw.ComboRow(title="Local model", model=Gtk.StringList())
        self.cc_model.connect("notify::selected", self._on_cc_model)
        g.add(self.cc_model)
        self.cc_note = Adw.ActionRow(subtitle="")
        self.cc_note_icon = Gtk.Image(icon_name="dialog-information-symbolic")
        self.cc_note.add_prefix(self.cc_note_icon)
        g.add(self.cc_note)
        self.page.add(g)

        # ---- Claude Desktop
        g = Adw.PreferencesGroup(
            title="Claude Desktop",
            description="Chats and Cowork in the desktop app. In local mode it runs without your "
                        "Claude account (Anthropic's third-party mode), so your claude.ai chats and "
                        "projects aren't there until you switch back. Quit and reopen Claude Desktop "
                        "after switching.")
        row = Adw.ActionRow(title="Model from")
        self.cd_toggle = _toggle(self._on_cd)
        row.add_suffix(self.cd_toggle)
        g.add(row)
        self.cd_note = Adw.ActionRow(subtitle="")
        self.cd_note.add_prefix(Gtk.Image(icon_name="dialog-information-symbolic"))
        g.add(self.cd_note)
        self.cd_group = g
        self.page.add(g)

        # ---- VS Code
        g = Adw.PreferencesGroup(
            title="VS Code",
            description="Claude Code's extension follows the Claude Code switch above. For a "
                        "free model in VS Code's own chat, add Ollama's extension.")
        self.vs_claude = Adw.ActionRow(title="Claude Code extension")
        self.vs_claude_btn = button("Install", lambda: self._install(coding.CLAUDE_EXT, "Claude Code"),
                                    ("flat",))
        self.vs_claude.add_suffix(self.vs_claude_btn)
        g.add(self.vs_claude)
        self.vs_ollama = Adw.ActionRow(title="Ollama extension")
        self.vs_ollama_btn = button("Install", lambda: self._install(coding.VSCODE_EXT, "Ollama"),
                                    ("suggested-action",))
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

    def _chosen_model(self):
        i = self.cc_model.get_selected()
        return self.models[i] if 0 <= i < len(self.models) else None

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
            return {"models": coding.coding_models(names), "reachable": reachable,
                    "cc": coding.claude_code(), "cd": coding.claude_desktop(),
                    "vs": coding.vscode(), "ctx": ctx}
        run_async(read, self._show)

    def _show(self, d, err):
        if err:
            self.win.toast(f"Couldn't read the coding tools' settings: {err}")
            return
        self.models = d["models"]
        where = self._where()
        cc, cd, vs = d["cc"], d["cd"], d["vs"]

        # model list
        self.cc_model._quiet = True
        self.cc_model.set_model(Gtk.StringList.new(self.models or ["No models on the model server"]))
        if cc.get("model") in self.models:
            self.cc_model.set_selected(self.models.index(cc["model"]))
        self.cc_model.set_sensitive(bool(self.models))
        self.cc_model._quiet = False
        self.cc_model.set_subtitle(f"From Ollama on {where}" if d["reachable"] else
                                   f"Ollama on {where} isn't answering")

        # Claude Code
        _set(self.cc_toggle, cc["mode"])
        self.cc_toggle.set_sensitive(not cc.get("error"))
        if cc.get("error"):
            note = f"Can't change it: {cc['error']}."
        elif cc["mode"] == "local":
            note = f"Uses {cc.get('model')} at {cc.get('url')}. Free; nothing goes to Anthropic."
            if cc.get("url", "").rstrip("/") != self._url().rstrip("/"):
                note += f" That isn't the model server picked in Services ({self._url()}); switch " \
                        "to Claude and back to update it."
        elif cc.get("other_url"):
            note = f"Its settings point it at {cc['other_url']}, set outside this panel."
        else:
            note = "Uses Claude with your subscription."
        self.cc_note.set_subtitle(note)

        # Claude Desktop
        self.cd_group.set_visible(True)
        _set(self.cd_toggle, cd["mode"])
        self.cd_toggle.set_sensitive(cd["installed"] or cd["mode"] == "local")
        if not cd["installed"]:
            self.cd_note.set_subtitle("Claude Desktop isn't installed (Apps).")
        elif cd["mode"] == "local":
            self.cd_note.set_subtitle(f"Uses {len(cd.get('models') or [])} models at {cd.get('url')}. "
                                      "Set for every account on this computer.")
        else:
            self.cd_note.set_subtitle("Uses your Claude account.")

        # VS Code
        ext = vs["extensions"]
        self.vs_group.set_sensitive(vs["installed"])
        if not vs["installed"]:
            self.vs_group.set_description("VS Code isn't installed (Dev Tools).")

        def ext_row(row, btn, ext_id, text):
            have = ext_id.lower() in ext
            row.set_subtitle(("Installed. " if have else "") + text)
            btn.set_visible(not have)
        ext_row(self.vs_claude, self.vs_claude_btn, coding.CLAUDE_EXT,
                "Uses Claude or a local model, following Claude Code above.")
        remote = servers.load().get("ollama")
        ext_row(self.vs_ollama, self.vs_ollama_btn, coding.VSCODE_EXT,
                "Adds Ollama models to the model picker in VS Code's chat. Free." +
                (f" It looks for Ollama on this computer; for the model server on {where}, use "
                 "Copilot Chat below." if remote else ""))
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

    def _on_cc(self, mode):
        if mode == "local":
            model = self._chosen_model()
            if not model:
                self.win.toast("Download a model first (Models), then pick it here")
                self.refresh()
                return
            url = self._url()

            def go():
                run_async(lambda: coding.set_claude_code_local(url, model), self._done("Couldn't switch Claude Code"))
            self.win.confirm(
                "Use a local model in Claude Code?",
                f"Claude Code will use {model} from Ollama on {self._where()} instead of Claude, in "
                "the terminal, VS Code and Claude Desktop's Code tab. It's free, but much less "
                "capable: expect more mistakes on larger tasks. Sessions already open keep Claude.",
                "Use Local Model", go, cancel=self.refresh)
        else:
            run_async(coding.set_claude_code_claude, self._done("Couldn't switch Claude Code"))

    def _on_cc_model(self, *_):
        if getattr(self.cc_model, "_quiet", True) or self.cc_toggle.get_active_name() != "local":
            return
        model = self._chosen_model()
        if model:
            run_async(lambda: coding.set_claude_code_local(self._url(), model), self._done("Couldn't switch Claude Code"))

    def _on_cd(self, mode):
        if mode == "local":
            if not self.models:
                self.win.toast("Download a model first (Models)")
                self.refresh()
                return
            chosen = self._chosen_model()
            models = ([chosen] if chosen else []) + [m for m in self.models if m != chosen]
            self.win.confirm(
                "Use local models in Claude Desktop?",
                f"Claude Desktop will use the models on Ollama on {self._where()} instead of your "
                "Claude account, for everyone who uses this computer. Your claude.ai chats and "
                "projects aren't shown in this mode. Quit and reopen Claude Desktop to switch.",
                "Use Local Models",
                lambda: self.win.exec_backend(["claude-desktop-gateway", "on", self._url()] + models,
                                              "Setting up Claude Desktop", then=self.refresh),
                cancel=self.refresh)
        else:
            self.win.exec_backend(["claude-desktop-gateway", "off"], "Setting up Claude Desktop",
                                  then=self.refresh)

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

    def _install(self, ext, name):
        self.win.toast(f"Installing the {name} extension…")
        run_async(lambda: coding.install_extension(ext),
                  self._done(f"Couldn't install the {name} extension", f"Installed the {name} extension"))

    def _done(self, failed, ok="Switched Claude Code"):
        def done(_res, err):
            if err:
                self.win.error(failed, str(err))
            else:
                self.win.toast(ok)
            self.refresh()
        return done
