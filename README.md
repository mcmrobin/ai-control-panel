# AI Control Panel

**Never get stuck at your Claude limit: keep coding in VS Code with a free model on your own hardware.**

Read the story behind it: [AI Control Panel: keep coding in VS Code when you hit your Claude limit](https://robinsons.page/blog/ai-control-panel/).

Claude is what you want doing the real work, but a subscription has usage limits, and some days you hit them halfway through a task. AI Control Panel lets you keep going: it puts a model running on your own hardware into VS Code's chat, next to the models you already use, through Ollama's extension. When you hit your limit, pick the local model and carry on, for free, privately, and even offline. There's nothing to switch back: Claude Code and Claude Desktop stay on your subscription, ready when your limit resets.

A local model is a stand-in, not a replacement: it's far less capable than Claude. So the panel also does everything needed to make that stand-in as good as your hardware allows. It works out which models your computer can run, from Ollama's library or Hugging Face, downloads them, runs the servers they need, and can use a bigger computer's models over your network. It runs on Ubuntu, so even an old laptop can keep you working.

![Coding Tools: VS Code's chat with your local models, through Ollama's extension](https://raw.githubusercontent.com/mcmrobin/ai-control-panel/main/docs/screenshots/coding.png)

## Contents

- [What it does](#what-it-does)
- [A tour of the panel](#a-tour-of-the-panel)
  - [Coding Tools: keep coding in VS Code](#coding-tools-keep-coding-in-vs-code)
  - [Models: pick one that runs well](#models-pick-one-that-runs-well)
  - [This Machine: what your hardware can run](#this-machine-what-your-hardware-can-run)
  - [Services: run Ollama and Open WebUI](#services-run-ollama-and-open-webui)
  - [Using a bigger computer's models](#using-a-bigger-computers-models)
  - [Spending](#spending)
  - [Software: AI Stack, Apps and Dev Tools](#software-ai-stack-apps-and-dev-tools)
  - [Overrides](#overrides)
- [Setup](#setup)
- [Technical details](#technical-details)
  - [Coding Tools in detail](#coding-tools-in-detail)
  - [How models are rated](#how-models-are-rated)
  - [Services and connections](#services-and-connections)
  - [Hugging Face models](#hugging-face-models)
  - [Where spending comes from](#where-spending-comes-from)
  - [Where software comes from](#where-software-comes-from)
  - [Project structure](#project-structure)
  - [Security](#security)
- [Author](#author)
- [License](#license)

## What it does

- **Keep working past your Claude limit:** add your local models to VS Code's chat with one click (Ollama's extension, or GitHub Copilot Chat), and pick one when Claude runs out. Open WebUI gives you a chat app on them too.
- **Use a bigger computer's models:** find computers on your network that share Ollama, and use their models from this one.
- **Find a model your hardware can run:** the panel reads the processor, memory, graphics card and disk, and rates every model in Ollama's library and on Hugging Face as fast, runs, slow or too big for this machine. Each model shows a flag for the country it comes from, and only US-made models are listed unless you accept the risk of the others. Download or delete models with one click.
- **Run local models:** install and control **Ollama** (runs the models) and **Open WebUI** (a ChatGPT-style chat in your browser), with a live check that the two are connected and a one-click fix when they aren't. On a computer with a recent NVIDIA graphics card, also **Hugging Face's own server and Chat UI**, for models in Hugging Face's Transformers format.
- **Share with your network:** let other computers and phones at home use this computer's models.
- **Track what you spend:** your Claude subscription and API costs, and AWS and Google Cloud, in one place, with projections, budgets and billing alarms.
- **Install your tools:** Claude Desktop, VS Code and Android Studio, and the usual languages and command-line tools, one click each, kept up to date.

## A tour of the panel

The sidebar has **This Machine**, **Services**, **Models**, **Coding Tools** and **Spending**, then the software pages: **AI Stack**, **Apps** and **Dev Tools**. The window resizes, and in a narrow window the sidebar folds away.

### Coding Tools: keep coding in VS Code

Claude Code and Claude Desktop use your Claude subscription. When you reach its limit, VS Code's chat can carry on with a model from your model server (this computer's Ollama, or another computer's). It's free and private, and works offline, but it's much less capable than Claude, and slow without a strong graphics card.

On the page:

- **Ollama extension:** **Install** adds [Ollama's extension](https://docs.ollama.com/integrations/vscode), which puts your local models in the model picker of VS Code's chat, next to the others. Pick one to work for free; pick another model to go back. Nothing to switch in the panel.
- **GitHub Copilot Chat:** can use your Ollama models too, without a paid plan. The page shows the steps and copies the model server's address.
- **Models on your model server:** what you can pick from. Bigger models handle code and tools much better, if they run well on your hardware (see Models).
- **Context Length:** how much text a model can keep in mind at once. Coding tools need at least 64k tokens, or they lose track of files (VS Code's Ollama extension warns when it gets less). More uses more memory, and **Memory saver** roughly halves what the context takes, with almost no loss in quality.
- **Your Models with This Context:** each downloaded model's badge with that context and memory saver, with how much memory it needs and how much of it is the context. Models of the same size can differ a lot, and some can't take 64k at all.

A typical day: work with Claude; when you hit your limit, open VS Code's chat, pick a local model and carry on with smaller tasks; go back to Claude when the limit resets.

Why not run Claude Code itself on a local model? It can be done (Ollama offers an Anthropic-compatible API), but Claude Code works through tool calls, and small local models often write a tool call out as text instead of making it, so nothing happens. Claude Desktop's third-party mode accepts only Claude models. VS Code's chat, built for many models, copes much better.

### Models: pick one that runs well

**Discover** lists the models in [Ollama's library](https://ollama.com/library) or on [Hugging Face](https://huggingface.co/models) that were made in the United States, most popular first, each with a flag for where it comes from and a badge for this machine: Fast, Runs, Slow or Too big. Filter by kind (chat, coding, vision, tool use, thinking, embedding) and by what runs here, and open a model to see who made it and every build with its exact size.

![The Models page, listing models from Ollama's library with a speed badge for this laptop](https://raw.githubusercontent.com/mcmrobin/ai-control-panel/main/docs/screenshots/models.png)

Switch the list to **Hugging Face** to see the most downloaded chat models there, in both of the formats the panel can run. Each row says which server it runs on:

- **GGUF, runs on Ollama:** GGUF files are built for llama.cpp, which Ollama runs. They download through Ollama itself and show up with your other Ollama models. Open one to pick a quantization; Q4_K_M is the default.
- **Transformers, runs on the Hugging Face server:** the original weights, built for Hugging Face's Transformers library. They download to Hugging Face's own cache (`~/.cache/huggingface`) and run on the Hugging Face server. On a computer that can't run that server, they're marked **No server** and can't be downloaded.

A model only ever runs on the server it was built for, and its download goes where that server looks: Ollama pulls GGUF models into its own model store, and the Hugging Face server reads the same cache the panel downloads into. A download button is off while its server isn't installed (install it on AI Stack); a server that's installed but stopped is fine, since downloading through Ollama offers to start it. Typing in the search box also searches Hugging Face itself. Gated models, whose makers ask you to accept a license and sign in on huggingface.co, are listed but can't be downloaded yet.

![Discover switched to Hugging Face: GGUF models that run on Ollama, with their flags and badges](https://raw.githubusercontent.com/mcmrobin/ai-control-panel/main/docs/screenshots/models-hf.png)

![A GGUF model from Hugging Face: who made it, that it runs on Ollama, and each quantization with its size and badge](https://raw.githubusercontent.com/mcmrobin/ai-control-panel/main/docs/screenshots/hf-details.png)

**Installed** lists the models you have, by the server they run on: **On Ollama** (from Ollama's library, or GGUF from Hugging Face) and **On the Hugging Face Server** (Transformers models), with where each came from, its size, which are loaded right now and how much of each is on the graphics card. Downloads show progress and can be cancelled; downloading again resumes.

![The Installed tab, listing downloaded models with their size and parameters](https://raw.githubusercontent.com/mcmrobin/ai-control-panel/main/docs/screenshots/models-installed.png)

#### Models made outside the United States

Only models made in the United States are shown by default, because the use of some foreign AI models, especially from China, is restricted or under scrutiny in the US. Each model has the flag of the country of the company or lab that made it; a fine-tune of another model also shows the flag of its base model, and counts as made outside the US if its base was. On Hugging Face the panel goes by the account that uploaded the model and the base model Hugging Face records for it; for accounts that only convert other makers' models (such as bartowski or unsloth), the maker is the base model's. Models the panel can't place show a white flag and are treated as made outside the US: downloading one, from Ollama or Hugging Face, asks you to tick that you checked who made it yourself, along with the other statements.

To see the others, turn on **Show models made outside the United States** on the **Overrides** page. A warning comes up, and you have to tick every one of its statements before it lets you go on: that you have checked you're allowed to use these models, that you accept all risk and liability, that every download is between you, the site it comes from (Ollama or Hugging Face) and the model's maker, that you release the author of AI Control Panel from any liability, and that the flags are a best guess. Each model made outside the US asks again, with its own statements, before it downloads. Every acceptance is written, with the time, to `~/.config/ai-control-panel/acknowledgements.log`. It's off again every time the panel starts. While it's on, a red warning above the list says so.

![The warning before models made outside the United States are shown, with the statements to tick](https://raw.githubusercontent.com/mcmrobin/ai-control-panel/main/docs/screenshots/foreign-dialog.png)

> **Disclaimer.** Where a model comes from is the panel's best guess from its name and, on Hugging Face, the account that uploaded it, kept by hand in `origins.py`. It can be wrong, incomplete or out of date, and it is not legal advice. Whether you may download or use a model is for you to decide, under the laws where you live and work and any rules or contracts you are bound by. Models download straight from Ollama's library or Hugging Face to your computer: any download and use is purely between you, that site, the uploader and the model's maker. The author of AI Control Panel is not a party to it and accepts no liability for it. The software is provided "as is", without warranty of any kind, as the [MIT license](https://github.com/mcmrobin/ai-control-panel/blob/main/LICENSE) says.

### This Machine: what your hardware can run

The processor, memory, graphics, free space for models and the computer's address on your network, read fresh each time the panel starts, so the same panel on another computer describes that computer.

![The This Machine page: the laptop's processor, memory, graphics and the model sizes it can run](https://raw.githubusercontent.com/mcmrobin/ai-control-panel/main/docs/screenshots/machine.png)

From that it works out three limits, as model download sizes:

- **Fast:** fits entirely in graphics memory, so replies come quickly.
- **Runs:** part on the graphics card, part on the processor.
- **Slow:** the largest that fits in memory at all. Expect a few words per second.

### Services: run Ollama and Open WebUI

Start and stop Ollama, Docker and Open WebUI, and choose who can connect to them: **This computer** only, or **Your network**, so a phone or another laptop at home can use the models too. When shared, the panel shows the address other computers use, with a copy button.

On a computer that can run them, **Hugging Face Server** and **Hugging Face Chat UI** are here too. Only one model server runs at a time: starting Ollama while the Hugging Face server runs (or the other way round) offers to stop the other first, unless the computer has enough graphics memory for both (16 GB, and 32 GB of memory) or you allow it on **Overrides**. On a computer that can't run them, they're listed with the minimum requirements it doesn't meet, and their buttons are off.

![Services on a laptop too old for the Hugging Face server: its requirements not met, with Chat UI turned off too](https://raw.githubusercontent.com/mcmrobin/ai-control-panel/main/docs/screenshots/services-hf.png)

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

- **AI Stack:** Docker Engine, Ollama and Open WebUI, and the Hugging Face server and Chat UI. Software this computer can't run is listed with the minimum requirements it doesn't meet, and its **Install** button is off, so the same panel works on a computer that can.
- **Apps:** Claude Desktop, VS Code and Android Studio, each with an **Open** button.
- **Dev Tools:** Git, GitHub CLI, AWS CLI, Google Cloud CLI, C/C++ build tools, Python, Node.js, Java, Go and Rust.

![AI Stack, with the Hugging Face server and Chat UI listed but not installable on this laptop](https://raw.githubusercontent.com/mcmrobin/ai-control-panel/main/docs/screenshots/ai-stack.png)

![The Dev Tools page, listing each tool with its installed and latest version](https://raw.githubusercontent.com/mcmrobin/ai-control-panel/main/docs/screenshots/dev-tools.png)

**Check for updates** re-reads every version, and hovering a row shows full package versions and why it does or doesn't update itself.

### Overrides

The panel's defaults keep you on the safe side; **Overrides** collects the switches that go past them. Each asks you to tick its statements before it turns on, and every acceptance is logged.

- **Let both model servers run at once:** off by default unless this computer has enough graphics memory and memory for a model on each (then it's on, and needs no override). On, both can run, at your own risk: models and other apps may run out of memory or crash.
- **Show models made outside the United States:** the only place to turn it on; off every time the panel starts.
- **Minimum requirements** are listed, and can't be overridden: software this computer can't run stays listed but can't be installed or started.

![The Overrides page: both model servers, models made outside the US, and minimum requirements not met on this laptop](https://raw.githubusercontent.com/mcmrobin/ai-control-panel/main/docs/screenshots/overrides.png)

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
6. Check **This Machine**, pick a model marked **Fast** in **Models**, download it, and try it in Open WebUI at <http://localhost:3000>.
7. In **Coding Tools**, set **Context Length** to 64k and install Ollama's extension. Whenever you run out of Claude, pick a local model in VS Code's chat.

See [Security](#security) for what the sudoers rule allows.

## Technical details

### Coding Tools in detail

- The panel changes no settings of Claude Code, Claude Desktop or VS Code. Your local models reach VS Code through its extensions.
- **Ollama extension:** **Install** runs `code --install-extension Ollama.ollama` ([Ollama's extension](https://docs.ollama.com/integrations/vscode)), which finds Ollama on this computer. For a model server on another computer, use GitHub Copilot Chat: model picker, then Manage Models, then Ollama, with the server's address.
- **Context Length** sets `OLLAMA_CONTEXT_LENGTH` in Ollama's systemd override, for every model on this computer's Ollama, and restarts Ollama. Coding tools need 64k tokens or more; more uses more memory.
- **Memory saver** sets `OLLAMA_FLASH_ATTENTION=1` and `OLLAMA_KV_CACHE_TYPE=q8_0` in the same override (an 8-bit context cache, which needs flash attention), and restarts Ollama.

### How models are rated

- Whether Ollama uses the graphics card is read from Ollama's own startup log, which lists the GPUs it found, so a card Ollama can't use doesn't count.
- **Fast** fits entirely in graphics memory. **Runs** fits with up to about 5 GB more on the processor. **Slow** is the largest that fits in graphics plus system memory, keeping 4 GB for Ubuntu and your apps.
- Size alone isn't enough: a model also needs memory for its context cache, and at the 64k coding tools need, that can be as much again as the model. How much depends on how it's built: Llama 3.1 8B needs 128 KB per token, Llama 3.2 3B 112 KB and Gemma 4 E2B 6 KB, because of fewer key/value heads, sliding-window or shared layers, or a compressed cache. Ratings are for 64k (or Ollama's context, if larger), never more than a model was trained for, and halved with the memory saver.
- For downloaded models the panel reads those details from Ollama (`/api/show`) and works the cache out exactly; this matched the buffers Ollama logs to within a few percent (Llama 3.1 8B at 64k: 10.1 GB measured, 10.2 GB rated). Models in the library that aren't downloaded get an estimate from their size that leans high. `ollama ps` isn't used for this: it reports less when part of a model runs on the CPU.
- Sizes are the download size of the 4-bit build Ollama pulls by default.
- Mixture-of-experts models (tagged with the size they use per word) are rated by how much of them runs per word, so they rank better than their size suggests.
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
- Settings are in `~/.config/ai-control-panel/servers.json`, and the Overrides in `overrides.json` next to it.

### Hugging Face models

- **Listing:** Hugging Face's public API (`/api/models`), the most downloaded text-generation and image-text-to-text models, with their format, parameter count, base model and gated status. Cached for 6 hours. Sizes are estimates from the parameter count: about 4.8 bits a parameter for GGUF (Q4_K_M), the stored weight types for Transformers.
- **GGUF downloads** go through Ollama as `hf.co/<repo>:<quantization>`, Ollama's own way of pulling from Hugging Face.
- **Transformers downloads** are done by the panel into Hugging Face's standard cache layout (`~/.cache/huggingface/hub`, or `$HF_HOME/hub`), so every Hugging Face tool finds them: only the config, tokenizer and safetensors weights, checked against their sizes, and resumed if stopped.
- **The Hugging Face server** is Transformers' own `transformers serve` (an OpenAI-style API on `127.0.0.1:8000`), installed with PyTorch in a Python environment in `~/.local/share/ai-control-panel/hf-server` and run by a systemd user service, `ai-hf-server`. It runs with `HF_HUB_OFFLINE=1`, so it only serves models you downloaded on the Models page and never fetches one itself.
- **Its minimum requirements:** an NVIDIA graphics card of the Turing generation or newer (CUDA compute capability 7.5: RTX 20 series, GTX 16 series or later), because PyTorch's builds from 2.15 no longer support older cards; 8 GB of graphics memory, since it runs models at full size; 16 GB of memory; and 20 GB free. The install action checks them again before it installs anything.
- **Chat UI** is Hugging Face's official `ghcr.io/huggingface/chat-ui-db` image (with MongoDB inside), on the host's network at `127.0.0.1:3001`, pointed at the Hugging Face server. Its chats are kept in the `chat-ui` Docker volume. It needs Docker, 8 GB of memory, and a computer that can run the Hugging Face server.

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
| Hugging Face server | `transformers[serving]`, `torch` and `accelerate` from PyPI, in its own Python environment in your home folder | No. **Update** upgrades them |
| Hugging Face Chat UI | Official Docker image `ghcr.io/huggingface/chat-ui-db:latest` | No. **Update** pulls the new image and keeps your data volume |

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
- `ui/`: the window and its pages (`machine.py`, `services.py`, `models.py`, `coding.py`, `finance.py`, `software.py`), `overrides.py`, `remote.py`, the dialogs for finding servers on the network and signing in to Open WebUI, and `risk.py`, the warnings with statements to tick: before models made outside the United States are shown or downloaded, and before both model servers may run at once.
- `hardware.py`: reads the processor, memory, graphics cards, the GPUs Ollama uses, and free disk. Run it on its own to print them.
- `origins.py`: the country each model family comes from, by name, and each Hugging Face account (hand-kept tables). Run it on its own to print every model in the library with its flag.
- `hf.py`: Hugging Face's models: lists them, downloads Transformers models into Hugging Face's cache, and lists and deletes the ones you have. Run it on its own to print the top of the list.
- `requirements.py`: the minimum requirements for the Hugging Face server and Chat UI, and whether both model servers fit at once. Run it on its own to check this computer.
- `overrides.py`: the Overrides you turned on, in `~/.config/ai-control-panel/overrides.json`.
- `catalog.py`: reads Ollama's library, rates each model for this machine, and downloads and deletes models through Ollama's API. Run it on its own to print the top of the list.
- `servers.py`: which Ollama and Open WebUI the panel uses, network discovery, and Open WebUI sign-in. Run it on its own to search the network and print what it finds.
- `coding.py`: checks VS Code and its extensions, installs Ollama's extension, and opens VS Code.
- `finance.py`: reads AWS costs, forecasts, budgets and billing alarms through the AWS CLI, Google Cloud costs and budgets through `bq` and `gcloud`, and Claude plan and API costs. Changes nothing in your accounts. Run it on its own to print what it reads.
- `versions.py`: reads installed and latest versions and the auto-update status. Runs as your user and changes nothing.
- `ai_backend.sh`: privileged helper for `systemctl`, `docker` and `apt`. It only runs a fixed set of actions, and checks every address and model name it's given.
- `user_actions.sh`: installs that go in your home folder (AWS CLI, the Hugging Face server) and the Hugging Face server's start and stop. Runs as you, without sudo.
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

Built by Robin · [robinsons.page](https://robinsons.page) · [Blog post](https://robinsons.page/blog/ai-control-panel/) · [LinkedIn](https://www.linkedin.com/in/chellakumar-mark-robinson-manonmani-09762722)

## License

[MIT](https://github.com/mcmrobin/ai-control-panel/blob/main/LICENSE)
