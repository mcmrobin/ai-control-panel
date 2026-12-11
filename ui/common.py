"""Shared constants and small helpers for the GTK pages."""
import os
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
# The privileged helper lives in the repo, so the repo can sit anywhere.
# Its exact path must match the sudoers rule (see README).
BACKEND = os.path.join(REPO, "ai_backend.sh")
# Installs into your home folder; runs as you, without sudo.
USER_ACTIONS = os.path.join(REPO, "user_actions.sh")

# One name everywhere: window title, sidebar and launcher.
APP_TITLE = "AI Control Panel"
# Must match the .desktop file's name (packaging/install-desktop.sh) so the
# dock shows the launcher's icon for the window. Also makes the app single
# instance: launching it again brings the open window to the front.
APP_ID = "io.github.mcmrobin.AIControlPanel"
ICON_NAME = "utilities-system-monitor"

CSS = b"""
.badge { border-radius: 99px; padding: 2px 10px; font-weight: bold; font-size: smaller; }
.badge.gpu  { background: color-mix(in srgb, var(--success-color) 20%, transparent); color: var(--success-color); }
.badge.ok   { background: color-mix(in srgb, var(--accent-color) 20%, transparent); color: var(--accent-color); }
.badge.slow { background: color-mix(in srgb, var(--warning-color) 20%, transparent); color: var(--warning-color); }
.badge.big, .badge.disk, .badge.server { background: color-mix(in srgb, var(--error-color) 15%, transparent); color: var(--error-color); }
.status-on  { color: var(--success-color); font-weight: bold; }
.status-off { color: var(--error-color); font-weight: bold; }
.size { font-feature-settings: "tnum"; }
.flag { font-size: 1.3em; }
levelbar.fine block.filled { background: var(--accent-bg-color); }
levelbar.near block.filled { background: var(--warning-bg-color); }
levelbar.over block.filled { background: var(--error-bg-color); }
"""


def load_css():
    provider = Gtk.CssProvider()
    provider.load_from_data(CSS)
    from gi.repository import Gdk
    Gtk.StyleContext.add_provider_for_display(
        Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def run_async(fn, done=None):
    """Run fn() on a worker thread; call done(result, error) on the GTK thread."""
    def worker():
        try:
            result, error = fn(), None
        except Exception as e:  # report, never crash the window
            result, error = None, e
        if done:
            GLib.idle_add(lambda: (done(result, error), False)[1])
    threading.Thread(target=worker, daemon=True).start()


def label(text="", css=(), xalign=0.0, wrap=False, selectable=False):
    lbl = Gtk.Label(label=text, xalign=xalign, wrap=wrap, selectable=selectable)
    for c in css:
        lbl.add_css_class(c)
    return lbl


def button(text, callback, css=(), icon=None, tooltip=None):
    btn = Gtk.Button(valign=Gtk.Align.CENTER)
    if icon and text:
        btn.set_child(Adw.ButtonContent(icon_name=icon, label=text))
    elif icon:
        btn.set_icon_name(icon)
    else:
        btn.set_label(text)
    for c in css:
        btn.add_css_class(c)
    if tooltip:
        btn.set_tooltip_text(tooltip)
    btn.connect("clicked", lambda *_: callback())
    return btn


def clear(container):
    """Remove every child of a Gtk.ListBox / Gtk.Box / Adw.PreferencesGroup."""
    if isinstance(container, Adw.PreferencesGroup):
        for row in list(getattr(container, "_rows", [])):
            container.remove(row)
        container._rows = []
        return
    child = container.get_first_child()
    while child:
        nxt = child.get_next_sibling()
        container.remove(child)
        child = nxt


def group_add(group, row):
    """Adw.PreferencesGroup.add that remembers rows so clear() can remove them."""
    group.add(row)
    if not hasattr(group, "_rows"):
        group._rows = []
    group._rows.append(row)
    return row


def set_badge(lbl, level, text):
    for c in ("gpu", "ok", "slow", "big", "disk", "server"):
        lbl.remove_css_class(c)
    lbl.add_css_class("badge")
    lbl.add_css_class(level)
    lbl.set_label(text)
