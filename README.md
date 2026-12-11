# AI Control Panel

**Never get stuck at your Claude limit: switch Claude Code and VS Code to a free model on your own hardware, with one click.**

Claude is what you want doing the real work, but a subscription has usage limits, and some days you hit them halfway through a task. AI Control Panel lets you keep going: flip a switch and Claude Code can use a model running on your own hardware instead, for free, privately, and even offline. In the terminal, `claude-local` runs it on the local model while `claude` stays on your subscription; in VS Code, the Claude Code extension switches over. Your projects and history stay where they are. Flip it back when your limit resets.

A local model is a stand-in, not a replacement: it's far less capable than Claude. So the panel also does everything needed to make that stand-in as good as your hardware allows. It works out which models your computer can run, downloads them, runs Ollama and Open WebUI, and can use a bigger computer's models over your network. It runs on Ubuntu, so even an old laptop can keep you working.

![Coding Tools: switch Claude Code between Claude and a local model](https://raw.githubusercontent.com/mcmrobin/ai-control-panel/main/docs/screenshots/coding.png)

## Contents

- [What it does](#what-it-does)
- [A tour of the panel](#a-tour-of-the-panel)
  - [Coding Tools: Claude or a local model](#coding-tools-claude-or-a-local-model)
  - [Models: pick one that runs well](#models-pick-one-that-runs-well)
  - [This Machine: what your hardware can run](#this-machine-what-your-hardware-can-run)
  - [Services: run Ollama and Open WebUI](#services-run-ollama-and-open-webui)
  - [Using a bigger computer's models](#using-a-bigger-computers-models)
  - [Spending](#spending)
  - [Software: AI Stack, Apps and Dev Tools](#software-ai-stack-apps-and-dev-tools)
- [Setup](#setup)
- [Technical details](#technical-details)
  - [What the coding-tool switches change](#what-the-coding-tool-switches-change)
  - [How models are rated](#how-models-are-rated)
  - [Services and connections](#services-and-connections)
  - [Where spending comes from](#where-spending-comes-from)
  - [Where software comes from](#where-software-comes-from)
  - [Project structure](#project-structure)
  - [Security](#security)
- [Author](#author)
- [License](#license)

## What it does

- **Keep working past your Claude limit:** switch Claude Code (in the terminal and VS Code) between your Claude subscription and a local model, and back again. VS Code's own chat can use your local models too, and Open WebUI gives you a chat app on them.
- **Use a bigger computer's models:** find computers on your network that share Ollama, and use their models from this one.
- **Find a model your hardware can run:** the panel reads the processor, memory, graphics card and disk, and rates every model in Ollama's library as fast, runs, slow or too big for this machine. Download or delete models with one click.
- **Run local models:** install and control **Ollama** (runs the models) and **Open WebUI** (a ChatGPT-style chat in your browser), with a live check that the two are connected and a one-click fix when they aren't.
- **Share with your network:** let other computers and phones at home use this computer's models.
- **Track what you spend:** your Claude subscription and API costs, and AWS and Google Cloud, in one place, with projections, budgets and billing alarms.
- **Install your tools:** Claude Desktop, VS Code and Android Studio, and the usual languages and command-line tools, one click each, kept up to date.

## A tour of the panel

The sidebar has **This Machine**, **Services**, **Models**, **Coding Tools** and **Spending**, then the software pages: **AI Stack**, **Apps** and **Dev Tools**. The window resizes, and in a narrow window the sidebar folds away.

### Coding Tools: Claude or a local model

Claude Code has a **Claude / Local model** switch:

- **Claude** uses your Claude subscription. It counts toward your plan's usage limits, with nothing extra to pay.
- **Local model** uses a model from your model server (this computer's Ollama, or another computer's). It's free and private, and works offline, but it's much less capable than Claude, and slow without a strong graphics card.

On the page:

- **Claude Code:** **Local model** adds a `claude-local` command for the terminal and switches the Claude Code extension in VS Code; `claude` itself keeps using your subscription, so you can run both side by side. Pick the local model next to the switch; a coding model such as Qwen Coder works best. It applies to sessions you start afterwards. If the `claude` command isn't installed yet, the page shows how to install it.
- **Claude Desktop:** always uses your Claude account, in chats, Cowork and the Code tab: it runs only Claude models, and its Code tab connects to Anthropic itself. For chat on a local model, use Open WebUI (Services). **Restart Claude Desktop** closes and reopens it, after a warning to let running chats and tasks finish first.
- **VS Code:** the Claude Code extension follows the Claude Code switch. **Install** adds Ollama's extension, which puts your local models in VS Code's own chat; GitHub Copilot Chat can use them too, without a paid plan.
- **Context Length:** how much text a model can keep in mind at once. Coding tools need at least 64k tokens, or they lose track of files; more uses more memory.

A typical day: work with Claude; when you hit your limit, switch Claude Code to **Local model** and carry on with smaller tasks in `claude-local` or VS Code; switch back when the limit resets.

### Models: pick one that runs well

**Discover** lists every model in [Ollama's library](https://ollama.com/library), most popular first, each with a badge for this machine: Fast, Runs, Slow or Too big. Filter by kind (chat, coding, vision, tool use, thinking, embedding) and by what runs here, and open a model to see every build with its exact size.

![The Models page, listing models from Ollama's library with a speed badge for this laptop](https://raw.githubusercontent.com/mcmrobin/ai-control-panel/main/docs/screenshots/models.png)

**Installed** lists the models you have, with their size, which are loaded right now and how much of each is on the graphics card. Downloads show progress and can be cancelled; downloading again resumes.

![The Installed tab, listing downloaded models with their size and parameters](https://raw.githubusercontent.com/mcmrobin/ai-control-panel/main/docs/screenshots/models-installed.png)

### This Machine: what your hardware can run

The processor, memory, graphics, free space for models and the computer's address on your network, read fresh each time the panel starts, so the same panel on another computer describes that computer.

![The This Machine page: the laptop's processor, memory, graphics and the model sizes it can run](https://raw.githubusercontent.com/mcmrobin/ai-control-panel/main/docs/screenshots/machine.png)

From that it works out three limits, as model download sizes:

- **Fast:** fits entirely in graphics memory, so replies come quickly.
- **Runs:** part on the graphics card, part on the processor.
- **Slow:** the largest that fits in memory at all. Expect a few words per second.

### Services: run Ollama and Open WebUI

Start and stop Ollama, Docker and Open WebUI, and choose who can connect to them: **This computer** only, or **Your network**, so a phone or another laptop at home can use the models too. When shared, the panel shows the address other computers use, with a copy button.

Under Open WebUI, **Connection to Ollama** checks that Open WebUI can actually reach Ollama and shows how many models it sees. If it can't (Open WebUI then shows no models at all), **Fix** repairs the connection.

![The Services page: Ollama, Docker and Open WebUI running, with Open WebUI connected to Ollama](https://raw.githubusercontent.com/mcmrobin/ai-control-panel/main/docs/screenshots/services.png)

### Using a bigger computer's models

The better the local model, the more it can take on. If this computer is too small for the models you want, or you'd rather not install Ollama or Open WebUI on it at all, use them on another computer instead, such as a desktop with a big graphics card. **Model Server** picks which Ollama everything in the panel uses (Open WebUI, the Models page and Coding Tools), and **Use Open WebUI on** does the same for Open WebUI.

Choose **Another computer** and the panel searches your network for computers sharing Ollama or Open WebUI, or you can type an address.

![Searching the network: two computers sharing Ollama, each with its version and number of models](https://raw.githubusercontent.com/mcmrobin/ai-control-panel/main/docs/screenshots/find-dialog.png)

Ollama has no sign-in, so you can use a shared one straight away. For Open WebUI, you sign in with your account on that computer. Mixing works too: Open WebUI on this laptop can use the models on a bigger computer, and the connection check lists each Ollama it reaches.

![Services using Ollama on another computer called desk-pc, with Open WebUI here connected to both](https://raw.githubusercontent.com/mcmrobin/ai-control-panel/main/docs/screenshots/services-remote.png)

### Spending

Your Claude subscription and API costs, with AWS and Google Cloud, together, for as many accounts of each as you add:

- **Needs attention:** budgets that are over, or forecast to go over, and billing alarms that are firing.
- **This month:** spent so far, projected for the month, and an estimate for next month.
- **Where it goes:** each account's cost; open one to see its services, projects, plan and API cost by model.
- **Budgets and alarms:** every budget with how much of it is used, and every billing alarm.

![The Spending page with a budget warning, this month's totals and costs by account (demo data)](https://raw.githubusercontent.com/mcmrobin/ai-control-panel/main/docs/screenshots/spending.png)

The panel only reads; it never changes anything in your accounts. AWS and Google Cloud sign in through their own browser sign-in, and keys are kept in your GNOME keyring.

### Software: AI Stack, Apps and Dev Tools

Three pages install and update everything the laptop needs, each with the same layout: installed version, latest version, whether it updates itself, and an **Install** or **Update** button. Everything is installed the way Ubuntu would install it, so anything from an apt repo also shows up in Ubuntu's Software Updater.

- **AI Stack:** Docker Engine, Ollama and Open WebUI.
- **Apps:** Claude Desktop, VS Code and Android Studio, each with an **Open** button.
- **Dev Tools:** Git, GitHub CLI, AWS CLI, Google Cloud CLI, C/C++ build tools, Python, Node.js, Java, Go and Rust.

![The Dev Tools page, listing each tool with its installed and latest version](https://raw.githubusercontent.com/mcmrobin/ai-control-panel/main/docs/screenshots/dev-tools.png)

**Check for updates** re-reads every version, and hovering a row shows full package versions and why it does or doesn't update itself.

## Setup

On a fresh Ubuntu 26.04 or newer (it has the libadwaita version the panel needs):

1. Install the panel's own dependencies:
   `sudo apt update && sudo apt install -y git python3-gi gir1.2-adw-1 gir1.2-secret-1 python3-apt`
2. Clone the repo wherever you keep your projects (for example `~/github`), and run the remaining steps from inside it:
   `mkdir -p ~/github && cd ~/github && git clone https://github.com/mcmrobin/ai-control-panel.git && cd ai-control-panel`
   `chmod +x ai_backend.sh user_actions.sh app.py packaging/install-desktop.sh`
3. Let the helper run without a password prompt. The rule names the helper's exact path, so run this again if you ever move the folder:
   `echo "$USER ALL=(ALL) NOPASSWD: $PWD/ai_backend.sh" | sudo tee /etc/sudoers.d/ai-control-panel && sudo chmod 0440 /etc/sudoers.d/ai-control-panel`
4. Add it to the app menu and dock with `./packaging/install-desktop.sh` (re-run it after moving the folder), then launch **AI Control Panel**. You can also run `python3 app.py` directly.
5. Click **Install** on anything missing. A good order is the **AI Stack** page top to bottom (Docker Engine, Ollama, Open WebUI), then whatever you need from **Apps** and **Dev Tools**.
6. Check **This Machine**, pick a model marked **Fast** in **Models** (a coding model if you want it for Claude Code), download it, and try it in Open WebUI at <http://localhost:3000>.
7. In **Coding Tools**, set **Context Length** to 64k, then switch Claude Code to **Local model** whenever you run out of Claude, and run `claude-local` (or use VS Code).

See [Security](#security) for what the sudoers rule allows.

## Technical details

### What the coding-tool switches change

- **Claude Code:** local mode leaves `~/.claude/settings.json` alone, because Claude Desktop's Code tab reads it too (and connects to Anthropic regardless). It puts the settings Ollama documents for its [Anthropic-compatible API](https://docs.ollama.com/integrations/claude-code) only where they're used: in `~/.local/bin/claude-local`, a short script that sets them and runs `claude`, and in VS Code's `claudeCode.environmentVariables` setting. They are `ANTHROPIC_BASE_URL` (the model server), `ANTHROPIC_AUTH_TOKEN=ollama`, an empty `ANTHROPIC_API_KEY`, the chosen model in `ANTHROPIC_MODEL`, the default Opus, Sonnet and Haiku model settings and `CLAUDE_CODE_SUBAGENT_MODEL`, plus `CLAUDE_CODE_MAX_CONTEXT_TOKENS` set to Ollama's context length (Claude Code otherwise assumes a 1M-token window for models it doesn't know). Changing the context length updates them. Switching back deletes the script and removes exactly those variables from VS Code's settings. If VS Code's settings file has comments, the panel leaves it alone and says so.
- **Claude Desktop:** its chats and Cowork can't use a local model. Its [third-party mode](https://claude.com/docs/third-party/claude-desktop/gateway) accepts only models it can tell are Claude, and drops any other name from the model list, so the panel doesn't offer it. **Restart Claude Desktop** sends it the same signal as quitting it (so it runs its usual clean-up), waits for it to close, and opens it again.
- **VS Code:** **Install** runs `code --install-extension Ollama.ollama` ([Ollama's extension](https://docs.ollama.com/integrations/vscode)), which finds Ollama on this computer. For a model server on another computer, use GitHub Copilot Chat: model picker, then Manage Models, then Ollama, with the server's address.
- **Context Length** sets `OLLAMA_CONTEXT_LENGTH` in Ollama's systemd override, for every model on this computer's Ollama, and restarts Ollama. Coding tools need 64k tokens or more; more uses more memory.

### How models are rated

- Whether Ollama uses the graphics card is read from Ollama's own startup log, which lists the GPUs it found, so a card Ollama can't use doesn't count.
- **Fast** fits entirely in graphics memory. **Runs** fits with up to about 5 GB more on the processor. **Slow** is the largest that fits in graphics plus system memory, keeping 4 GB for Ubuntu and your apps.
- Sizes are the download size of the 4-bit build Ollama pulls by default; a model needs a little more memory than that to hold the conversation.
- Mixture-of-experts models (names like `30b-a3b`) are rated by how much of them runs per word, so they rank better than their size suggests.
- Ollama has no public catalog API, so the library is read from ollama.com's pages and cached for a day in `~/.cache/ai-control-panel` (exact sizes for a week). Exact sizes are fetched up front for the 80 most popular models; the rest show an estimate (marked ≈) until you open them.
- Downloads and deletes go through Ollama's API, on this computer or the chosen model server, so they need no password. With a model server on another computer, the ratings are still for this computer's hardware.

### Services and connections

- **Who can connect** switches Ollama (port 11434) and Open WebUI (port 3000) between `127.0.0.1` (this computer) and `0.0.0.0` (your network). Docker volumes are kept. Status is read every 4 seconds.
- Open WebUI runs in Docker on the host's network, so it reaches this computer's Ollama at `http://127.0.0.1:11434` even when Ollama is private.
- **Connection to Ollama** runs `packaging/webui_ollama.py` inside the Open WebUI container every 30 seconds. It reads the Ollama addresses Open WebUI has saved and tests each one.
- Open WebUI's saved addresses win over the container's settings, so an old address can stay behind. **Fix** points Open WebUI at the chosen model server, removes saved addresses that don't answer (other Ollama servers that work are kept) and restarts Open WebUI; chats and settings are kept. Containers from earlier versions of the panel are moved to the host's network, and fixed the same way, the next time Open WebUI starts.
- **Finding servers on the network:** the panel checks this computer's local network (up to 1,024 addresses, about 10 seconds) for Ollama on port 11434 and Open WebUI on ports 3000 and 8080, and confirms each by asking it what it is (Ollama's `/api/version`, Open WebUI's `/api/config`). Docker and virtual-machine networks are skipped.
- A shared Ollama has no sign-in, so anyone on that network can use it. A remote Ollama is checked every 20 seconds.
- **Open WebUI sign-in:** the panel signs in with your email and password (or takes an API key from Settings, then Account, in that Open WebUI) and keeps only the session token it gets back, in your GNOME keyring, never the password. Switching back to this computer's Open WebUI deletes the token.
- Settings are in `~/.config/ai-control-panel/servers.json`.

### Where spending comes from

Costs are in US dollars, before tax.

**AWS** is read with the AWS CLI, one CLI profile per account. Add a profile you're already signed in to, or **New sign-in** to run `aws login` in the browser; the panel never sees AWS credentials.

- The sign-in needs read access to Cost Explorer, Budgets and CloudWatch alarms.
- Cost Explorer charges $0.01 per request (about 2 per account per read), so its numbers are cached for 6 hours and re-read only when you press **Refresh** or open the page after that.
- Projections use AWS's own forecast. An account with under about a month of history can't be forecast, so the panel uses the recent daily rate instead; a monthly fee that posts as one charge doesn't skew it.

**Google Cloud** has no API that reports what you've spent, so the panel reads the [billing export to BigQuery](https://cloud.google.com/billing/docs/how-to/export-data-bigquery), the same data the Cloud console's cost reports use.

- Turn the export on once per billing account in the Cloud console: **Billing**, then **Billing export**, then **BigQuery export**, then **Standard usage cost**, choosing a project and dataset. It only holds costs from the day it's turned on, and runs several hours behind.
- Then install **Google Cloud CLI** from Dev Tools, and add the account with its Google sign-in (or **New sign-in**, which runs `gcloud auth login`) and the export's project and dataset.
- The panel reads this month's rows with `bq` (a few megabytes, normally within BigQuery's free tier), and budgets from the Cloud Billing Budget API, which must be enabled in the export's project.
- The account needs at least the Billing Account Viewer role and BigQuery read access to the dataset.
- Costs billed in another currency are converted at Google's rate. Google Cloud has no forecast API, so its projection uses the recent daily rate.

**Claude:** Pro, Max and Team plans have no billing API, so you enter the plan, price, billing period and renewal date once (shown at claude.ai under Settings, then Billing). If the account's organization also uses the Claude API, add an Admin API key from the Claude Console; the panel then reads actual API cost from Anthropic's Usage and Cost Analytics API, which runs 4 to 24 hours behind.

Keys are stored in your GNOME keyring, not in a file. Account settings are in `~/.config/ai-control-panel/finance.json`.

### Where software comes from

**AI Stack**

| Software | Installed from | Auto-update |
|---|---|---|
| Docker Engine | Ubuntu archive (`docker.io`) | Yes, security updates via unattended-upgrades |
| Ollama | Official `ollama.com/install.sh` (no apt repo exists) | No. Use **Update** |
| Open WebUI | Official Docker image `ghcr.io/open-webui/open-webui:main` | No. **Update** pulls the new image and keeps your data volume |

**Apps**

| App | Installed from | Auto-update |
|---|---|---|
| Claude Desktop | Anthropic's official apt repo | Yes. The package adds itself to unattended-upgrades |
| VS Code | Microsoft's official apt repo | Yes. The panel adds the repo to unattended-upgrades |
| Android Studio | Google's official Linux download (no apt repo exists) | No. Use **Update** |

**Android Studio** (64-bit Intel/AMD only): **Install** and **Update** read the current stable version, download link and SHA-256 from [developer.android.com/studio](https://developer.android.com/studio), check the download against that SHA-256, and unpack it to `/opt/android-studio`, replacing the old version. You also get an `android-studio` command and an app-menu entry. Settings and the Android SDK live in your home folder and are kept. Close Studio before updating. The first install also adds:

- `android-udev-rules`, so phones connected over USB are recognised for debugging.
- `cpu-checker` (run `kvm-ok` to confirm emulator acceleration).
- Your user to the `kvm` group so the emulator can use hardware acceleration. Log out and back in once for this to apply.

Studio's own setup wizard downloads the Android SDK, `adb` and the emulator the first time you open it. Google recommends 16 GB of RAM if you use the emulator.

**Dev Tools** come from Ubuntu's archive (security fixes install automatically), with three exceptions that Ubuntu doesn't carry or where its copy lags behind:

- **GitHub CLI** comes from GitHub's official apt repo. When the panel installs it, it also adds that repo to unattended-upgrades.
- **Google Cloud CLI** (`gcloud` and `bq`) comes from Google's official apt repo, signed with the key in `packaging/`. When the panel installs it, it also adds that repo to unattended-upgrades.
- **AWS CLI** comes from AWS's official installer, set up the way AWS documents for a single user: in `~/.local/aws-cli`, with `aws` in `~/.local/bin`, no sudo. **Install** and **Update** download it, check AWS's PGP signature (key in `packaging/`), and replace the old version. Your settings and credentials in `~/.aws` are kept. It doesn't update itself, so use **Update**.

| Tool | Packages |
|---|---|
| Git | `git` |
| GitHub CLI | `gh` (GitHub's apt repo) |
| AWS CLI | AWS CLI v2 (AWS's installer, in your home folder) |
| Google Cloud CLI | `google-cloud-cli` (Google's apt repo) |
| C/C++ build tools | `build-essential` (gcc, g++, make) |
| Python 3 + pip/venv | `python3`, `python3-pip`, `python3-venv` |
| Node.js + npm | `nodejs`, `npm` |
| Java (OpenJDK) | `default-jdk` |
| Go | `golang-go` |
| Rust + Cargo | `rustc`, `cargo` |

A tool marked *(partial)* is installed but missing a companion package (for example pip), and **Install** adds what's missing.

### Project structure

- `app.py`: starts the GTK 4 / libadwaita app. Launching it again brings the open window to the front.
- `ui/`: the window and its pages (`machine.py`, `services.py`, `models.py`, `coding.py`, `finance.py`, `software.py`), and `remote.py`, the dialogs for finding servers on the network and signing in to Open WebUI.
- `hardware.py`: reads the processor, memory, graphics cards, the GPUs Ollama uses, and free disk. Run it on its own to print them.
- `catalog.py`: reads Ollama's library, rates each model for this machine, and downloads and deletes models through Ollama's API. Run it on its own to print the top of the list.
- `servers.py`: which Ollama and Open WebUI the panel uses, network discovery, and Open WebUI sign-in. Run it on its own to search the network and print what it finds.
- `coding.py`: reads and switches where Claude Code and VS Code get their model, and restarts Claude Desktop.
- `finance.py`: reads AWS costs, forecasts, budgets and billing alarms through the AWS CLI, Google Cloud costs and budgets through `bq` and `gcloud`, and Claude plan and API costs. Changes nothing in your accounts. Run it on its own to print what it reads.
- `versions.py`: reads installed and latest versions and the auto-update status. Runs as your user and changes nothing.
- `ai_backend.sh`: privileged helper for `systemctl`, `docker` and `apt`. It only runs a fixed set of actions, and checks every address and model name it's given.
- `user_actions.sh`: installs that go in your home folder (AWS CLI). Runs as you, without sudo.
- `packaging/webui_ollama.py`: checks and fixes Open WebUI's saved Ollama connections; `ai_backend.sh` runs it inside the Open WebUI container.
- `packaging/install-desktop.sh`: adds the app-menu launcher for the current user.
- `packaging/claude-desktop-archive-keyring.asc`: public signing key for Anthropic's Claude Desktop apt repo.
- `packaging/aws-cli-public-key.asc`: AWS's public key for checking the AWS CLI installer (fingerprint `FB5D B77F D5C1 18B8 0511 ADA8 A631 0ACC 4672 475C`).
- `packaging/google-cloud-archive-keyring.asc`: public signing key for Google's Cloud CLI apt repo (fingerprint `35BA A0B3 3E9E B396 F59C A838 C0BA 5CE6 DC63 15A3`).
- `docs/screenshots/`: the screenshots in this README, taken with made-up accounts and addresses.

### Security

- The sudoers rule lets your user run `ai_backend.sh` as root. Keep the folder owned by you and writable only by you.
- Sharing Ollama or Open WebUI with **Your network** makes them reachable by every device on that network. Ollama has no sign-in, so share it only on a network you trust.
- API keys and Open WebUI sign-ins are kept in your GNOME keyring; passwords are never stored.

## Author

Built by Robin · [robinsons.page](https://robinsons.page) · [LinkedIn](https://www.linkedin.com/in/chellakumar-mark-robinson-manonmani-09762722)

## License

[MIT](https://github.com/mcmrobin/ai-control-panel/blob/main/LICENSE)
