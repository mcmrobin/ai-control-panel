"""Installed / latest version detection and auto-update checks.

Runs as the normal user (no root needed). Everything here is read-only:
installs and upgrades go through ai_backend.sh under sudo.
"""
import html
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request

try:
    import apt_pkg
except ImportError:  # python3-apt ships with Ubuntu, but don't crash without it
    apt_pkg = None

USER_AGENT = "ai-control-panel"

# Everything the panel can install, grouped the way the GUI shows it (one
# tab per group):
#   AI_STACK  - what runs the local models (also controlled on Services)
#   APPS      - desktop applications; each has an Open button ("launch")
#   DEV_TOOLS - command-line languages and tools
#
# kind: how an item is installed and updated.
#   apt            - Debian package from an apt repo (Ubuntu archive or vendor repo)
#   ollama         - official install script into /usr/local, versions from GitHub
#   webui          - Docker image, versions from GitHub releases
#   android-studio - Google's official Linux tarball, unpacked to /opt
#   aws-cli        - AWS's official installer, in your home folder (no sudo)
#   hf-server      - Transformers' `transformers serve`, in a Python venv in your home folder
#   chat-ui        - Hugging Face's Chat UI Docker image
# "requires": a check in requirements.py; when this computer doesn't meet it,
# the item is listed but can't be installed.
# For apt items, "pkg" is the package whose version is shown and "pkgs"
# (default: [pkg]) is what Install/Update act on.
AI_STACK = [
    {"key": "docker", "name": "Docker Engine", "kind": "apt", "pkg": "docker.io"},
    {"key": "ollama", "name": "Ollama", "kind": "ollama"},
    {"key": "webui", "name": "Open WebUI", "kind": "webui"},
    {"key": "hfserver", "name": "Hugging Face server", "kind": "hf-server", "requires": "hf-server"},
    {"key": "chatui", "name": "Hugging Face Chat UI", "kind": "chat-ui", "requires": "chat-ui"},
]

APPS = [
    {"key": "claude", "name": "Claude Desktop", "kind": "apt", "pkg": "claude-desktop",
     "launch": "claude-desktop"},
    {"key": "vscode", "name": "VS Code", "kind": "apt", "pkg": "code", "launch": "code"},
    {"key": "studio", "name": "Android Studio", "kind": "android-studio",
     "launch": "android-studio"},
]

# From Ubuntu's archive except GitHub CLI (GitHub's official apt repo; the
# Ubuntu one lags far behind) and AWS CLI (AWS's official installer).
DEV_TOOLS = [
    {"key": "git", "name": "Git", "kind": "apt", "pkg": "git"},
    {"key": "gh", "name": "GitHub CLI", "kind": "apt", "pkg": "gh"},
    {"key": "aws", "name": "AWS CLI", "kind": "aws-cli"},
    {"key": "gcloud", "name": "Google Cloud CLI", "kind": "apt", "pkg": "google-cloud-cli"},
    {"key": "build", "name": "C/C++ build tools", "kind": "apt", "pkg": "gcc",
     "pkgs": ["build-essential"]},
    {"key": "python", "name": "Python 3 + pip/venv", "kind": "apt", "pkg": "python3",
     "pkgs": ["python3", "python3-pip", "python3-venv"]},
    {"key": "node", "name": "Node.js + npm", "kind": "apt", "pkg": "nodejs",
     "pkgs": ["nodejs", "npm"]},
    # default-jdk's version is "2:1.<java version>-N"
    {"key": "java", "name": "Java (OpenJDK)", "kind": "apt", "pkg": "default-jdk",
     "ver_re": r"1\.(\d+)"},
    {"key": "go", "name": "Go", "kind": "apt", "pkg": "golang-go"},
    {"key": "rust", "name": "Rust + Cargo", "kind": "apt", "pkg": "rustc",
     "pkgs": ["rustc", "cargo"]},
]

ALL_ITEMS = AI_STACK + APPS + DEV_TOOLS


def short_version(v, ver_re=None):
    """Upstream part of a version for display: "1:2.53.0-1ubuntu1.2" -> "2.53.0"."""
    if not v:
        return v
    v = v.split(":", 1)[-1]  # drop Debian epoch
    if ver_re:
        m = re.search(ver_re, v)
        if m:
            return m.group(1)
    m = re.match(r"\d+(?:\.\d+)*", v)
    return m.group(0) if m else v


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


class AptCache:
    """apt's package cache, opened once per check (opening takes ~0.5 s)."""

    def __init__(self):
        apt_pkg.init_config()
        apt_pkg.init_system()
        self.cache = apt_pkg.Cache(None)
        self.depcache = apt_pkg.DepCache(self.cache)
        self.rules = _unattended_rules()

    def versions(self, name):
        """(installed, candidate, candidate's repo files) for a package."""
        try:
            pkg = self.cache[name]
        except KeyError:
            return None, None, []
        cur = pkg.current_ver
        cand = self.depcache.get_candidate_ver(pkg)
        # Real repo files for the candidate (ignore /var/lib/dpkg/status)
        files = [pf for pf, _ in (cand.file_list if cand else [])
                 if pf.archive != "now" and pf.index_type != "Debian dpkg status file"]
        return cur, cand, files


def apt_info(item, apt=None):
    pkg_name = item["pkg"]
    res = {"installed": None, "latest": None, "auto": False, "auto_detail": "",
           "update": False, "error": None, "missing": []}
    if apt_pkg is None:
        res["error"] = "python3-apt missing"
        return res
    apt = apt or AptCache()
    cur, cand, files = apt.versions(pkg_name)
    if cur is None and cand is None and not files:
        try:
            apt.cache[pkg_name]
        except KeyError:
            res["auto_detail"] = "repo not configured"
            return res
    res["installed"] = cur.ver_str if cur else None
    res["latest"] = cand.ver_str if (cand and files) else res["installed"]

    # Extra packages that make up this item (e.g. pip/venv for Python): an
    # update to any of them counts, and missing ones are offered for install.
    for name in dict.fromkeys([pkg_name] + item.get("pkgs", [])):
        c, n, f = apt.versions(name)
        if c is None:
            res["missing"].append(name)
        elif n and f and apt_pkg.version_compare(n.ver_str, c.ver_str) > 0:
            res["update"] = True

    enabled, allowed, patterns, blacklist = apt.rules
    matched = [pf for pf in files if _origin_matches(pf, allowed, patterns)]
    if not files:
        res["auto_detail"] = "apt lists not refreshed - click Check for updates"
    elif not enabled:
        res["auto_detail"] = "unattended-upgrades disabled"
    elif any(re.fullmatch(b, pkg_name) for b in blacklist):
        res["auto_detail"] = "blacklisted in unattended-upgrades"
    elif matched:
        res["auto"] = True
        if all(pf.origin == "Ubuntu" for pf in matched):
            res["auto_detail"] = "security updates via unattended-upgrades (daily)"
        else:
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


HF_PYTHON = os.path.expanduser("~/.local/share/ai-control-panel/hf-server/bin/python")
CHATUI_MARKER = "/var/lib/ai-control-panel/chat-ui-image"


def hf_server_info():
    res = {"installed": None, "latest": None, "auto": False,
           "auto_detail": "manual (pip, in its own Python environment)", "update": False, "error": None}
    if os.path.exists(HF_PYTHON):
        out = subprocess.run([HF_PYTHON, "-c", "import transformers; print(transformers.__version__)"],
                             capture_output=True, text=True, timeout=60)
        res["installed"] = out.stdout.strip() or None
    try:
        req = urllib.request.Request("https://pypi.org/pypi/transformers/json",
                                     headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=10) as r:
            res["latest"] = json.load(r)["info"]["version"]
    except Exception:
        pass
    if res["installed"] and res["latest"]:
        res["update"] = _semver_tuple(res["latest"]) > _semver_tuple(res["installed"])
    return res


def chat_ui_info():
    """Installed: the date of the image the panel pulled (it has no version API)."""
    res = {"installed": None, "latest": None, "auto": False,
           "auto_detail": "manual (pull new Docker image)", "update": False, "error": None}
    try:
        with open(CHATUI_MARKER) as f:
            res["installed"] = f.read().strip()[:10] or None
    except OSError:
        pass
    try:
        req = urllib.request.Request("https://api.github.com/repos/huggingface/chat-ui/releases/latest",
                                     headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=10) as r:
            rel = json.load(r)
        res["latest"] = rel.get("tag_name")
        res["latest_date"] = rel.get("published_at", "")[:10] or None
    except Exception:
        pass
    if res["installed"] and res.get("latest_date"):   # a release newer than the image
        res["update"] = res["latest_date"] > res["installed"]
    if res["installed"]:
        res["installed"] = f"image of {res['installed']}"
    return res


# ------------------------------------------------------ Android Studio ----

STUDIO_DIR = "/opt/android-studio"
# Written by ai_backend.sh after installing: the version from Google's URL.
STUDIO_MARKER = os.path.join(STUDIO_DIR, ".ai-control-panel-version")
STUDIO_PAGE = "https://developer.android.com/studio"
# Only Google's download hosts are accepted for the tarball.
STUDIO_URL_RE = re.compile(
    r"https://(?:edgedl\.me\.gvt1\.com|dl\.google\.com|redirector\.gvt1\.com)"
    r"/android/studio/ide-zips/([0-9.]+)/android-studio-[a-z0-9.\-]+-linux\.tar\.gz")


def android_studio_latest():
    """Latest stable Linux build from Google's download page.

    Returns {"version", "url", "sha256"}. The page's download table lists
    each file followed by its size and SHA-256, which the backend verifies.
    """
    req = urllib.request.Request(STUDIO_PAGE, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=15) as r:
        page = r.read().decode("utf-8", "replace")
    m = STUDIO_URL_RE.search(page)
    if not m:
        raise RuntimeError("Linux download not found on " + STUDIO_PAGE)
    url, version = m.group(0), m.group(1)
    filename = url.rsplit("/", 1)[1]
    # In the table: ...filename</td><td>1.6 GB</td><td>sha256</td>
    text = html.unescape(re.sub(r"<[^>]+>", " ", page))
    sm = re.search(re.escape(filename) + r"\s+[\d.]+\s*[GM]B\s+([0-9a-f]{64})\b", text)
    if not sm:
        raise RuntimeError("SHA-256 for " + filename + " not found on " + STUDIO_PAGE)
    return {"version": version, "url": url, "sha256": sm.group(1)}


def android_studio_info():
    res = {"installed": None, "latest": None, "auto": False,
           "auto_detail": "manual (Google's download; update from this panel)",
           "update": False, "error": None}
    if os.path.isdir(STUDIO_DIR):
        try:
            with open(STUDIO_MARKER) as f:
                res["installed"] = f.read().strip()
        except OSError:
            res["installed"] = "unknown"  # installed by hand; Update reinstalls it
    try:
        res["latest"] = android_studio_latest()["version"]
    except Exception as e:
        res["error"] = f"could not read latest version: {e}"
    if res["installed"] and res["latest"]:
        res["update"] = (res["installed"] == "unknown"
                         or _semver_tuple(res["latest"]) > _semver_tuple(res["installed"]))
    return res


# ------------------------------------------------------------- AWS CLI ----

# AWS's installer run as you, the way AWS documents a no-sudo install. The
# panel installs and updates this copy; ~/.local/bin comes first in PATH.
AWS_DIR = os.path.expanduser("~/.local/aws-cli")
AWS_BIN = os.path.expanduser("~/.local/bin/aws")
AWS_CHANGELOG = "https://raw.githubusercontent.com/aws/aws-cli/v2/CHANGELOG.rst"


def aws_cli_latest():
    """Newest v2 release: the first version heading in AWS's changelog."""
    req = urllib.request.Request(AWS_CHANGELOG, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=8) as r:
        head = r.read(4096).decode("utf-8", "replace")
    m = re.search(r"^(2\.\d+\.\d+)\s*$", head, re.M)
    return m.group(1) if m else None


def aws_cli_info():
    res = {"installed": None, "latest": None, "auto": False,
           "auto_detail": "manual (AWS's installer, in ~/.local; update from this panel)",
           "update": False, "error": None}
    # The installer's "current" link names the version without running aws.
    cur = os.path.join(AWS_DIR, "v2", "current")
    if os.path.islink(cur):
        res["installed"] = os.path.basename(os.path.realpath(cur))
    else:
        exe = AWS_BIN if os.path.exists(AWS_BIN) else shutil.which("aws")
        if exe:
            out = subprocess.run([exe, "--version"], capture_output=True, text=True)
            m = re.search(r"aws-cli/([\d.]+)", out.stdout + out.stderr)
            res["installed"] = m.group(1) if m else "unknown"
            res["auto_detail"] += f"; found {exe}, Install adds the panel's copy"
    try:
        res["latest"] = aws_cli_latest()
    except Exception as e:
        res["error"] = f"could not read latest version: {e}"
    if res["installed"] and res["latest"] and os.path.islink(cur):
        res["update"] = _semver_tuple(res["latest"]) > _semver_tuple(res["installed"])
    return res


def get_info(item, apt=None):
    try:
        if item["kind"] == "apt":
            return apt_info(item, apt)
        if item["kind"] == "ollama":
            return ollama_info()
        if item["kind"] == "webui":
            return webui_info()
        if item["kind"] == "android-studio":
            return android_studio_info()
        if item["kind"] == "aws-cli":
            return aws_cli_info()
        if item["kind"] == "hf-server":
            return hf_server_info()
        if item["kind"] == "chat-ui":
            return chat_ui_info()
    except Exception as e:  # never let one bad check kill the panel
        return {"installed": None, "latest": None, "auto": False, "auto_detail": "",
                "update": False, "error": str(e)}


def get_all(items=None):
    """Check every item, sharing one apt cache. Returns {key: info}."""
    items = items or ALL_ITEMS
    apt = None
    if apt_pkg is not None:
        try:
            apt = AptCache()
        except Exception:
            apt = None
    return {it["key"]: get_info(it, apt) for it in items}


if __name__ == "__main__":
    if sys.argv[1:] == ["--android-studio-latest"]:
        # Used by ai_backend.sh: "<version> <url> <sha256>"
        latest = android_studio_latest()
        print(latest["version"], latest["url"], latest["sha256"])
        sys.exit(0)
    for it in ALL_ITEMS:
        info = get_info(it)
        print(f'{it["name"]:22} {short_version(info["installed"], it.get("ver_re"))!s:10} '
              f'{short_version(info["latest"], it.get("ver_re"))!s:10} auto={info["auto"]} '
              f'update={info["update"]} missing={info.get("missing")}')
