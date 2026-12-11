"""Coding tools and where they get their model: Claude (your subscription) or
an Ollama model (free, runs on your own hardware). No GTK here.

- Claude Code (the terminal app, its VS Code extension, and the Code tab in
  Claude Desktop all read ~/.claude/settings.json): local mode adds the
  documented environment settings that point it at Ollama's
  Anthropic-compatible API (docs.ollama.com/integrations/claude-code).
  Claude mode removes exactly those settings again, restoring any values you
  had before.
- Claude Desktop: its chats and Cowork run only on Claude models (its
  third-party mode drops any model it can't tell is Claude), so the panel
  only restarts it. Its Code tab follows the Claude Code switch.
- VS Code: Ollama's extension (Ollama.ollama) adds Ollama models to the chat's
  model picker; GitHub Copilot Chat can also use them (Manage Models > Ollama).
"""
import json
import os
import shutil
import signal
import subprocess
import time

CLAUDE_SETTINGS = os.path.join(os.path.expanduser("~"), ".claude", "settings.json")
VSCODE_EXT = "Ollama.ollama"
COPILOT_EXT = "GitHub.copilot-chat"
CLAUDE_EXT = "anthropic.claude-code"
CONTEXT_NEEDED = 65536   # Ollama's docs: coding tools need a 64k-token context or more

# What local mode sets in Claude Code's settings (all of them, every model slot).
MODEL_KEYS = ("ANTHROPIC_MODEL", "ANTHROPIC_DEFAULT_OPUS_MODEL", "ANTHROPIC_DEFAULT_SONNET_MODEL",
              "ANTHROPIC_DEFAULT_HAIKU_MODEL", "CLAUDE_CODE_SUBAGENT_MODEL")
LOCAL_KEYS = ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_API_KEY") + MODEL_KEYS
SAVED = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                     "ai-control-panel", "claude-code-before.json")


# ----------------------------------------------------------- Claude Code ----

def _read_settings():
    try:
        with open(CLAUDE_SETTINGS) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def _write_settings(d):
    os.makedirs(os.path.dirname(CLAUDE_SETTINGS), exist_ok=True)
    tmp = CLAUDE_SETTINGS + ".ai-control-panel.tmp"
    with open(tmp, "w") as f:
        json.dump(d, f, indent=2)
        f.write("\n")
    if os.path.exists(CLAUDE_SETTINGS):
        shutil.copymode(CLAUDE_SETTINGS, tmp)
    os.replace(tmp, CLAUDE_SETTINGS)


def claude_code():
    """{"mode": "claude"|"local", "url", "model", "installed": {...}}."""
    try:
        env = _read_settings().get("env") or {}
    except ValueError:
        return {"mode": "claude", "error": f"{CLAUDE_SETTINGS} isn't valid JSON"}
    local = bool(env.get("ANTHROPIC_BASE_URL")) and env.get("ANTHROPIC_AUTH_TOKEN") == "ollama"
    return {"mode": "local" if local else "claude", "url": env.get("ANTHROPIC_BASE_URL"),
            "model": env.get("ANTHROPIC_MODEL"),
            "other_url": None if local else env.get("ANTHROPIC_BASE_URL"),
            "cli": shutil.which("claude") is not None,
            "desktop": shutil.which("claude-desktop") is not None}


def set_claude_code_local(url, model):
    d = _read_settings()
    env = d.setdefault("env", {})
    if not os.path.exists(SAVED):
        # Keep what was there before, to put it back when switching to Claude.
        os.makedirs(os.path.dirname(SAVED), exist_ok=True)
        with open(SAVED, "w") as f:
            json.dump({k: env[k] for k in LOCAL_KEYS if k in env}, f)
    env.update({"ANTHROPIC_BASE_URL": url, "ANTHROPIC_AUTH_TOKEN": "ollama", "ANTHROPIC_API_KEY": ""})
    for k in MODEL_KEYS:
        env[k] = model
    _write_settings(d)


def set_claude_code_claude():
    d = _read_settings()
    env = d.get("env") or {}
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
    _write_settings(d)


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
