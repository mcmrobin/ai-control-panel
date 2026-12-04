"""Installed / latest version detection and auto-update checks.

Runs as the normal user (no root needed). Everything here is read-only:
installs and upgrades go through ai_backend.sh under sudo.
"""
import json
import os
import re
import shutil
import subprocess
import urllib.request

try:
    import apt_pkg
except ImportError:  # python3-apt ships with Ubuntu, but don't crash without it
    apt_pkg = None

USER_AGENT = "ai-control-panel"

# kind: how the software is installed and updated.
#   apt    - Debian package from an apt repo (Ubuntu archive or vendor repo)
#   ollama - official install script into /usr/local, versions from GitHub
#   webui  - Docker image, versions from GitHub releases
SOFTWARE = [
    {"key": "docker", "name": "Docker Engine", "kind": "apt", "pkg": "docker.io"},
    {"key": "ollama", "name": "Ollama", "kind": "ollama"},
    {"key": "webui", "name": "Open WebUI", "kind": "webui"},
    {"key": "claude", "name": "Claude Desktop", "kind": "apt", "pkg": "claude-desktop",
     "launch": "claude-desktop"},
    {"key": "vscode", "name": "VS Code", "kind": "apt", "pkg": "code", "launch": "code"},
]


def _norm(v):
    return v.lstrip("vV").strip() if v else v


def _semver_tuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:4])


def _github_latest(repo):
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/releases/latest",
        headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=6) as r:
            return _norm(json.load(r).get("tag_name"))
    except Exception:
        return None


# ---------------------------------------------------------------- apt ----

def _distro():
    info = {"ID": "Ubuntu", "VERSION_CODENAME": ""}
    try:
        with open("/etc/os-release") as f:
            for line in f:
                k, _, v = line.strip().partition("=")
                info[k] = v.strip('"')
    except OSError:
        pass
    distro_id = "Ubuntu" if info.get("ID") == "ubuntu" else info.get("ID", "")
    return distro_id, info.get("VERSION_CODENAME", "")


def _expand(s, distro_id, codename):
    return s.replace("${distro_id}", distro_id).replace("${distro_codename}", codename)


def _unattended_rules():
    """Return (enabled, allowed_origins, origin_patterns, blacklist)."""
    cfg = apt_pkg.config
    enabled = (cfg.find_i("APT::Periodic::Unattended-Upgrade", 0) > 0
               and os.path.exists("/usr/bin/unattended-upgrade"))
    distro_id, codename = _distro()
    allowed = [_expand(s, distro_id, codename)
               for s in cfg.value_list("Unattended-Upgrade::Allowed-Origins")]
    patterns = [_expand(s, distro_id, codename)
                for s in cfg.value_list("Unattended-Upgrade::Origins-Pattern")]
    blacklist = cfg.value_list("Unattended-Upgrade::Package-Blacklist")
    return enabled, allowed, patterns, blacklist


_PATTERN_KEYS = {"o": "origin", "origin": "origin", "a": "archive", "suite": "archive",
                 "archive": "archive", "n": "codename", "codename": "codename",
                 "l": "label", "label": "label", "c": "component", "component": "component",
                 "site": "site"}


def _origin_matches(pf, allowed, patterns):
    import fnmatch
    for entry in allowed:
        # "Origin:Archive" — the origin itself may contain ':' (rare), split on last
        origin, _, archive = entry.rpartition(":")
        if pf.origin == origin and pf.archive == archive:
            return True
    for pat in patterns:
        ok = True
        for part in pat.split(","):
            k, _, v = part.partition("=")
            attr = _PATTERN_KEYS.get(k.strip())
            if attr is None or not fnmatch.fnmatch(getattr(pf, attr, "") or "", v.strip()):
                ok = False
                break
        if ok:
            return True
    return False


def apt_info(pkg_name):
    res = {"installed": None, "latest": None, "auto": False,
           "auto_detail": "", "update": False, "error": None}
    if apt_pkg is None:
        res["error"] = "python3-apt missing"
        return res
    apt_pkg.init_config()
    apt_pkg.init_system()
    cache = apt_pkg.Cache(None)
    depcache = apt_pkg.DepCache(cache)
    try:
        pkg = cache[pkg_name]
    except KeyError:
        res["auto_detail"] = "repo not configured"
        return res
    cur = pkg.current_ver
    cand = depcache.get_candidate_ver(pkg)
    res["installed"] = cur.ver_str if cur else None

    # Real repo files for the candidate (ignore /var/lib/dpkg/status)
    files = [pf for pf, _ in (cand.file_list if cand else [])
             if pf.archive != "now" and pf.index_type != "Debian dpkg status file"]
    res["latest"] = cand.ver_str if (cand and files) else res["installed"]
    if cur and cand and files:
        res["update"] = apt_pkg.version_compare(cand.ver_str, cur.ver_str) > 0

    enabled, allowed, patterns, blacklist = _unattended_rules()
    if not files:
        res["auto_detail"] = "apt lists not refreshed - click Check for updates"
    elif not enabled:
        res["auto_detail"] = "unattended-upgrades disabled"
    elif any(re.fullmatch(b, pkg_name) for b in blacklist):
        res["auto_detail"] = "blacklisted in unattended-upgrades"
    elif any(_origin_matches(pf, allowed, patterns) for pf in files):
        res["auto"] = True
        res["auto_detail"] = "unattended-upgrades (daily)"
    else:
        res["auto_detail"] = "repo not in unattended-upgrades"
    return res


# ------------------------------------------------------------- others ----

def ollama_info():
    res = {"installed": None, "latest": None, "auto": False,
           "auto_detail": "manual (official install script)", "update": False, "error": None}
    if shutil.which("ollama"):
        out = subprocess.run(["ollama", "--version"], capture_output=True, text=True)
        m = re.search(r"version is\s+([\w.\-]+)", out.stdout + out.stderr)
        res["installed"] = m.group(1) if m else "unknown"
    res["latest"] = _github_latest("ollama/ollama")
    if res["installed"] and res["latest"]:
        res["update"] = _semver_tuple(res["latest"]) > _semver_tuple(res["installed"])
    return res


def webui_info():
    res = {"installed": None, "latest": None, "auto": False,
           "auto_detail": "manual (pull new Docker image)", "update": False, "error": None}
    try:
        with urllib.request.urlopen("http://127.0.0.1:3000/api/version", timeout=3) as r:
            res["installed"] = _norm(json.load(r).get("version"))
    except Exception:
        res["installed"] = None  # container stopped or never created
        res["error"] = "start Open WebUI to read its version"
    res["latest"] = _github_latest("open-webui/open-webui")
    if res["installed"] and res["latest"]:
        res["update"] = _semver_tuple(res["latest"]) > _semver_tuple(res["installed"])
    return res


def get_info(item):
    try:
        if item["kind"] == "apt":
            return apt_info(item["pkg"])
        if item["kind"] == "ollama":
            return ollama_info()
        if item["kind"] == "webui":
            return webui_info()
    except Exception as e:  # never let one bad check kill the panel
        return {"installed": None, "latest": None, "auto": False, "auto_detail": "",
                "update": False, "error": str(e)}


if __name__ == "__main__":
    for it in SOFTWARE:
        print(it["name"], get_info(it))
