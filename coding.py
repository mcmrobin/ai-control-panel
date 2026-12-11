"""Coding tools and where they get their model: Claude (your subscription) or
an Ollama model (free, runs on your own hardware). No GTK here.

- Claude Code: local mode never touches ~/.claude/settings.json, which Claude
  Desktop's Code tab also reads (and which it overrides with its own server
  and model anyway). Instead it puts the documented environment settings for
  Ollama's Anthropic-compatible API (docs.ollama.com/integrations/claude-code)
  only where they're used:
  - a `claude-local` command (~/.local/bin), so `claude` stays on Claude;
  - VS Code's Claude Code extension (its claudeCode.environmentVariables
    setting, for the sessions it starts).
- Claude Desktop: runs only Claude models (its third-party mode drops any
  model it can't tell is Claude), so the panel only restarts it.
- VS Code: Ollama's extension (Ollama.ollama) adds Ollama models to the chat's
  model picker; GitHub Copilot Chat can also use them (Manage Models > Ollama).
"""
import json
import os
import shlex
import shutil
import signal
import subprocess
import time

CLAUDE_SETTINGS = os.path.join(os.path.expanduser("~"), ".claude", "settings.json")
VSCODE_EXT = "Ollama.ollama"
COPILOT_EXT = "GitHub.copilot-chat"
CLAUDE_EXT = "anthropic.claude-code"
CONTEXT_NEEDED = 65536   # Ollama's docs: coding tools need a 64k-token context or more

# What local mode sets (every model slot, so nothing falls through to Claude).
MODEL_KEYS = ("ANTHROPIC_MODEL", "ANTHROPIC_DEFAULT_OPUS_MODEL", "ANTHROPIC_DEFAULT_SONNET_MODEL",
              "ANTHROPIC_DEFAULT_HAIKU_MODEL", "CLAUDE_CODE_SUBAGENT_MODEL")
LOCAL_KEYS = ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_API_KEY",
              "CLAUDE_CODE_MAX_CONTEXT_TOKENS") + MODEL_KEYS
HOME = os.path.expanduser("~")
CONFIG = os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config")
SAVED = os.path.join(CONFIG, "ai-control-panel", "claude-code-before.json")
LOCAL_CMD = os.path.join(HOME, ".local", "bin", "claude-local")
VSCODE_SETTINGS = os.path.join(CONFIG, "Code", "User", "settings.json")
VSCODE_ENV = "claudeCode.environmentVariables"
MARK = "# Written by AI Control Panel"


def local_env(url, model, context=CONTEXT_NEEDED):
    """Claude Code assumes a 1M-token window for models it doesn't know; tell it
    the window Ollama actually gives, so it compacts the chat in time."""
    env = {"ANTHROPIC_BASE_URL": url, "ANTHROPIC_AUTH_TOKEN": "ollama", "ANTHROPIC_API_KEY": "",
           "CLAUDE_CODE_MAX_CONTEXT_TOKENS": str(int(context))}
    env.update({k: model for k in MODEL_KEYS})
    return env


def _read_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def _write_json(path, d):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".ai-control-panel.tmp"
    with open(tmp, "w") as f:
        json.dump(d, f, indent=4 if path == VSCODE_SETTINGS else 2)
        f.write("\n")
    if os.path.exists(path):
        shutil.copymode(path, tmp)
    os.replace(tmp, path)


# ----------------------------------------------------------- Claude Code ----

def _terminal():
    """The claude-local command's settings, or None if the panel didn't write one."""
    try:
        with open(LOCAL_CMD) as f:
            text = f.read()
    except OSError:
        return None
    if MARK not in text:
        return None
    env = {}
    for line in text.splitlines():
        if line.startswith("export ") and "=" in line:
            k, v = line[7:].split("=", 1)
            env[k] = (shlex.split(v) or [""])[0]
    return {"url": env.get("ANTHROPIC_BASE_URL"), "model": env.get("ANTHROPIC_MODEL")}


def _vscode_env():
    """(list, error): the Claude Code extension's environment variables setting."""
    try:
        return list(_read_json(VSCODE_SETTINGS).get(VSCODE_ENV) or []), None
    except ValueError:
        return [], "VS Code's settings file has comments or isn't plain JSON"


def claude_code():
    """{"mode": "claude"|"local", "url", "model", "terminal", "vscode", "cli", "error"}."""
    term = _terminal()
    venv, err = _vscode_env()
    v = {e.get("name"): e.get("value") for e in venv if isinstance(e, dict)}
    vs = v.get("ANTHROPIC_AUTH_TOKEN") == "ollama" and v.get("ANTHROPIC_BASE_URL")
    cur = term or ({"url": v.get("ANTHROPIC_BASE_URL"), "model": v.get("ANTHROPIC_MODEL")} if vs else {})
    return {"mode": "local" if (term or vs) else "claude", "url": cur.get("url"),
            "model": cur.get("model"), "terminal": bool(term), "vscode": bool(vs),
            "cli": shutil.which("claude") is not None or os.path.exists(os.path.join(HOME, ".local/bin/claude")),
            "error": err}


def set_claude_code_local(url, model, context=CONTEXT_NEEDED):
    """Write the claude-local command and point VS Code's extension at Ollama.
    url and model are checked by the caller (servers / Ollama's own names)."""
    migrate()
    env = local_env(url, model, context)
    lines = ["#!/bin/sh", f"{MARK}: Claude Code on a local model.",
             "# `claude` keeps using your Claude subscription. Switch back in the panel to remove this."]
    lines += [f"export {k}={shlex.quote(v)}" for k, v in env.items()]
    lines += ['CLAUDE=$(command -v claude || echo "$HOME/.local/bin/claude")',
              '[ -x "$CLAUDE" ] || { echo "Claude Code isn\'t installed: curl -fsSL https://claude.ai/install.sh | bash" >&2; exit 1; }',
              'exec "$CLAUDE" "$@"', ""]
    os.makedirs(os.path.dirname(LOCAL_CMD), exist_ok=True)
    with open(LOCAL_CMD + ".tmp", "w") as f:
        f.write("\n".join(lines))
    os.chmod(LOCAL_CMD + ".tmp", 0o755)
    os.replace(LOCAL_CMD + ".tmp", LOCAL_CMD)

    if os.path.isdir(os.path.dirname(VSCODE_SETTINGS)):
        try:
            d = _read_json(VSCODE_SETTINGS)
        except ValueError:
            raise RuntimeError("claude-local is ready, but VS Code's settings file has comments, so "
                               "the panel left it alone. To use the local model in VS Code, add the "
                               "variables from ~/.local/bin/claude-local to Claude Code's "
                               "Environment Variables setting.")
        keep = [e for e in d.get(VSCODE_ENV) or [] if not (isinstance(e, dict) and e.get("name") in LOCAL_KEYS)]
        d[VSCODE_ENV] = keep + [{"name": k, "value": v} for k, v in env.items()]
        _write_json(VSCODE_SETTINGS, d)


def set_claude_code_claude():
    migrate()
    if _terminal() is not None:
        os.remove(LOCAL_CMD)
    try:
        d = _read_json(VSCODE_SETTINGS)
    except ValueError:
        return
    if VSCODE_ENV in d:
        keep = [e for e in d[VSCODE_ENV] if not (isinstance(e, dict) and e.get("name") in LOCAL_KEYS)]
        if keep:
            d[VSCODE_ENV] = keep
        else:
            d.pop(VSCODE_ENV)
        _write_json(VSCODE_SETTINGS, d)


def migrate(context=None):
    """Undo what earlier versions of the panel put in ~/.claude/settings.json
    (Claude Desktop's Code tab reads it too), restoring any values from before.
    With context, carry the local model over to claude-local and VS Code.
    Returns True if it changed anything."""
    try:
        d = _read_json(CLAUDE_SETTINGS)
    except ValueError:
        return False
    env = d.get("env") or {}
    if env.get("ANTHROPIC_AUTH_TOKEN") != "ollama":
        return False
    url, model = env.get("ANTHROPIC_BASE_URL"), env.get("ANTHROPIC_MODEL")
    for k in LOCAL_KEYS:
        env.pop(k, None)
    try:
        with open(SAVED) as f:
            env.update(json.load(f))
        os.remove(SAVED)
    except (OSError, ValueError):
        pass
    if env:
        d["env"] = env
    else:
        d.pop("env", None)
    _write_json(CLAUDE_SETTINGS, d)
    if context and url and model:
        try:
            set_claude_code_local(url, model, context)
        except RuntimeError:
            pass        # claude-local is there; VS Code's settings have comments
    return True


# -------------------------------------------------------- Claude Desktop ----

def claude_desktop():
    """{"installed", "running"}."""
    return {"installed": shutil.which("claude-desktop") is not None,
            "running": bool(claude_desktop_pids())}


CLAUDE_DESKTOP_BIN = "/usr/lib/claude-desktop/claude-desktop"


def claude_desktop_pids():
    """This user's Claude Desktop main processes (not its helper processes)."""
    pids = []
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            if os.stat(f"/proc/{d}").st_uid != os.getuid():
                continue
            with open(f"/proc/{d}/cmdline", "rb") as f:
                args = f.read().split(b"\0")
        except OSError:
            continue
        if os.path.basename(args[0].decode(errors="replace")) == "claude-desktop" and \
                not any(a.startswith(b"--type=") for a in args):
            pids.append(int(d))
    return pids


def restart_claude_desktop(wait=30):
    """Quit Claude Desktop the way its own Quit does (SIGTERM runs its quit
    clean-up), wait for it to close, then open it again."""
    pids = claude_desktop_pids()
    for p in pids:
        try:
            os.kill(p, signal.SIGTERM)
        except ProcessLookupError:
            pass
    end = time.monotonic() + wait
    while claude_desktop_pids():
        if time.monotonic() > end:
            raise RuntimeError("Claude Desktop didn't close. Quit it from its menu, then open it again.")
        time.sleep(0.5)
    exe = shutil.which("claude-desktop") or CLAUDE_DESKTOP_BIN
    subprocess.Popen([exe], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)


# ---------------------------------------------------------------- VS Code ----

def vscode():
    """{"installed", "extensions": set of lower-case ids}."""
    if not shutil.which("code"):
        return {"installed": False, "extensions": set()}
    try:
        out = subprocess.run(["code", "--list-extensions"], capture_output=True, text=True,
                             timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired):
        out = ""
    return {"installed": True, "extensions": {e.strip().lower() for e in out.splitlines() if e.strip()}}


def install_extension(ext):
    res = subprocess.run(["code", "--install-extension", ext], capture_output=True, text=True,
                         timeout=300)
    if res.returncode != 0:
        raise RuntimeError((res.stderr or res.stdout).strip()[-500:])


def coding_models(names):
    """Installed Ollama models, coding models first (by name), then the rest."""
    def rank(n):
        low = n.lower()
        return (0 if any(k in low for k in ("coder", "code", "devstral", "qwen3")) else 1, n)
    return sorted(names, key=rank)
