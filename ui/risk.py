"""The warnings before the panel shows, or downloads, models made outside the
United States. Every box has to be ticked before the dialog lets you go on,
and each acceptance is written to a log in the panel's config folder."""
import datetime
import os

from gi.repository import Adw, Gtk

import origins

LOG = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                   "ai-control-panel", "acknowledgements.log")
AUTHOR = "the author of AI Control Panel"

SHOW_BODY = (
    "Only models made in the United States are shown by default. Some models from other "
    "countries come from companies whose AI is restricted, or may become restricted, by US "
    "federal or state law, by government agencies, by your employer or school, or by contracts "
    "you are bound by. AI Control Panel does not check any of this and gives no legal advice.\n\n"
    "If you go on, you alone decide whether you may download and use these models, and you "
    "alone are responsible for every consequence: fines, penalties, claims, lost work, data "
    "exposure or anything else.\n\n"
    "Every download comes straight from Ollama's library (ollama.com) to your computer. It is "
    f"purely between you, Ollama and the model's maker. {AUTHOR[0].upper() + AUTHOR[1:]} is not "
    "a party to it and accepts no liability for it. The software is provided \"as is\", without "
    "warranty of any kind (see the MIT license).")

SHOW_CHECKS = [
    "I have checked that downloading and using models made outside the United States is "
    "allowed for me: under the laws where I live and work, and under my employer's or "
    "school's rules and any contract I am bound by.",
    "I accept all risk. I alone am liable for any fines, penalties, legal claims or other "
    "consequences of downloading or using these models.",
    "I understand that every download comes from Ollama's library (ollama.com), and that "
    "any download and use is purely between me, Ollama and the model's maker.",
    f"I release {AUTHOR} from any liability for these models and for my use of them, and "
    "I will not hold them responsible for anything that results.",
    "I understand that a model's country is the panel's best guess from its name, and may be "
    "wrong, incomplete or out of date. It is not legal advice.",
]


def _log(text):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a") as f:
            f.write(f"{datetime.datetime.now().astimezone().isoformat(timespec='seconds')}  {text}\n")
    except OSError:
        pass


def _dialog(win, heading, body, checks, accept_label, on_accept, on_cancel, log_text):
    d = Adw.AlertDialog(heading=heading, body=body)
    d.set_prefer_wide_layout(True)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    note = Gtk.Label(label="Tick every box to go on:", xalign=0)
    note.add_css_class("heading")
    box.append(note)
    boxes = []
    for text in checks:
        cb = Gtk.CheckButton()
        lbl = Gtk.Label(label=text, wrap=True, xalign=0, max_width_chars=60)
        cb.set_child(lbl)
        cb.connect("toggled", lambda *_: d.set_response_enabled(
            "accept", all(b.get_active() for b in boxes)))
        boxes.append(cb)
        box.append(cb)
    warn = Gtk.Label(label="This is not legal advice. If you are unsure, don't go on, and ask a lawyer.",
                     wrap=True, xalign=0)
    warn.add_css_class("error")
    box.append(warn)
    d.set_extra_child(box)
    d.add_response("cancel", "Cancel")
    d.add_response("accept", accept_label)
    d.set_response_appearance("accept", Adw.ResponseAppearance.DESTRUCTIVE)
    d.set_response_enabled("accept", False)
    d.set_default_response("cancel")
    d.set_close_response("cancel")

    def response(_d, r):
        if r == "accept" and all(b.get_active() for b in boxes):
            _log(log_text)
            on_accept()
        elif on_cancel:
            on_cancel()
    d.connect("response", response)
    d.present(win)


def confirm_show(win, on_accept, on_cancel=None):
    """Before Discover lists models made outside the United States."""
    _dialog(win, "Show models made outside the United States?", SHOW_BODY, SHOW_CHECKS,
            "Show at My Own Risk", on_accept, on_cancel,
            "accepted all risk and liability to show models made outside the United States")


def confirm_download(win, tag, on_accept, on_cancel=None):
    """Before downloading a model made outside the United States (or of unknown origin)."""
    o = origins.origin(tag)
    where = origins.describe(o) if o["maker"] else "an unknown maker, in an unknown country"
    body = (f"{tag} is made by {where}. It downloads straight from Ollama's library "
            "(ollama.com) to this computer, and it is yours to use or delete afterwards.\n\n"
            "You accepted the risk when you chose to see models made outside the United States. "
            "This is your last chance to stop.")
    checks = [
        f"I accept all risk and liability for downloading and using {tag}, including any "
        "fines, penalties or legal claims.",
        f"This download is purely between me, Ollama and the model's maker. I release {AUTHOR} "
        "from any liability for it.",
    ]
    _dialog(win, "Download a model made outside the United States?", body, checks,
            "Download at My Own Risk", on_accept, on_cancel,
            f"accepted all risk and liability to download {tag} ({origins.describe(o)})")
