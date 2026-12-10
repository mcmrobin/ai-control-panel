"""Services: start/stop Docker, Ollama and Open WebUI, and who can reach them."""
import webbrowser

from gi.repository import Adw, Gtk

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

        self._service("docker", "Docker Engine", "Runs Open WebUI. Its volumes are kept when stopped.",
                      "docker-start", "docker-stop")
        self._service("ollama", "Ollama", "Runs the models. Other apps talk to it on port 11434.",
                      "ollama-start", "ollama-stop", net=("ollama-net", "11434"))
        g = self._service("webui", "Open WebUI", "Chat with your models in the browser, on port 3000.",
                          "webui-start", "webui-stop", net=("webui-net", "3000"))
        g.set_header_suffix(button("Open", lambda: webbrowser.open("http://localhost:3000"),
                                   ("flat",), icon="web-browser-symbolic"))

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
            nrow = Adw.ActionRow(title="Reachable from",
                                 subtitle=f"This laptop only (127.0.0.1:{port}), or any device "
                                          f"on your network (0.0.0.0:{port})")
            tg = Adw.ToggleGroup(valign=Gtk.Align.CENTER)
            tg.add(Adw.Toggle(name="local", label="Laptop"))
            tg.add(Adw.Toggle(name="network", label="Network"))
            tg.connect("notify::active-name", self._on_net, action, title)
            nrow.add_suffix(tg)
            group.add(nrow)
            self.net[key] = tg
        self.page.add(group)
        return group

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
            if not docker_on:
                show("webui", "Docker is off", False)
            else:
                up = s["webui"] == "running"
                show("webui", "Running" if up else ("Not installed" if s["webui"] == "missing" else "Stopped"), up)
                self.net["webui"].set_active_name(s["webui_net"])
        finally:
            self._updating = False
