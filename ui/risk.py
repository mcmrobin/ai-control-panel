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
    "Every download comes straight from Ollama's library (ollama.com) or Hugging Face "
    "(huggingface.co) to your computer. It is purely between you, that site, whoever uploaded "
    f"the model and the model's maker. {AUTHOR[0].upper() + AUTHOR[1:]} is not "
    "a party to it and accepts no liability for it. The software is provided \"as is\", without "
    "warranty of any kind (see the MIT license).")

SHOW_CHECKS = [
    "I have checked that downloading and using models made outside the United States is "
    "allowed for me: under the laws where I live and work, and under my employer's or "
    "school's rules and any contract I am bound by.",
    "I accept all risk. I alone am liable for any fines, penalties, legal claims or other "
    "consequences of downloading or using these models.",
    "I understand that every download comes from Ollama's library (ollama.com) or Hugging Face "
    "(huggingface.co), and that any download and use is purely between me, that site, the "
    "uploader and the model's maker.",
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


def _dialog(win, heading, body, checks, accept_label, on_accept, on_cancel, log_text,
            legal_note="This is not legal advice. If you are unsure, don't go on, and ask a lawyer."):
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
    warn = Gtk.Label(label=legal_note, wrap=True, xalign=0)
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


def confirm_both(win, reason, on_accept, on_cancel=None):
    """Before letting Ollama and the Hugging Face server run at the same time."""
    body = (f"Normally only one model server runs at a time on this computer: {reason}.\n\n"
            "With both running, each holds its models in the same graphics memory and memory. "
            "Models can load slowly or only partly on the GPU, fail to load, or crash, and other "
            "apps can run out of memory. Unsaved work in them can be lost.")
    checks = [
        "I understand that running both model servers at once can run out of graphics memory "
        "or memory, slow down or crash models and other apps, and lose unsaved work.",
        f"I accept all risk from running both at once, and I release {AUTHOR} from any "
        "liability for it.",
    ]
    _dialog(win, "Let both model servers run at once?", body, checks, "Allow at My Own Risk",
            on_accept, on_cancel, "accepted the risk of running both model servers at once",
            legal_note="If you are unsure, don't go on: stopping one server before starting the "
                       "other is always safe.")


def confirm_show(win, on_accept, on_cancel=None):
    """Before Discover lists models made outside the United States."""
    _dialog(win, "Show models made outside the United States?", SHOW_BODY, SHOW_CHECKS,
            "Show at My Own Risk", on_accept, on_cancel,
            "accepted all risk and liability to show models made outside the United States")


def confirm_download(win, tag, on_accept, on_cancel=None, origin=None):
    """Before downloading a model made outside the United States (or of unknown origin)."""
    o = origin or origins.origin(tag)
    where = origins.describe(o) if o["maker"] else "an unknown maker, in an unknown country"
    hub = o.get("uploader") is not None or tag.lower().startswith("hf.co/")
    source = "Hugging Face (huggingface.co)" if hub else "Ollama's library (ollama.com)"
    parties = "Hugging Face, the uploader and the model's maker" if hub else "Ollama and the model's maker"
    known = bool(o["maker"])
    body = (f"{tag} is made by {where}. It downloads straight from {source} to this computer, "
            "and it is yours to use or delete afterwards.\n\n" +
            ("" if known else "The panel can't tell who made it or where, so it is treated as "
                              "made outside the United States. ") +
            "You accepted the risk when you chose to see models made outside the United States. "
            "This is your last chance to stop.")
    checks = [
        f"I accept all risk and liability for downloading and using {tag}, including any "
        "fines, penalties or legal claims.",
        f"This download is purely between me and {parties}. I release {AUTHOR} "
        "from any liability for it.",
    ]
    if not known:
        checks.insert(0, f"I have checked for myself who made {tag} and where, and that I may "
                         "download and use it.")
    _dialog(win, "Download a model made outside the United States?" if known else
            "Download a model of unknown origin?", body, checks,
            "Download at My Own Risk", on_accept, on_cancel,
            f"accepted all risk and liability to download {tag} ({origins.describe(o)})")
