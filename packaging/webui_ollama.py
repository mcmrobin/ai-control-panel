"""Runs inside the open-webui container (piped in by ai_backend.sh as root).

check:      print Open WebUI's Ollama connections and whether each answers.
fix [URL]:  make Open WebUI use the Ollama at URL (default: this laptop's,
            http://127.0.0.1:11434; the container uses the host's network) first
            and turned on, and drop saved addresses that don't answer. Restart
            Open WebUI afterwards so it reloads its settings.

Open WebUI keeps admin settings in the `config` table of its database
(/app/backend/data/webui.db). Saved settings win over the container's
OLLAMA_BASE_URL, which is why an old address survives recreating the
container. Newer versions store one row per setting (key, value); older ones
one row of nested JSON (id, data). Both are handled.
"""
import json
import os
import sqlite3
import sys
import time
import urllib.request

DB = os.environ.get("DB", "/app/backend/data/webui.db")
LOCAL = "http://127.0.0.1:11434"
ENV_URL = os.environ.get("OLLAMA_BASE_URL", "")
KEYS = {"enable": "ollama.enable", "base_urls": "ollama.base_urls",
        "api_configs": "ollama.api_configs"}


def models(url):
    """Number of models an Ollama address offers, or None if it doesn't answer."""
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/api/tags", timeout=3) as r:
            return len(json.load(r).get("models", []))
    except Exception:
        return None


def same(a, b):
    return a.rstrip("/") == b.rstrip("/")


class Store:
    """Open WebUI's saved Ollama settings, in either table layout."""

    def __init__(self):
        self.con = sqlite3.connect(DB)
        cols = {r[1] for r in self.con.execute("PRAGMA table_info(config)")}
        self.kv = "key" in cols
        if not self.kv:
            row = self.con.execute("SELECT id, data FROM config ORDER BY id DESC LIMIT 1").fetchone()
            self.row_id = row[0] if row else None
            self.data = json.loads(row[1]) if row and isinstance(row[1], str) else (row[1] if row else {})

    def get(self, name):
        if self.kv:
            r = self.con.execute("SELECT value FROM config WHERE key = ?", (KEYS[name],)).fetchone()
            return json.loads(r[0]) if r else None
        return (self.data.get("ollama") or {}).get(name)

    def set(self, name, value):
        if self.kv:
            self.con.execute(
                "INSERT INTO config (key, value, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
                (KEYS[name], json.dumps(value), int(time.time())))
        else:
            self.data.setdefault("ollama", {})[name] = value

    def save(self):
        if not self.kv and self.row_id is not None:
            self.con.execute("UPDATE config SET data = ? WHERE id = ?", (json.dumps(self.data), self.row_id))
        self.con.commit()


def check():
    out = {"saved": False, "enabled": True, "urls": [], "disabled": [], "env": ENV_URL}
    try:
        st = Store()
        urls, enabled, cfgs = st.get("base_urls"), st.get("enable"), st.get("api_configs") or {}
    except Exception as e:
        out["error"] = f"Couldn't read Open WebUI's settings: {e}"
        print(json.dumps(out))
        return
    if urls is not None:
        out["saved"] = True
        out["urls"] = urls
        # A connection can be switched off on its own in the admin settings.
        out["disabled"] = [u for i, u in enumerate(urls)
                           if (cfgs.get(str(i)) or {}).get("enable") is False]
    else:
        out["urls"] = [u.strip() for u in ENV_URL.split(";") if u.strip()]
    if enabled is not None:
        out["enabled"] = bool(enabled)
    out["models"] = {u: models(u) for u in out["urls"]}
    out["local_models"] = models(LOCAL)
    print(json.dumps(out))


def fix(target=LOCAL):
    st = Store()
    urls = st.get("base_urls")
    enabled = st.get("enable")
    if urls is None:
        # Nothing saved: the container's OLLAMA_BASE_URL (the laptop's Ollama) applies.
        changed = enabled is False or not same(target, ENV_URL or LOCAL)
        if changed:
            st.set("enable", True)
            if not same(target, ENV_URL or LOCAL):
                st.set("base_urls", [target])
                st.set("api_configs", {})
            st.save()
        print(json.dumps({"changed": changed, "before": None, "after": None}))
        return
    cfgs = st.get("api_configs") or {}
    local_i = next((i for i, u in enumerate(urls) if same(u, target)), None)
    local_cfg = dict(cfgs.get(str(local_i)) or {}) if local_i is not None else {}
    if local_cfg.get("enable") is False:
        local_cfg["enable"] = True
    keep = [(target, local_cfg)]
    for i, u in enumerate(urls):
        if i != local_i and models(u) is not None:     # other Ollama servers that work stay
            keep.append((u, cfgs.get(str(i)) or {}))
    new_urls = [u for u, _ in keep]
    new_cfgs = {str(i): c for i, (_, c) in enumerate(keep) if c}
    changed = new_urls != urls or new_cfgs != cfgs or enabled is not True
    if changed:
        st.set("base_urls", new_urls)
        st.set("api_configs", new_cfgs)
        st.set("enable", True)
        st.save()
    print(json.dumps({"changed": changed, "before": urls, "after": new_urls}))


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "check"
    if action == "fix":
        fix(sys.argv[2] if len(sys.argv) > 2 else LOCAL)
    else:
        check()
