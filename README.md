# Local AI Control Panel

**Turn an old laptop into a local AI workstation.**

If you have an older laptop lying around at home, you can flash it with Ubuntu and have this one app take care of all the basics. It sets you up to run local models (small language models) and gets the laptop ready for you to start working with Claude, both locally and remotely.

From one small window you can:

- **Run local models:** install and control **Ollama** (the model runtime) and **Open WebUI** (a ChatGPT-style browser front end for your models), running in **Docker**.
- **Work with Claude:** install **Claude Desktop** and **VS Code** and keep them up to date.
- **Get a dev setup:** install the usual development tools (Git, GitHub CLI, C/C++ build tools, Python with pip and venv, Node.js with npm, Java, Go, Rust and Android Studio) in one click each.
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

The **Dev Tools** tab works the same way. Everything there comes from Ubuntu's archive, so security fixes install automatically. The exception is GitHub CLI, which comes from GitHub's official apt repo because Ubuntu's copy lags behind; when the panel installs it, it also adds that repo to unattended-upgrades.

| Dev tool | Packages |
|---|---|
| Git | `git` |
| GitHub CLI | `gh` (GitHub's apt repo) |
| C/C++ build tools | `build-essential` (gcc, g++, make) |
| Python 3 + pip/venv | `python3`, `python3-pip`, `python3-venv` |
| Node.js + npm | `nodejs`, `npm` |
| Java (OpenJDK) | `default-jdk` |
| Go | `golang-go` |
| Rust + Cargo | `rustc`, `cargo` |
| Android Studio | Google's official Linux download (see below) |

**Android Studio** has no apt repo, so the panel installs Google's official Linux `.tar.gz` (64-bit Intel/AMD only). **Install** and **Update** read the current stable version, download link and SHA-256 from [developer.android.com/studio](https://developer.android.com/studio), check the download against that SHA-256, and unpack it to `/opt/android-studio`, replacing the old version. You also get an `android-studio` command and an app-menu entry. Settings and the Android SDK live in your home folder and are kept. Close Studio before updating. The first install also adds:
- `android-udev-rules`, so phones connected over USB are recognised for debugging.
- `cpu-checker` (run `kvm-ok` to confirm emulator acceleration).
- Your user to the `kvm` group so the emulator can use hardware acceleration. Log out and back in once for this to apply.

The Android SDK, `adb` and the emulator are downloaded by Studio's own setup wizard the first time you open it. Google recommends 16 GB of RAM if you use the emulator.

## Features
- **Live service status:** watches `docker`, `ollama` and the `open-webui` container in real time.
- **One-click service controls:** start or stop Docker Engine, Ollama and Open WebUI without the terminal.
- **Network access toggles:** switch Ollama (`:11434`) and Open WebUI (`:3000`) between Local Only (`127.0.0.1`) and Full Network (`0.0.0.0`). Docker volumes are kept.
- **Software & Updates tab:** shows the installed version, latest version and auto-update status of each component, with **Install**, **Update** and **Open** buttons. **Check for updates** refreshes apt's package lists first.
- **Dev Tools tab:** the same table for common development tools. A tool marked *(partial)* is installed but missing a companion package (for example pip), and **Install** adds what's missing. Hover a row to see full package versions and why auto-update is on or off.
- **Single-instance lock:** stops a second window from opening (`fcntl.flock`) and brings the open one to the front (`wmctrl`).

## Project Structure
- `app.py`: Tkinter GUI and single-instance lock.
- `versions.py`: reads installed and latest versions and the auto-update status. Runs as your user and changes nothing.
- `ai_backend.sh`: privileged helper for `systemctl`, `docker` and `apt`. It only runs a fixed set of actions.
- `packaging/claude-desktop-archive-keyring.asc`: public signing key for Anthropic's Claude Desktop apt repo.
- `packaging/install-desktop.sh`: adds the app-menu launcher for the current user.

## Setup (fresh Ubuntu install)
1. Install the panel's own dependencies:
   `sudo apt update && sudo apt install -y git python3-tk python3-apt wmctrl`
2. Clone the repo wherever you keep your projects (for example `~/github`) and run the remaining steps from inside it:
   `mkdir -p ~/github && cd ~/github && git clone https://github.com/mcmrobin/ai-control-panel.git && cd ai-control-panel`
   `chmod +x ai_backend.sh app.py packaging/install-desktop.sh`
3. Let the helper run without a password prompt. The rule names the helper's exact path, so run this again if you ever move the folder:
   `echo "$USER ALL=(ALL) NOPASSWD: $PWD/ai_backend.sh" | sudo tee /etc/sudoers.d/ai-control-panel && sudo chmod 0440 /etc/sudoers.d/ai-control-panel`
4. Add it to the app menu and dock: `./packaging/install-desktop.sh` (also re-run after moving the folder), then launch **Local AI Control Panel**. You can also run `python3 app.py` directly.
5. Open the **Software & Updates** tab and click **Install** on anything missing. A good order is Docker Engine, then Ollama, then Open WebUI, then Claude Desktop and VS Code.
6. Pull a small model to get started, for example `ollama pull llama3.2:3b`, and open Open WebUI at <http://localhost:3000>.

> **Security note:** the sudoers rule lets your user run `ai_backend.sh` as root. Keep the folder owned by you and writable only by you.
