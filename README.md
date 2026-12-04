# Local AI Control Panel

**Turn an old laptop into a local AI workstation.**

If you have an older laptop lying around at home, you can flash it with Ubuntu and have this one app take care of all the basics. It sets you up to run local models (small language models) and gets the laptop ready for you to start working with Claude, both locally and remotely.

From one small window you can:

- **Run local models:** install and control **Ollama** (the model runtime) and **Open WebUI** (a ChatGPT-style browser front end for your models), running in **Docker**.
- **Work with Claude:** install **Claude Desktop** and **VS Code** and keep them up to date.
- **Reach it from other machines:** switch Ollama and Open WebUI between *Local Only* and *Full Network* with one click, so other devices on your network can use the models on the laptop.
- **Keep everything current:** see installed and latest versions, whether each piece updates itself, and update anything that's behind with one button.

Everything is installed the way Ubuntu would install it, so updates take as little effort as possible:

| Software | Installed from | Auto-update |
|---|---|---|
| Docker Engine | Ubuntu archive (`docker.io`) | Yes. Security updates come through Ubuntu's unattended-upgrades. |
| Claude Desktop | Anthropic's official apt repo | Yes. The package adds itself to unattended-upgrades. |
| VS Code | Microsoft's official apt repo | Yes. The panel adds the repo to unattended-upgrades. |
| Ollama | Official `ollama.com/install.sh` (no apt repo exists) | No. Use the panel's **Update** button. |
| Open WebUI | Official Docker image `ghcr.io/open-webui/open-webui:main` | No. **Update** pulls the new image and keeps your data volume. |

The apt-based apps also show up in Ubuntu's own Software Updater.

## Features
- **Live service status:** watches `docker`, `ollama` and the `open-webui` container in real time.
- **One-click service controls:** start or stop Docker Engine, Ollama and Open WebUI without the terminal.
- **Network access toggles:** switch Ollama (`:11434`) and Open WebUI (`:3000`) between Local Only (`127.0.0.1`) and Full Network (`0.0.0.0`). Docker volumes are kept.
- **Software & Updates tab:** shows the installed version, latest version and auto-update status of each component, with **Install**, **Update** and **Open** buttons. **Check for updates** refreshes apt's package lists first.
- **Single-instance lock:** stops a second window from opening (`fcntl.flock`) and brings the open one to the front (`wmctrl`).

## Project Structure
- `app.py`: Tkinter GUI and single-instance lock.
- `versions.py`: reads installed and latest versions and the auto-update status. Runs as your user and changes nothing.
- `ai_backend.sh`: privileged helper for `systemctl`, `docker` and `apt`. It only runs a fixed set of actions.
- `packaging/claude-desktop-archive-keyring.asc`: public signing key for Anthropic's Claude Desktop apt repo.
- `packaging/install-desktop.sh`: adds the app-menu launcher and icon for the current user.
- `packaging/icons/`: the app icon in several sizes, rendered by `packaging/make_icon.py`.

## Setup (fresh Ubuntu install)
1. Install the panel's own dependencies:
   `sudo apt update && sudo apt install -y git python3-tk python3-apt wmctrl`
2. Get the app into your home folder (clone or copy it to `~/ai-control-panel`), then make the scripts executable:
   `chmod +x ~/ai-control-panel/ai_backend.sh ~/ai-control-panel/app.py`
3. Let the helper run without a password prompt:
   `echo "$USER ALL=(ALL) NOPASSWD: $HOME/ai-control-panel/ai_backend.sh" | sudo tee /etc/sudoers.d/ai-control-panel && sudo chmod 0440 /etc/sudoers.d/ai-control-panel`
4. Add it to the app menu and dock (with its icon): `~/ai-control-panel/packaging/install-desktop.sh`, then launch **Local AI Control Panel**. You can also run `python3 ~/ai-control-panel/app.py` directly.
5. Open the **Software & Updates** tab and click **Install** on anything missing. A good order is Docker Engine, then Ollama, then Open WebUI, then Claude Desktop and VS Code.
6. Pull a small model to get started, for example `ollama pull llama3.2:3b`, and open Open WebUI at <http://localhost:3000>.

> **Security note:** the sudoers rule lets your user run `ai_backend.sh` as root. Keep the folder owned by you and writable only by you.
