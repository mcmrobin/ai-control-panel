#!/usr/bin/env bash
# Privileged helper for the AI Control Panel. Runs under sudo (see README),
# so every action is a fixed, whitelisted operation.
set -e

ACTION=$1
MODE=$2
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WEBUI_IMAGE="ghcr.io/open-webui/open-webui:main"
# Hugging Face's Chat UI, with its MongoDB inside. It chats through the
# Hugging Face server on 127.0.0.1:8000 and listens on 127.0.0.1:3001.
CHATUI_IMAGE="ghcr.io/huggingface/chat-ui-db:latest"
CHATUI_MARKER="/var/lib/ai-control-panel/chat-ui-image"
export DEBIAN_FRONTEND=noninteractive
APT_OPTS=(-y -q -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold)

# Software this helper may install/upgrade through apt.
APT_WHITELIST=" docker.io claude-desktop code git gh google-cloud-cli build-essential gcc python3 python3-pip python3-venv nodejs npm default-jdk golang-go rustc cargo "

# Every remaining argument must be a whitelisted package name.
check_pkgs() {
  [ "$#" -gt 0 ] || { echo "No packages given" >&2; exit 1; }
  for p in "$@"; do
    case "$APT_WHITELIST" in *" $p "*) ;; *) echo "Package not allowed: $p" >&2; exit 1 ;; esac
  done
}

webui_net_mode() {
  local info
  if [ "$(docker inspect -f '{{.HostConfig.NetworkMode}}' open-webui 2>/dev/null)" = host ]; then
    # Host networking: the address it listens on is its HOST setting.
    if docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' open-webui 2>/dev/null \
        | grep -qx 'HOST=0.0.0.0'; then echo network; else echo local; fi
    return
  fi
  info=$(docker inspect -f '{{json .HostConfig.PortBindings}}' open-webui 2>/dev/null || echo "")
  if echo "$info" | grep -qE '"HostIp":"(0\.0\.0\.0)?"'; then echo network; else echo local; fi
}

# Containers made before the switch to host networking can't reach Ollama
# while it listens on 127.0.0.1 only.
webui_needs_migration() {
  docker ps -a --format '{{.Names}}' | grep -q '^open-webui$' &&
    [ "$(docker inspect -f '{{.HostConfig.NetworkMode}}' open-webui 2>/dev/null)" != host ]
}

# (Re)create the open-webui container with the given network mode, keeping the
# data volume; restarts it if it was running before. It uses the host's network
# so it reaches Ollama on 127.0.0.1:11434 even when Ollama is local only (from
# Docker's own network Ollama is only reachable if it listens on every
# address). Local only: Open WebUI listens on 127.0.0.1:3000; network: 0.0.0.0:3000.
webui_recreate() {
  local mode=$1 host was_running=false
  if [ "$mode" = "network" ]; then host="0.0.0.0"; else host="127.0.0.1"; fi
  if docker ps --format '{{.Names}}' | grep -q '^open-webui$'; then was_running=true; fi
  docker rm -f open-webui >/dev/null 2>&1 || true
  docker create --network=host \
    -e HOST="$host" -e PORT=3000 \
    -e OLLAMA_BASE_URL=http://127.0.0.1:11434 \
    -v open-webui:/app/backend/data \
    --name open-webui --restart always \
    "$WEBUI_IMAGE" >/dev/null
  if [ "$was_running" = true ]; then docker start open-webui >/dev/null; fi
}

# Check or fix Open WebUI's saved Ollama connections (see packaging/webui_ollama.py).
# Prints JSON. Needs the container running.
webui_ollama() {
  if ! docker ps --format '{{.Names}}' | grep -q '^open-webui$'; then
    echo '{"error": "not running"}'
    return
  fi
  docker exec -i open-webui python3 - "$@" < "$SCRIPT_DIR/packaging/webui_ollama.py"
}

# (Re)create the chat-ui container, keeping its data volume. Host networking,
# so it reaches the Hugging Face server on 127.0.0.1. Not restarted at boot:
# start it on Services, with the Hugging Face server.
chatui_recreate() {
  docker rm -f chat-ui >/dev/null 2>&1 || true
  docker create --network=host \
    -e HOST=127.0.0.1 -e PORT=3001 \
    -e OPENAI_BASE_URL=http://127.0.0.1:8000/v1 -e OPENAI_API_KEY=local \
    -v chat-ui:/data \
    --name chat-ui "$CHATUI_IMAGE" >/dev/null
  mkdir -p "$(dirname "$CHATUI_MARKER")"
  docker image inspect -f '{{.Created}}' "$CHATUI_IMAGE" > "$CHATUI_MARKER"
}

chatui_state() {
  if docker ps --format '{{.Names}}' 2>/dev/null | grep -q '^chat-ui$'; then echo running
  elif docker ps -a --format '{{.Names}}' 2>/dev/null | grep -q '^chat-ui$'; then echo stopped
  else echo missing; fi
}

# An http(s) address with a host and port, nothing else (it reaches root-run code).
valid_url() {
  [[ "$1" =~ ^https?://[A-Za-z0-9.-]+(:[0-9]{1,5})?$ ]]
}

# Ollama's systemd override: who can reach it (OLLAMA_HOST), the context
# length its models get (OLLAMA_CONTEXT_LENGTH; empty = Ollama's default) and
# the memory saver: flash attention plus an 8-bit context cache
# (OLLAMA_FLASH_ATTENTION=1, OLLAMA_KV_CACHE_TYPE=q8_0), which roughly halves
# the memory a long context needs. The cache type only works with flash attention.
OLLAMA_OVERRIDE=/etc/systemd/system/ollama.service.d/override.conf
ollama_setting() {   # ollama_setting NAME -> current value or empty
  grep -oP "(?<=Environment=\"$1=)[^\"]*" "$OLLAMA_OVERRIDE" 2>/dev/null || true
}
write_ollama_override() {   # write_ollama_override HOST CONTEXT KV_CACHE_TYPE
  mkdir -p "$(dirname "$OLLAMA_OVERRIDE")"
  {
    echo "[Service]"
    echo "Environment=\"OLLAMA_HOST=$1\""
    [ -n "$2" ] && echo "Environment=\"OLLAMA_CONTEXT_LENGTH=$2\""
    if [ -n "$3" ]; then
      echo "Environment=\"OLLAMA_FLASH_ATTENTION=1\""
      echo "Environment=\"OLLAMA_KV_CACHE_TYPE=$3\""
    fi
  } > "$OLLAMA_OVERRIDE"
  systemctl daemon-reload
  if systemctl is-active --quiet ollama; then systemctl restart ollama; fi
}
current_host() { local h; h="$(ollama_setting OLLAMA_HOST)"; echo "${h:-127.0.0.1:11434}"; }


setup_claude_repo() {
  # Anthropic's apt repo. Once claude-desktop is installed its own package
  # takes over these files (and adds itself to unattended-upgrades).
  install -m 0644 "$SCRIPT_DIR/packaging/claude-desktop-archive-keyring.asc" \
    /usr/share/keyrings/claude-desktop-archive-keyring.asc
  if ! grep -rqs "downloads.claude.ai/claude-desktop/apt" /etc/apt/sources.list.d/; then
    echo "deb [arch=amd64,arm64 signed-by=/usr/share/keyrings/claude-desktop-archive-keyring.asc] https://downloads.claude.ai/claude-desktop/apt/stable stable main" \
      > /etc/apt/sources.list.d/claude-desktop.list
  fi
}

setup_vscode_repo() {
  # Microsoft's official apt repo for VS Code (as documented on code.visualstudio.com).
  apt-get install "${APT_OPTS[@]}" wget gpg
  wget -qO- https://packages.microsoft.com/keys/microsoft.asc | gpg --dearmor --yes -o /usr/share/keyrings/microsoft.gpg
  chmod 0644 /usr/share/keyrings/microsoft.gpg
  if ! grep -rqs "packages.microsoft.com/repos/code" /etc/apt/sources.list.d/; then
    cat > /etc/apt/sources.list.d/vscode.sources <<EOF
Types: deb
URIs: https://packages.microsoft.com/repos/code
Suites: stable
Components: main
Architectures: amd64,arm64,armhf
Signed-By: /usr/share/keyrings/microsoft.gpg
EOF
  fi
  # We manage the repo ourselves; stop the package from adding a duplicate.
  echo "code code/add-microsoft-repo boolean false" | debconf-set-selections
  # Let unattended-upgrades keep VS Code current, like Claude Desktop does.
  cat > /etc/apt/apt.conf.d/52ai-control-panel-vscode <<'EOF'
// Managed by ai-control-panel: auto-update VS Code from Microsoft's repo.
Unattended-Upgrade::Origins-Pattern {
	"origin=code stable,archive=stable,site=packages.microsoft.com";
};
EOF
}

setup_gh_repo() {
  # GitHub CLI's official apt repo (as documented at github.com/cli/cli).
  apt-get install "${APT_OPTS[@]}" wget
  mkdir -p -m 755 /etc/apt/keyrings
  wget -qO /etc/apt/keyrings/githubcli-archive-keyring.gpg https://cli.github.com/packages/githubcli-archive-keyring.gpg
  chmod go+r /etc/apt/keyrings/githubcli-archive-keyring.gpg
  if ! grep -rqs "cli.github.com/packages" /etc/apt/sources.list.d/; then
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" \
      > /etc/apt/sources.list.d/github-cli.list
  fi
  # Let unattended-upgrades keep gh current too.
  cat > /etc/apt/apt.conf.d/52ai-control-panel-gh <<'EOF'
// Managed by ai-control-panel: auto-update GitHub CLI from GitHub's repo.
Unattended-Upgrade::Origins-Pattern {
	"origin=gh,codename=stable,site=cli.github.com";
};
EOF
}

setup_gcloud_repo() {
  # Google's official apt repo for the Google Cloud CLI (gcloud, bq), as
  # documented at cloud.google.com/sdk/docs/install. The signing key ships in
  # packaging/ (fingerprint 35BA A0B3 3E9E B396 F59C A838 C0BA 5CE6 DC63 15A3).
  install -m 0644 "$SCRIPT_DIR/packaging/google-cloud-archive-keyring.asc" \
    /usr/share/keyrings/cloud.google.asc
  if ! grep -rqs "packages.cloud.google.com/apt" /etc/apt/sources.list.d/; then
    echo "deb [signed-by=/usr/share/keyrings/cloud.google.asc] https://packages.cloud.google.com/apt cloud-sdk main" \
      > /etc/apt/sources.list.d/google-cloud-sdk.list
  fi
  # Let unattended-upgrades keep it current.
  cat > /etc/apt/apt.conf.d/52ai-control-panel-gcloud <<'EOF'
// Managed by ai-control-panel: auto-update the Google Cloud CLI from Google's repo.
Unattended-Upgrade::Origins-Pattern {
	"origin=cloud-sdk,codename=cloud-sdk,site=packages.cloud.google.com";
};
EOF
}

# Android Studio: Google's official Linux tarball, unpacked to /opt and
# replaced wholesale on update. Settings and the SDK live in the user's home
# (~/.config/Google, ~/Android/Sdk) and are untouched.
STUDIO_DIR=/opt/android-studio
install_android_studio() {
  if pgrep -f "^$STUDIO_DIR/(jbr|bin)/" >/dev/null; then
    echo "Android Studio is running. Close it, then try again." >&2
    exit 1
  fi
  apt-get install "${APT_OPTS[@]}" curl python3 cpu-checker android-udev-rules

  # Version, URL and SHA-256 come from Google's download page (versions.py
  # only accepts Google download hosts). Nothing is trusted from the caller.
  local info version url sha cache tmp
  info=$(python3 -I "$SCRIPT_DIR/versions.py" --android-studio-latest)
  read -r version url sha <<<"$info"
  [[ "$version" =~ ^[0-9.]+$ && "$sha" =~ ^[0-9a-f]{64}$ && "$url" == https://* ]] || {
    echo "Could not read Android Studio download details: $info" >&2; exit 1; }

  cache=/var/cache/ai-control-panel
  mkdir -p "$cache"
  echo "Downloading Android Studio $version"
  curl -fL --retry 3 -o "$cache/android-studio.tar.gz" "$url"
  echo "$sha  $cache/android-studio.tar.gz" | sha256sum -c - || {
    rm -f "$cache/android-studio.tar.gz"; echo "Checksum mismatch, download discarded" >&2; exit 1; }

  tmp=$(mktemp -d /opt/.android-studio-new.XXXXXX)
  tar -xzf "$cache/android-studio.tar.gz" -C "$tmp"
  rm -f "$cache/android-studio.tar.gz"
  [ -d "$tmp/android-studio/bin" ] || { rm -rf "$tmp"; echo "Unexpected archive layout" >&2; exit 1; }
  echo "$version" > "$tmp/android-studio/.ai-control-panel-version"
  # Swap in the new version, then delete the old one.
  rm -rf "$STUDIO_DIR.old"
  [ -d "$STUDIO_DIR" ] && mv "$STUDIO_DIR" "$STUDIO_DIR.old"
  mv "$tmp/android-studio" "$STUDIO_DIR"
  rm -rf "$tmp" "$STUDIO_DIR.old"

  # Launcher command and app-menu entry.
  local exe="$STUDIO_DIR/bin/studio"
  [ -x "$exe" ] || exe="$STUDIO_DIR/bin/studio.sh"
  ln -sf "$exe" /usr/local/bin/android-studio
  local icon="$STUDIO_DIR/bin/studio.svg"
  [ -f "$icon" ] || icon="$STUDIO_DIR/bin/studio.png"
  mkdir -p /usr/local/share/applications
  cat > /usr/local/share/applications/android-studio.desktop <<EOF
[Desktop Entry]
Name=Android Studio
Comment=The official IDE for Android development
Exec=$exe %f
Icon=$icon
StartupWMClass=jetbrains-studio
Terminal=false
Type=Application
Categories=Development;IDE;
EOF

  # Emulator hardware acceleration needs /dev/kvm; the kvm group grants it.
  if [ -n "$SUDO_USER" ] && [ "$SUDO_USER" != root ] && getent group kvm >/dev/null; then
    usermod -aG kvm "$SUDO_USER"
  fi
}

case "$ACTION" in
  status)
    # active, inactive, failed…, or missing when the service isn't installed.
    unit_state() {
      if ! systemctl cat "$1" >/dev/null 2>&1; then echo missing; return; fi
      systemctl is-active "$1" 2>/dev/null || true
    }
    D_STATE=$(unit_state docker)
    O_STATE=$(unit_state ollama)
    O_NET="local"
    if [ -f /etc/systemd/system/ollama.service.d/override.conf ] && grep -q "0.0.0.0" /etc/systemd/system/ollama.service.d/override.conf; then
      O_NET="network"
    fi
    W_STATE="stopped"
    W_NET="local"
    if [ "$D_STATE" = "active" ]; then
      if docker ps --format '{{.Names}}' 2>/dev/null | grep -q '^open-webui$'; then
        W_STATE="running"
      elif ! docker ps -a --format '{{.Names}}' 2>/dev/null | grep -q '^open-webui$'; then
        W_STATE="missing"
      fi
      W_NET=$(webui_net_mode)
      C_STATE=$(chatui_state)
    fi
    echo "$D_STATE|$O_STATE|$O_NET|$W_STATE|$W_NET|${C_STATE:-stopped}"
    ;;
  docker-start)
    systemctl start docker
    ;;
  docker-stop)
    systemctl stop docker.socket docker.service
    ;;
  ollama-start)
    systemctl start ollama
    ;;
  ollama-stop)
    systemctl stop ollama
    ;;
  ollama-net)
    if [ "$MODE" = "network" ]; then HOST_VAL="0.0.0.0:11434"; else HOST_VAL="127.0.0.1:11434"; fi
    write_ollama_override "$HOST_VAL" "$(ollama_setting OLLAMA_CONTEXT_LENGTH)" "$(ollama_setting OLLAMA_KV_CACHE_TYPE)"
    ;;
  ollama-context)
    # Context length for every model Ollama runs: default, or 8k to 128k tokens.
    case "$MODE" in
      default) CTX="" ;;
      8192|16384|32768|65536|131072) CTX="$MODE" ;;
      *) echo "Context length not allowed: $MODE" >&2; exit 1 ;;
    esac
    write_ollama_override "$(current_host)" "$CTX" "$(ollama_setting OLLAMA_KV_CACHE_TYPE)"
    ;;
  ollama-memory-saver)
    # on: flash attention and an 8-bit context cache; off: Ollama's defaults.
    case "$MODE" in
      on) KV="q8_0" ;;
      off) KV="" ;;
      *) echo "Expected on or off: $MODE" >&2; exit 1 ;;
    esac
    write_ollama_override "$(current_host)" "$(ollama_setting OLLAMA_CONTEXT_LENGTH)" "$KV"
    ;;
  ollama-context-get)
    ollama_setting OLLAMA_CONTEXT_LENGTH
    ;;
  webui-start)
    MIGRATED=false
    if webui_needs_migration; then
      webui_recreate "$(webui_net_mode)"
      MIGRATED=true
    elif ! docker ps -a --format '{{.Names}}' | grep -q '^open-webui$'; then
      webui_recreate local
    fi
    docker start open-webui >/dev/null
    # A container from before host networking saved Ollama's old address in
    # Open WebUI's settings; point it at the laptop's Ollama.
    if [ "$MIGRATED" = true ] && webui_ollama fix | grep -q '"changed": true'; then
      docker restart open-webui >/dev/null
    fi
    ;;
  webui-ollama-check)
    webui_ollama check
    ;;
  webui-ollama-fix)
    # webui-ollama-fix [URL]: point Open WebUI at the Ollama at URL (default this laptop's).
    TARGET="${MODE:-http://127.0.0.1:11434}"
    valid_url "$TARGET" || { echo "Not a server address: $TARGET" >&2; exit 1; }
    OUT=$(webui_ollama fix "$TARGET")
    echo "$OUT"
    if echo "$OUT" | grep -q '"changed": true'; then docker restart open-webui >/dev/null; fi
    ;;
  webui-stop)
    docker stop open-webui
    ;;
  webui-net)
    [ "$MODE" = "network" ] || MODE=local
    webui_recreate "$MODE"
    ;;
  chatui-start)
    systemctl is-active --quiet docker || systemctl start docker
    docker ps -a --format '{{.Names}}' | grep -q '^chat-ui$' || chatui_recreate
    docker start chat-ui >/dev/null
    ;;
  chatui-stop)
    docker stop chat-ui
    ;;

  # ---------------- software install / update ----------------
  apt-refresh)
    apt-get update -q
    ;;
  apt-upgrade)
    shift
    check_pkgs "$@"
    apt-get update -q
    apt-get install --only-upgrade "${APT_OPTS[@]}" "$@"
    ;;
  apt-install)
    shift
    check_pkgs "$@"
    apt-get update -q
    apt-get install "${APT_OPTS[@]}" "$@"
    ;;
  gh-install)
    setup_gh_repo
    apt-get update -q
    apt-get install "${APT_OPTS[@]}" gh
    ;;
  gcloud-install)
    setup_gcloud_repo
    apt-get update -q
    apt-get install "${APT_OPTS[@]}" google-cloud-cli
    ;;
  docker-install)
    apt-get update -q
    apt-get install "${APT_OPTS[@]}" docker.io
    systemctl enable --now docker
    ;;
  claude-install)
    setup_claude_repo
    apt-get update -q
    apt-get install "${APT_OPTS[@]}" claude-desktop
    ;;
  vscode-install)
    setup_vscode_repo
    apt-get update -q
    apt-get install "${APT_OPTS[@]}" code
    ;;
  android-studio-install)
    install_android_studio
    ;;
  ollama-install|ollama-update)
    # Ollama has no apt repo; its official installer is the native route and
    # also upgrades in place (keeps models and the systemd override).
    apt-get install "${APT_OPTS[@]}" curl
    curl -fsSL https://ollama.com/install.sh | sh
    ;;
  webui-install)
    systemctl is-active --quiet docker || systemctl start docker
    docker pull "$WEBUI_IMAGE"
    if ! docker ps -a --format '{{.Names}}' | grep -q '^open-webui$'; then
      webui_recreate local
    fi
    ;;
  chatui-install|chatui-update)
    python3 "$SCRIPT_DIR/requirements.py" --check chat-ui || exit 1
    systemctl is-active --quiet docker || systemctl start docker
    WAS_RUNNING=false
    [ "$(chatui_state)" = running ] && WAS_RUNNING=true
    docker pull "$CHATUI_IMAGE"
    chatui_recreate
    [ "$WAS_RUNNING" = true ] && docker start chat-ui >/dev/null
    docker image prune -f >/dev/null 2>&1 || true
    ;;
  webui-update)
    systemctl is-active --quiet docker || systemctl start docker
    docker pull "$WEBUI_IMAGE"
    WAS_RUNNING=false
    if docker ps --format '{{.Names}}' | grep -q '^open-webui$'; then WAS_RUNNING=true; fi
    webui_recreate "$(webui_net_mode)"
    # An update should leave the UI usable even if it was stopped before.
    [ "$WAS_RUNNING" = true ] || docker start open-webui >/dev/null
    docker image prune -f >/dev/null 2>&1 || true
    ;;
  *)
    echo "Unknown command"
    exit 1
    ;;
esac
