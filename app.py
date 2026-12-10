#!/usr/bin/env python3
"""Local AI Control Panel: run local models and set up a development laptop.

GTK 4 + libadwaita (python3-gi, gir1.2-adw-1 from Ubuntu's archive). The
pages live in ui/; hardware.py, catalog.py and versions.py do the reading.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))

from ui.common import APP_ID, ICON_NAME, load_css  # noqa: E402  (pins GTK 4 first)
from gi.repository import Adw, Gtk  # noqa: E402
from ui.window import Window  # noqa: E402


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)
        self.window = None

    def do_startup(self):
        Adw.Application.do_startup(self)
        Gtk.Window.set_default_icon_name(ICON_NAME)
        load_css()

    def do_activate(self):
        # Launching again while open just brings the window to the front.
        if self.window is None:
            self.window = Window(self)
        self.window.present()


if __name__ == "__main__":
    sys.exit(App().run(sys.argv))
