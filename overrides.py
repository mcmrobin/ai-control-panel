"""Overrides you chose on the Overrides page, kept in
~/.config/ai-control-panel/overrides.json. (Showing models made outside the
United States is not kept: it is off every time the panel starts.)"""
import json
import os

import requirements

PATH = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                    "ai-control-panel", "overrides.json")


def load():
    try:
        with open(PATH) as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    data.setdefault("both_servers", False)
    return data


def save(data):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH + ".tmp", "w") as f:
        json.dump(data, f, indent=2)
    os.replace(PATH + ".tmp", PATH)


def both_servers_allowed(hw):
    """Both model servers may run at once: the hardware allows it, or you overrode it."""
    return requirements.both_servers(hw)[0] or load()["both_servers"]
