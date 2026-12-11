# Local AI Control Panel

**Turn an old laptop into a local AI workstation.**

If you have an older laptop lying around at home, you can flash it with Ubuntu and have this one app take care of all the basics. It sets you up to run local models (small language models) and gets the laptop ready for you to start working with Claude, both locally and remotely.

From one window you can:

- **See what this laptop can run:** the panel reads the processor, memory, graphics card and disk, and works out which model sizes will be fast, which will run, and which won't fit.
- **Find and download models:** browse Ollama's library filtered to what runs well on this machine, and download or delete models with one click.
- **Track what you spend:** see AWS, Google Cloud and Claude costs in one place across several accounts of each, with a breakdown, projections for this month and next, and AWS budgets and billing alarms that need attention.
- **Run local models:** install and control **Ollama** (the model runtime) and **Open WebUI** (a ChatGPT-style browser front end for your models), running in **Docker**.
- **Work with Claude and build apps:** install **Claude Desktop**, **VS Code** and **Android Studio** and keep them up to date.
- **Get a dev setup:** install the usual languages and tools (Git, GitHub CLI, AWS CLI, Google Cloud CLI, C/C++ build tools, Python with pip and venv, Node.js with npm, Java, Go and Rust) in one click each.
- **Reach it from other machines:** switch Ollama and Open WebUI between *Local Only* and *Full Network* with one click, so other devices on your network can use the models on the laptop.
- **Keep everything current:** see installed and latest versions, whether each piece updates itself, and update anything that's behind with one button.

## What's in the panel

A sidebar with **This Machine**, **Services**, **Models**, **Coding Tools** and **Spending**, then the software pages (**AI Stack**, **Apps**, **Dev Tools**). The software pages share one layout: installed version, latest version, whether it updates automatically, and an **Install** or **Update** button. The window resizes, and in a narrow window the sidebar folds away.

### This Machine
Processor, memory, graphics, free space where Ollama keeps models, and the laptop's network address. It's read every time the panel starts, so the same panel on another laptop describes that laptop.

Whether Ollama uses the graphics card is read from Ollama's own startup log (it lists the GPUs it found), so a card Ollama can't use doesn't count. From that the page works out three limits, as model download sizes:
- **Fast:** fits entirely in graphics memory.
- **Runs:** fits with up to about 5 GB more on the CPU.
- **Slow:** the largest that fits in graphics memory plus system memory, keeping 4 GB for Ubuntu and your apps.

### Models
- **Discover** lists every model and size in [Ollama's library](https://ollama.com/library), most popular first, each with a badge for this machine (Fast, Runs, Slow, Too big). Filter by kind (chat, coding, vision, tool use, thinking, embedding), by what runs here, and sort by popularity or size. Open a model to see every build with its exact size and context length.
- **Installed** lists your models with size, parameters and quantization, shows which are loaded and how much is on the GPU, and deletes them. Downloads show progress and can be cancelled; downloading again resumes.

Ollama has no public catalog API, so the library is read from ollama.com's pages and cached for a day in `~/.cache/ai-control-panel` (exact sizes for a week). Exact sizes are fetched up front for the 80 most popular models; the rest show an estimate (marked ≈) until you open them. Mixture-of-experts models (names like `30b-a3b`) are rated by how much of them runs per word, so they rank better than their size suggests. Downloads and deletes go through Ollama's local API, so they need no password.

Everything is installed the way Ubuntu would install it, so updates take as little effort as possible. Anything from an apt repo also shows up in Ubuntu's own Software Updater.

### Services
**Model Server** picks the Ollama everything uses (Open WebUI, the Models page and Coding Tools): the one on this computer, or one on another computer. **Another computer** searches this computer's network (up to 1,024 addresses, about 10 seconds) for computers sharing Ollama on port 11434, or takes an address you type. Ollama has no sign-in of its own, so a shared one is open to anyone on that network. The chosen server is checked every 20 seconds; the Models page lists and downloads models on it (its fit ratings stay those of this computer).

Start or stop Ollama, Docker Engine and Open WebUI on this computer. **Who can connect** switches Ollama (`:11434`) and Open WebUI (`:3000`) between **This computer** (`127.0.0.1`) and **Your network** (`0.0.0.0`), and shows the address other computers use, with a copy button. Docker volumes are kept. Status updates live.

**Open WebUI** can also be one on another computer: the panel finds it the same way (ports 3000 and 8080), signs in with your account there (or an API key) and keeps only the sign-in it gets back, in the GNOME keyring, never the password. **Open** then opens that one. Switching back to this computer forgets the sign-in.

For Open WebUI on this computer, **Connection to Ollama** shows which Ollama servers it reaches and how many models each has, checked every 30 seconds while it runs. Open WebUI runs in Docker on the host's network, so it reaches this computer's Ollama at `http://127.0.0.1:11434` even when Ollama is private. It saves its Ollama addresses in its own settings, and those win over the container's, so an old address can stay behind. When none answers, one is dead, or it doesn't use the model server picked above, **Fix** (or **Use desk-pc**) points it at the picked server, removes the addresses that don't answer (other Ollama servers that work are kept) and restarts Open WebUI; chats and settings are kept. Containers from earlier versions of the panel are moved to the host's network, and fixed the same way, the next time Open WebUI starts.

### Coding Tools
Pick, per tool, **Claude** (your subscription: counts toward your plan's usage limits, nothing extra to pay) or **Local model** (from the model server: free and private, but far less capable, and slow without a strong GPU).

- **Claude Code** (the `claude` command, its VS Code extension and Claude Desktop's Code tab, which all read `~/.claude/settings.json`): local mode adds the settings Ollama documents for its Anthropic-compatible API (`ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN=ollama`, an empty `ANTHROPIC_API_KEY`) and the chosen model for every model slot. Switching back removes exactly those and restores any values you had before. Applies to sessions started afterwards.
- **Claude Desktop**: local mode writes Anthropic's documented third-party inference settings to `/etc/claude-desktop/managed-settings.json` (gateway: the model server, with its models); switching back deletes the file. It applies to every account on the computer, runs without your Claude account (so your claude.ai chats aren't shown), and needs Claude Desktop quit and reopened.
- **VS Code**: Claude Code's extension follows the Claude Code switch. **Install** adds Ollama's extension (`Ollama.ollama`), which puts Ollama models in the chat's model picker; GitHub Copilot Chat can use them too (model picker › Manage Models › Ollama), which also works with a model server on another computer.
- **Context Length** (Ollama on this computer): sets `OLLAMA_CONTEXT_LENGTH` for every model. Coding tools need 64k tokens or more; more uses more memory. Changing it restarts Ollama.

### Spending
Your AWS, Google Cloud and Claude costs together, for as many accounts of each as you add:
- **This month:** spent so far, projected for the month, and an estimate for next month, in US dollars before tax.
- **Needs attention:** AWS and Google Cloud budgets that are over their limit, have an alert firing or are forecast to go over, and CloudWatch billing alarms that are firing.
- **Where it goes:** each account's cost; open one for its cloud services (and Google Cloud projects), or its Claude plan and API cost by model.
- **Budgets and alarms:** every AWS and Google Cloud budget with how much of it is used, and every billing alarm.

**AWS accounts** are read with the AWS CLI, one CLI profile per account. Add a profile you're already signed in to, or **New sign-in** to run `aws login`, which signs you in in the browser; the panel never sees AWS credentials. The sign-in needs read access to Cost Explorer, Budgets and CloudWatch alarms. Cost Explorer charges $0.01 per request (about 2 per account per read), so its numbers are cached for 6 hours and re-read only when you press **Refresh** or open the page after that. Projections use AWS's own forecast; an account with under about a month of history can't be forecast, so the panel uses the recent daily rate instead (a monthly fee that posts as one charge doesn't skew it).

**Google Cloud** has no API that reports what you've spent, so the panel reads the [billing export to BigQuery](https://cloud.google.com/billing/docs/how-to/export-data-bigquery), the same data the Cloud console's cost reports use. Turn it on once per billing account in the Cloud console under **Billing → Billing export → BigQuery export → Standard usage cost**, choosing a project and dataset; it only holds costs from the day it's turned on, and runs several hours behind. Then install **Google Cloud CLI** from Dev Tools and add the account with its Google sign-in (or **New sign-in**, which runs `gcloud auth login` in the browser) and the export's project and dataset. The panel reads this month's rows with `bq` (a few megabytes, normally within BigQuery's free tier) and budgets from the Cloud Billing Budget API, which must be enabled in the export's project; the account needs at least the Billing Account Viewer role and BigQuery read access to the dataset. Costs billed in another currency are converted to US dollars at Google's rate. Google Cloud has no forecast API, so its projection uses the recent daily rate.

**Claude accounts:** Pro, Max and Team plans have no billing API, so you enter the plan, price, billing period and renewal date once (as shown at claude.ai under Settings, then Billing). If the account's organization also uses the Claude API, add an Admin API key from the Claude Console; the panel then reads actual API cost from Anthropic's Usage and Cost Analytics API, which runs 4 to 24 hours behind. Keys are stored in your GNOME keyring, not in a file. Account settings are in `~/.config/ai-control-panel/finance.json`.

### AI Stack
What runs your local models.

| Software | Installed from | Auto-update |
|---|---|---|
| Docker Engine | Ubuntu archive (`docker.io`) | Yes, security updates via unattended-upgrades |
| Ollama | Official `ollama.com/install.sh` (no apt repo exists) | No. Use **Update** |
| Open WebUI | Official Docker image `ghcr.io/open-webui/open-webui:main` | No. **Update** pulls the new image and keeps your data volume |

### Apps
Desktop applications. Each row has an **Open** button.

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

### Dev Tools
Languages and command-line tools, all from Ubuntu's archive (security fixes install automatically), with three exceptions that Ubuntu doesn't carry or where its copy lags behind:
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

### On every software page
- **Check for updates** refreshes apt's package lists, then re-reads every version.
- Hover a row to see full package versions and why auto-update is on or off.

## Project Structure
- `app.py`: starts the GTK 4 / libadwaita app. Launching it again brings the open window to the front.
- `ui/`: the window and its pages (`machine.py`, `services.py`, `models.py`, `coding.py`, `finance.py`, `software.py`), and `remote.py`, the dialogs for finding servers on the network and signing in to Open WebUI.
- `servers.py`: which Ollama and Open WebUI the panel uses, network discovery, and Open WebUI sign-in. Run it on its own to search the network and print what it finds.
- `coding.py`: reads and switches where Claude Code, Claude Desktop and VS Code get their model.
- `hardware.py`: reads the processor, memory, graphics cards, the GPUs Ollama uses, and free disk. Run it on its own to print them.
- `catalog.py`: reads Ollama's library, rates each model for this machine, and downloads and deletes models through Ollama's API. Run it on its own to print the top of the list.
- `finance.py`: reads AWS costs, forecasts, budgets and billing alarms through the AWS CLI, Google Cloud costs and budgets through `bq` and `gcloud`, and Claude plan and API costs. Changes nothing in your accounts. Run it on its own to print what it reads.
- `versions.py`: reads installed and latest versions and the auto-update status. Runs as your user and changes nothing.
- `ai_backend.sh`: privileged helper for `systemctl`, `docker` and `apt`. It only runs a fixed set of actions.
- `user_actions.sh`: installs that go in your home folder (AWS CLI). Runs as you, without sudo.
- `packaging/claude-desktop-archive-keyring.asc`: public signing key for Anthropic's Claude Desktop apt repo.
- `packaging/aws-cli-public-key.asc`: AWS's public key for checking the AWS CLI installer (fingerprint `FB5D B77F D5C1 18B8 0511 ADA8 A631 0ACC 4672 475C`).
- `packaging/google-cloud-archive-keyring.asc`: public signing key for Google's Cloud CLI apt repo (fingerprint `35BA A0B3 3E9E B396 F59C A838 C0BA 5CE6 DC63 15A3`).
- `packaging/webui_ollama.py`: checks and fixes Open WebUI's saved Ollama connections; `ai_backend.sh` runs it inside the Open WebUI container.
- `packaging/install-desktop.sh`: adds the app-menu launcher for the current user.

## Setup (fresh Ubuntu install)
1. Install the panel's own dependencies (Ubuntu 26.04 or newer, which has the libadwaita version the panel needs):
   `sudo apt update && sudo apt install -y git python3-gi gir1.2-adw-1 gir1.2-secret-1 python3-apt`
2. Clone the repo wherever you keep your projects (for example `~/github`) and run the remaining steps from inside it:
   `mkdir -p ~/github && cd ~/github && git clone https://github.com/mcmrobin/ai-control-panel.git && cd ai-control-panel`
   `chmod +x ai_backend.sh user_actions.sh app.py packaging/install-desktop.sh`
3. Let the helper run without a password prompt. The rule names the helper's exact path, so run this again if you ever move the folder:
   `echo "$USER ALL=(ALL) NOPASSWD: $PWD/ai_backend.sh" | sudo tee /etc/sudoers.d/ai-control-panel && sudo chmod 0440 /etc/sudoers.d/ai-control-panel`
4. Add it to the app menu and dock: `./packaging/install-desktop.sh` (also re-run after moving the folder), then launch **Local AI Control Panel**. You can also run `python3 app.py` directly.
5. Click **Install** on anything missing. A good order is the **AI Stack** page top to bottom (Docker Engine, Ollama, Open WebUI), then whatever you need from **Apps** and **Dev Tools**.
6. Check **This Machine**, then pick a model marked **Fast** in **Models**, download it, and chat with it in Open WebUI at <http://localhost:3000>.

> **Security note:** the sudoers rule lets your user run `ai_backend.sh` as root. Keep the folder owned by you and writable only by you.
