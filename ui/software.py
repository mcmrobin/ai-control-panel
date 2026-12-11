"""AI Stack / Apps / Dev Tools: installed and latest versions, install and update."""
import subprocess
import time

from gi.repository import Adw, Gtk

import requirements
import versions
from ui.common import button, label

REQUIRES = {"hf-server": requirements.hf_server, "chat-ui": requirements.chat_ui}

# Items with their own install routine in ai_backend.sh (repo setup etc.);
# other apt items are installed with the generic apt-install action.
SPECIAL_INSTALL = {"docker": "docker-install", "ollama": "ollama-install", "webui": "webui-install",
                   "claude": "claude-install", "vscode": "vscode-install", "gh": "gh-install",
                   "studio": "android-studio-install", "gcloud": "gcloud-install",
                   "chatui": "chatui-install"}
# Items installed into your home folder by user_actions.sh (no sudo).
USER_INSTALL = {"aws": "aws-cli-install", "hfserver": "hf-server-install"}

GROUPS = [
    ("stack", "AI Stack", "network-server-symbolic", versions.AI_STACK,
     "What runs your local models. Docker comes from Ubuntu, so its security fixes install "
     "automatically. Ollama, Open WebUI and the Hugging Face server and Chat UI have no apt "
     "repo: update them here. The Hugging Face server needs a recent NVIDIA graphics card; "
     "on a computer without one it's listed but can't be installed. Start, stop and network "
     "settings are on Services."),
    ("apps", "Apps", "view-app-grid-symbolic", versions.APPS,
     "Desktop apps. Claude Desktop and VS Code come from their makers' apt repos and update "
     "automatically. Android Studio is Google's official download: update it here (close it "
     "first)."),
    ("devtools", "Dev Tools", "utilities-terminal-symbolic", versions.DEV_TOOLS,
     "Languages and command-line tools, installed as Ubuntu packages, except GitHub CLI "
     "(GitHub's apt repo), Google Cloud CLI (Google's apt repo) and AWS CLI (AWS's installer, in your home folder). Ubuntu packages "
     "get security fixes automatically; other updates show here and in Software Updater."),
]


class SoftwarePage:
    def __init__(self, win, key, title, icon, items, note):
        self.win, self.key, self.title, self.icon, self.items = win, key, title, icon, items
        self.page = Adw.PreferencesPage()
        self.widget = self.page
        self.rows = {}
        self.results = None

        group = Adw.PreferencesGroup(title=title)
        box = Gtk.Box(spacing=8, valign=Gtk.Align.CENTER)
        self.checked = label("", ("dim-label", "caption"))
        box.append(self.checked)
        self.check_btn = button("Check for updates", win.check_for_updates, ("flat",),
                                icon="view-refresh-symbolic")
        box.append(self.check_btn)
        group.set_header_suffix(box)

        for item in items:
            row = Adw.ActionRow(title=item["name"], subtitle="Checking…", use_markup=False)
            launch = None
            if item.get("launch"):
                launch = button("Open", lambda cmd=item["launch"]: self.launch(cmd), ("flat",))
                launch.set_sensitive(False)
                row.add_suffix(launch)
            action = button("…", lambda it=item: self.action(it))
            action.set_sensitive(False)
            action.set_size_request(110, -1)
            row.add_suffix(action)
            group.add(row)
            self.rows[item["key"]] = {"item": item, "row": row, "action": action,
                                      "launch": launch, "info": None}
        self.page.add(group)
        # The note goes under the list, so it doesn't squeeze the header.
        self.page.add(Adw.PreferencesGroup(description=note + " Hover a row for details."))

    def on_show(self):
        pass

    def on_hardware(self):
        if self.results is not None:
            self.show_versions(self.results)

    def set_busy(self, busy):
        self.check_btn.set_sensitive(not busy)

    def show_versions(self, results):
        self.results = results
        for key, r in self.rows.items():
            item, info = r["item"], results.get(key) or {}
            r["info"] = info
            ver_re = item.get("ver_re")
            installed, latest = info.get("installed"), info.get("latest")
            partial = bool(installed and info.get("missing"))
            parts = []
            if installed:
                parts.append(f"Installed {versions.short_version(installed, ver_re)}"
                             + (" (partial)" if partial else ""))
            elif key == "webui" and info.get("error"):
                parts.append("Stopped")
            else:
                parts.append("Not installed")
            if latest:
                lt = versions.short_version(latest, ver_re)
                if info.get("update") and installed and lt == versions.short_version(installed, ver_re):
                    lt += " (new build)"  # same upstream version, new package revision
                parts.append(f"Latest {lt}")
            parts.append("Updates automatically" if info.get("auto") else "Manual updates")
            check = REQUIRES.get(item.get("requires"))
            met, why = check(self.win.hw) if check and self.win.hw else (True, [])
            if not met:
                parts = [requirements.sentence(why)]
            r["row"].set_subtitle(" · ".join(parts))
            r["row"].set_tooltip_text(self._detail(info))

            btn = r["action"]
            for c in ("suggested-action", "flat"):
                btn.remove_css_class(c)
            if not met and not installed:
                btn.set_label("Can't install")
                btn.add_css_class("flat")
                btn.set_sensitive(False)
            elif info.get("update"):
                btn.set_label("Update")
                btn.add_css_class("suggested-action")
                btn.set_sensitive(True)
            elif key == "webui" and not installed and self.win.webui_state != "missing":
                btn.set_label("Start it first")  # stopped: start it to read its version
                btn.add_css_class("flat")
                btn.set_sensitive(False)
            elif not installed or partial:
                btn.set_label("Install")
                btn.add_css_class("suggested-action")
                btn.set_sensitive(True)
            else:
                btn.set_label("Up to date")
                btn.add_css_class("flat")
                btn.set_sensitive(False)
            if r["launch"]:
                r["launch"].set_sensitive(bool(installed))
        self.checked.set_label(time.strftime("Checked %H:%M"))

    @staticmethod
    def _detail(info):
        parts = []
        if info.get("installed"):
            parts.append(f"Installed: {info['installed']}")
        if info.get("latest") and info.get("latest") != info.get("installed"):
            parts.append(f"Latest: {info['latest']}")
        if info.get("missing") and info.get("installed"):
            parts.append("Missing: " + ", ".join(info["missing"]))
        if info.get("auto_detail"):
            parts.append(f"Auto-update: {info['auto_detail']}")
        if info.get("error"):
            parts.append(info["error"])
        return "\n".join(parts) or None

    def action(self, item):
        info = self.rows[item["key"]]["info"] or {}
        pkgs = item.get("pkgs", [item.get("pkg")])
        user = item["key"] in USER_INSTALL
        if user:
            verb = "Update" if info.get("update") else "Install"
            args = [USER_INSTALL[item["key"]]]
        elif info.get("update"):
            verb = "Update"
            if item["kind"] == "apt":
                args = ["apt-upgrade"] + list(dict.fromkeys([item["pkg"]] + pkgs))
            else:
                args = {"ollama": ["ollama-update"], "webui": ["webui-update"],
                        "android-studio": ["android-studio-install"],
                        "chat-ui": ["chatui-update"]}[item["kind"]]
        else:
            verb = "Install"
            args = [SPECIAL_INSTALL[item["key"]]] if item["key"] in SPECIAL_INSTALL \
                else ["apt-install"] + pkgs
        detail = ""
        if item["kind"] == "apt" and verb == "Install":
            detail = "Packages: " + " ".join(pkgs) + "\n\n"
        elif item["kind"] == "android-studio":
            detail = ("Downloads about 1.6 GB from Google, checks its SHA-256 and unpacks it to "
                      "/opt/android-studio. Close Android Studio first. Your settings and Android "
                      "SDK are kept.\n\n")
            if verb == "Install":
                detail += ("Also installs USB debugging rules and adds you to the kvm group for "
                           "the emulator (log out and back in for that to apply).\n\n")
        elif item["kind"] == "hf-server":
            detail = ("Installs Hugging Face's Transformers server with PyTorch (several GB) in its "
                      "own Python environment in ~/.local/share/ai-control-panel, and a service "
                      "that runs it on http://localhost:8000 when you start it on Services. It only "
                      "serves models already downloaded on the Models page.\n\n")
        elif item["kind"] == "chat-ui":
            detail = ("Pulls Hugging Face's Chat UI Docker image (with its MongoDB database) and "
                      "sets it up to chat with the Hugging Face server, at http://localhost:3001. "
                      "Your chats are kept in its Docker volume.\n\n")
        elif item["kind"] == "aws-cli":
            detail = ("Downloads AWS's official installer (about 80 MB), checks AWS's signature "
                      "and installs it to ~/.local/aws-cli for your user only. Your AWS settings "
                      "and credentials in ~/.aws are kept.\n\n")
        self.win.confirm(f"{verb} {item['name']}?", detail + "This can take a few minutes.", verb,
                         lambda: self.win.exec_backend(
                             args, f"{'Updating' if verb == 'Update' else 'Installing'} {item['name']}",
                             user=user))

    def launch(self, cmd):
        try:
            subprocess.Popen([cmd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
        except FileNotFoundError:
            self.win.toast(f"'{cmd}' was not found")
