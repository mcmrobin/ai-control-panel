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
            description="In the terminal and in VS Code. Local model adds a claude-local "
                        "command, so claude itself keeps using Claude. Claude Desktop's Code tab "
                        "always uses Claude.")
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
            description="Chats, Cowork and Code always use your Claude account: Claude Desktop "
                        "runs only Claude models, and its Code tab picks Anthropic's servers itself.")
        self.cd_note = Adw.ActionRow(subtitle="")
        self.cd_note.add_prefix(Gtk.Image(icon_name="dialog-information-symbolic"))
        g.add(self.cd_note)
        self.cd_restart = Adw.ActionRow(title="Restart Claude Desktop")
        self.cd_restart_btn = button("Restart", self._restart_cd, ("flat",))
        self.cd_restart.add_suffix(self.cd_restart_btn)
        g.add(self.cd_restart)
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

    def _context(self):
        """The context window to tell Claude Code: Ollama's setting on this
        computer, or what coding tools need (also what to set on another one)."""
        v = getattr(self, "_ctx_value", None)
        return int(v) if v and v.isdigit() else coding.CONTEXT_NEEDED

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
            migrated = coding.migrate(int(ctx) if ctx and ctx.isdigit() else coding.CONTEXT_NEEDED)
            return {"models": coding.coding_models(names), "reachable": reachable, "migrated": migrated,
                    "cc": coding.claude_code(), "cd": coding.claude_desktop(),
                    "vs": coding.vscode(), "ctx": ctx}
        run_async(read, self._show)

    def _show(self, d, err):
        if err:
            self.win.toast(f"Couldn't read the coding tools' settings: {err}")
            return
        self.models = d["models"]
        where = self._where()
        if d["migrated"]:
            self.win.toast("Claude Code's local model now runs as claude-local and in VS Code, not in Claude Desktop")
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
        if cc["mode"] == "local":
            m = cc.get("model")
            parts = []
            if cc["terminal"]:
                parts.append(f"In the terminal, run claude-local to use {m}; claude keeps using Claude.")
            if cc["vscode"]:
                parts.append(f"In VS Code, new Claude Code sessions use {m}.")
            note = " ".join(parts) + " Free; nothing goes to Anthropic."
            if (cc.get("url") or "").rstrip("/") != self._url().rstrip("/"):
                note += f" That isn't the model server picked in Services ({self._url()}); switch " \
                        "to Claude and back to update it."
        else:
            note = "Uses Claude with your subscription."
        if cc.get("error"):
            note += f" {cc['error']}, so the panel won't change it."
        if not cc.get("cli"):
            note += " The claude command isn't installed: curl -fsSL https://claude.ai/install.sh | bash"
        self.cc_note.set_subtitle(note)

        # Claude Desktop
        if not cd["installed"]:
            self.cd_note.set_subtitle("Claude Desktop isn't installed (Apps).")
        else:
            self.cd_note.set_subtitle("Every tab uses your Claude account.")
        running = cd["running"]
        self.cd_restart.set_visible(cd["installed"])
        self.cd_restart.set_title("Restart Claude Desktop" if running else "Open Claude Desktop")
        self.cd_restart_btn.set_label("Restart" if running else "Open")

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
                run_async(lambda: coding.set_claude_code_local(url, model, self._context()), self._done("Couldn't switch Claude Code"))
            self.win.confirm(
                "Use a local model in Claude Code?",
                f"The claude-local command and new Claude Code sessions in VS Code will use {model} "
                f"from Ollama on {self._where()}. The claude command and Claude Desktop keep using "
                "Claude. It's free, but much less capable: expect more mistakes on larger tasks.",
                "Use Local Model", go, cancel=self.refresh)
        else:
            run_async(coding.set_claude_code_claude, self._done("Couldn't switch Claude Code"))

    def _on_cc_model(self, *_):
        if getattr(self.cc_model, "_quiet", True) or self.cc_toggle.get_active_name() != "local":
            return
        model = self._chosen_model()
        if model:
            run_async(lambda: coding.set_claude_code_local(self._url(), model, self._context()), self._done("Couldn't switch Claude Code"))

    RESTART_WARNING = ("Claude Desktop closes and opens again. Let running chats, Cowork tasks and "
                       "Code sessions finish first: a reply or task that's still running stops, "
                       "and anything you've typed but not sent is lost.")

    def _restart_cd(self):
        if not coding.claude_desktop_pids():
            self._do_restart_cd()
            return
        self.win.confirm("Restart Claude Desktop?", self.RESTART_WARNING, "Restart",
                         self._do_restart_cd, destructive=True)

    def _do_restart_cd(self):
        self.cd_restart_btn.set_sensitive(False)

        def done(_r, err):
            self.cd_restart_btn.set_sensitive(True)
            if err:
                self.win.error("Couldn't restart Claude Desktop", str(err))
            self.refresh()
        run_async(coding.restart_claude_desktop, done)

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
                                                    then=lambda: self._ctx_changed(value)),
            cancel=self.refresh)

    def _ctx_changed(self, value):
        """Keep Claude Code's idea of the window in step with Ollama's."""
        self._ctx_value = value
        model = self._chosen_model()
        if self.cc_toggle.get_active_name() == "local" and model:
            run_async(lambda: coding.set_claude_code_local(self._url(), model, self._context()),
                      self._done("Couldn't update Claude Code", ok="Updated claude-local"))
        else:
            self.refresh()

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
