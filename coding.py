"""Coding with a free local model: VS Code's chat, through Ollama's extension
(Ollama.ollama) or GitHub Copilot Chat (Manage Models > Ollama). Neither
needs any switching: they show your Ollama models next to the others. No GTK
here.

Claude Code and Claude Desktop stay on your Claude subscription: Claude
Desktop runs only Claude models, and Claude Code relies on tool calls that
small local models don't make reliably.
"""
import shutil
import subprocess

import catalog

VSCODE_EXT = "Ollama.ollama"
CONTEXT_NEEDED = catalog.CODING_CONTEXT   # Ollama's docs: coding tools need 64k tokens or more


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


def open_vscode():
    subprocess.Popen(["code"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
