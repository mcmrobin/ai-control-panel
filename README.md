# Local AI & Docker Control Panel

A lightweight Ubuntu desktop application built with Python and Tkinter to monitor and control local AI services (**Docker**, **Ollama**, and **Open WebUI**) and toggle network exposure between `127.0.0.1` (Local Only) and `0.0.0.0` (Full Network).

## Features
- **Live Service Status:** Monitors `docker`, `ollama`, and the `open-webui` container in real time.
- **One-Click Service Controls:** Start or stop Docker Engine, Ollama, and Open WebUI without terminal commands.
- **Network Access Toggles:** Switch Ollama (`:11434`) and Open WebUI (`:3000`) between Local Only and Full Network while preserving Docker volumes.
- **Single-Instance Lock:** Prevents duplicate windows using `fcntl.flock` and focuses the active window via `wmctrl`.

## Project Structure
- `app.py` — Tkinter GUI frontend and single-instance lock handler.
- `ai_backend.sh` — Privileged shell helper for `systemctl` and `docker` management.

## Setup
1. Install dependencies: `sudo apt update && sudo apt install -y python3-tk wmctrl docker.io`
2. Make scripts executable: `chmod +x ~/ai-control-panel/ai_backend.sh ~/ai-control-panel/app.py`
3. Whitelist helper in sudoers: `echo "$USER ALL=(ALL) NOPASSWD: $HOME/ai-control-panel/ai_backend.sh" | sudo tee /etc/sudoers.d/ai-control-panel && sudo chmod 0440 /etc/sudoers.d/ai-control-panel`
4. Run: `python3 ~/ai-control-panel/app.py`
