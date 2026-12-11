"""Where the panel's Ollama and Open WebUI are: on this laptop, or on another
computer on your network. No GTK here.

- Discovery scans this laptop's local network (its /24, at most 1,024
  addresses) for Ollama (port 11434) and Open WebUI (ports 3000 and 8080),
  identifying each by its own API: Ollama answers /api/version, Open WebUI
  answers /api/config with its name.
- Ollama has no sign-in of its own; one shared on a network is open to anyone
  on it.
- Open WebUI needs a sign-in. The panel signs in with your email and password
  once and keeps only the token Open WebUI returns (or an API key you paste),
  in the GNOME keyring.

Settings live in ~/.config/ai-control-panel/servers.json.
"""
import ipaddress
import json
import os
import socket
import subprocess
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import catalog

CONFIG = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                      "ai-control-panel", "servers.json")
LOCAL_OLLAMA = "http://127.0.0.1:11434"
LOCAL_WEBUI = "http://localhost:3000"
OLLAMA_PORT = 11434
WEBUI_PORTS = (3000, 8080)
KEYRING_SCHEMA = "io.github.mcmrobin.AIControlPanel.Servers"
UA = "ai-control-panel"


# ------------------------------------------------------------- settings ----

def load():
    try:
        with open(CONFIG) as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        cfg = {}
    cfg.setdefault("ollama", None)      # None = this computer, else {"url", "host", "ip"}
    cfg.setdefault("webui", None)       # None = this computer, else {"url", "host", "ip", "user"}
    cfg.setdefault("known", [])         # servers found or added before
    return cfg


def save(cfg):
    os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
    with open(CONFIG + ".tmp", "w") as f:
        json.dump(cfg, f, indent=2)
    os.replace(CONFIG + ".tmp", CONFIG)


def ollama_url(cfg=None):
    cfg = cfg if cfg is not None else load()
    return (cfg.get("ollama") or {}).get("url") or LOCAL_OLLAMA


def apply(cfg=None):
    """Point the panel's own Ollama calls (Models page) at the chosen server."""
    catalog.OLLAMA_API = ollama_url(cfg)


def remember(cfg, server):
    """Add a found server to the known list (by URL), newest first."""
    cfg["known"] = [server] + [k for k in cfg["known"] if k["url"] != server["url"]]
    cfg["known"] = cfg["known"][:20]


# -------------------------------------------------------------- keyring ----

def _secret():
    import gi
    gi.require_version("Secret", "1")
    from gi.repository import Secret
    schema = Secret.Schema.new(KEYRING_SCHEMA, Secret.SchemaFlags.NONE,
                               {"server": Secret.SchemaAttributeType.STRING})
    return Secret, schema


def get_secret(server):
    Secret, schema = _secret()
    return Secret.password_lookup_sync(schema, {"server": server}, None)


def set_secret(server, label, value):
    Secret, schema = _secret()
    Secret.password_store_sync(schema, {"server": server}, Secret.COLLECTION_DEFAULT,
                               label, value, None)


def delete_secret(server):
    Secret, schema = _secret()
    Secret.password_clear_sync(schema, {"server": server}, None)


# --------------------------------------------------------------- probing ----

def _get(url, headers=None, timeout=3, data=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})},
                                 data=json.dumps(data).encode() if data is not None else None)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def probe_ollama(url, timeout=3):
    """{"version", "models": [names]} or None if it isn't an Ollama that answers.
    {"auth": True, ...} if something answers but wants a key (a proxy)."""
    h = {}
    try:
        v = _get(url + "/api/version", h, timeout)
        if "version" not in v:
            return None
    except urllib.error.HTTPError as e:
        return {"version": None, "models": [], "auth": True} if e.code in (401, 403) else None
    except Exception:
        return None
    try:
        models = [m["name"] for m in _get(url + "/api/tags", h, timeout).get("models", [])]
    except Exception:
        models = []
    return {"version": v["version"], "models": models}


def probe_webui(url, timeout=3):
    """{"name", "version", "signup"} if `url` is Open WebUI, else None."""
    try:
        c = _get(url + "/api/config", timeout=timeout)
    except Exception:
        return None
    name = c.get("name") or ""
    if "webui" not in name.lower().replace(" ", "") and "open webui" not in name.lower():
        return None
    return {"name": name, "version": c.get("version"),
            "signup": (c.get("features") or {}).get("enable_signup")}


def webui_session(url, token):
    """Who the token belongs to and which models that Open WebUI offers.
    {"user", "role", "models": [names]}; raises on a bad token."""
    h = {"Authorization": f"Bearer {token}"}
    me = _get(url + "/api/v1/auths/", h, timeout=5)
    try:
        data = _get(url + "/api/models", h, timeout=8)
        models = [m.get("id") or m.get("name") for m in data.get("data", data if isinstance(data, list) else [])]
    except Exception:
        models = []
    return {"user": me.get("email") or me.get("name"), "role": me.get("role"), "models": models}


def webui_sign_in(url, email, password):
    """Sign in with email and password; returns the session token (the password is not kept)."""
    try:
        r = _get(url + "/api/v1/auths/signin", timeout=10,
                 data={"email": email, "password": password})
    except urllib.error.HTTPError as e:
        try:
            msg = json.load(e).get("detail", "")
        except ValueError:
            msg = ""
        raise RuntimeError(msg or f"Sign-in failed ({e.code})")
    token = r.get("token")
    if not token:
        raise RuntimeError("Open WebUI didn't return a session")
    return token


def webui_check(server):
    """How the remote Open WebUI is doing with the saved sign-in:
    webui_session()'s answer, or {"error": "signed out"} / {"error": "..."}."""
    try:
        token = get_secret(f"webui:{server['url']}")
    except Exception:
        token = None
    if not token:
        return {"error": "signed out"}
    try:
        return webui_session(server["url"], token)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return {"error": "signed out"}
        return {"error": f"answered with an error ({e.code})"}
    except Exception:
        return {"error": "not answering. Is that computer on?"}


def sign_out(server):
    try:
        delete_secret(f"webui:{server['url']}")
    except Exception:
        pass


# ------------------------------------------------------------- discovery ----

def local_networks():
    """This laptop's IPv4 networks (from `ip`), capped at a /22 each."""
    nets, own = [], set()
    try:
        out = json.loads(subprocess.run(["ip", "-j", "-4", "addr"], capture_output=True,
                                        text=True, timeout=5).stdout or "[]")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        out = []
    for iface in out:
        name = iface.get("ifname", "")
        if name == "lo" or name.startswith(("docker", "br-", "veth", "virbr")):
            continue
        for a in iface.get("addr_info", []):
            ip, plen = a.get("local"), a.get("prefixlen", 24)
            if not ip:
                continue
            own.add(ip)
            net = ipaddress.ip_network(f"{ip}/{max(plen, 22)}", strict=False)
            if net.is_private:
                nets.append(net)
    return nets, own


def _open(ip, port, timeout=0.4):
    try:
        with socket.create_connection((str(ip), port), timeout=timeout):
            return True
    except OSError:
        return False


def _name(ip):
    try:
        return socket.gethostbyaddr(ip)[0].split(".")[0]
    except OSError:
        return None


def discover(progress=None):
    """Ollama and Open WebUI servers on the local network, other than this laptop.
    Returns [{"kind", "url", "host", "ip", "name", "version", ...}]."""
    nets, own = local_networks()
    hosts = [str(h) for n in nets for h in n.hosts() if str(h) not in own]
    ports = (OLLAMA_PORT,) + WEBUI_PORTS
    targets = [(h, p) for h in hosts for p in ports]
    found = []
    with ThreadPoolExecutor(max_workers=200) as ex:
        opened = [t for t, ok in zip(targets, ex.map(lambda t: _open(*t), targets)) if ok]
    if progress:
        progress(len(opened))

    def identify(t):
        ip, port = t
        url = f"http://{ip}:{port}"
        if port == OLLAMA_PORT:
            info = probe_ollama(url)
            if info:
                return {"kind": "ollama", "url": url, "ip": ip, **info}
        else:
            info = probe_webui(url)
            if info:
                return {"kind": "webui", "url": url, "ip": ip, **info}
        return None
    with ThreadPoolExecutor(max_workers=32) as ex:
        found = [f for f in ex.map(identify, opened) if f]
        names = dict(zip({f["ip"] for f in found}, ex.map(_name, {f["ip"] for f in found})))
    for f in found:
        f["host"] = names.get(f["ip"]) or f["ip"]
    return sorted(found, key=lambda f: (f["kind"], f["ip"]))


def label(server):
    """Short name for a remote server: host name and address."""
    host, ip = server.get("host"), server.get("ip") or server["url"].split("//")[1].split(":")[0]
    return f"{host} ({ip})" if host and host != ip else ip


if __name__ == "__main__":
    print(json.dumps(discover(), indent=2))
