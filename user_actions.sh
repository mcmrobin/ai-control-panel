#!/usr/bin/env bash
# Actions that install into your home folder and so run as you, not root.
# (ai_backend.sh handles everything that needs sudo.)
set -euo pipefail
HERE="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"

die() { echo "$*" >&2; exit 1; }

# AWS CLI v2 with AWS's official installer, in ~/.local (AWS's documented
# no-sudo install). The download is checked against AWS's PGP signature
# with the key in packaging/aws-cli-public-key.asc before anything runs.
aws_cli_install() {
  local arch
  case "$(uname -m)" in
    x86_64) arch=x86_64 ;;
    aarch64) arch=aarch64 ;;
    *) die "AWS CLI v2 has no Linux build for $(uname -m)." ;;
  esac
  for tool in curl unzip gpg gpgv; do
    command -v "$tool" >/dev/null || die "'$tool' is needed: sudo apt install $tool"
  done

  local url="https://awscli.amazonaws.com/awscli-exe-linux-$arch.zip"
  local tmp
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' RETURN

  curl -fsSL --retry 2 -o "$tmp/awscli.zip" "$url"
  curl -fsSL --retry 2 -o "$tmp/awscli.zip.sig" "$url.sig"
  gpg --batch --quiet --dearmor -o "$tmp/aws.gpg" < "$HERE/packaging/aws-cli-public-key.asc"
  gpgv --keyring "$tmp/aws.gpg" "$tmp/awscli.zip.sig" "$tmp/awscli.zip" 2>/dev/null \
    || die "The AWS CLI download failed its signature check; nothing was installed."

  unzip -q "$tmp/awscli.zip" -d "$tmp"
  mkdir -p "$HOME/.local/bin"
  "$tmp/aws/install" --install-dir "$HOME/.local/aws-cli" \
    --bin-dir "$HOME/.local/bin" --update >/dev/null

  # The installer keeps every old version next to the new one; drop them.
  local cur
  cur="$(readlink -f "$HOME/.local/aws-cli/v2/current")"
  for d in "$HOME"/.local/aws-cli/v2/*/; do
    d="${d%/}"
    [ "$d" = "$cur" ] || [ -L "$d" ] || rm -rf -- "$d"
  done
}

# The Hugging Face server: Transformers' own `transformers serve`, in a Python
# virtual environment in your home folder, run by a systemd user service on
# 127.0.0.1:8000 (an OpenAI-style API). HF_HUB_OFFLINE=1 keeps it to models
# already downloaded (Models page), so nothing downloads behind your back.
HF_DIR="$HOME/.local/share/ai-control-panel/hf-server"
HF_UNIT="ai-hf-server.service"
HF_PORT=8000
# The Hugging Face cache the panel downloads into; the service reads the same one.
HF_CACHE_HOME="${HF_HOME:-${XDG_CACHE_HOME:-$HOME/.cache}/huggingface}"

hf_server_install() {
  python3 "$HERE/requirements.py" --check hf-server || exit 1
  python3 -c 'import ensurepip' 2>/dev/null \
    || die "Python's venv module is missing: install 'Python 3 + pip/venv' in Dev Tools first."
  [ -x "$HF_DIR/bin/python" ] || python3 -m venv "$HF_DIR"
  "$HF_DIR/bin/pip" install --quiet --upgrade pip
  "$HF_DIR/bin/pip" install --quiet --upgrade "transformers[serving]" torch accelerate
  mkdir -p "$HOME/.config/systemd/user"
  cat > "$HOME/.config/systemd/user/$HF_UNIT" <<EOF
[Unit]
Description=Hugging Face server (transformers serve) for AI Control Panel

[Service]
Environment=HF_HUB_OFFLINE=1
Environment=HF_HOME=$HF_CACHE_HOME
ExecStart=$HF_DIR/bin/transformers serve --host 127.0.0.1 --port $HF_PORT
Restart=on-failure
EOF
  systemctl --user daemon-reload
}

hf_server_status() {
  if [ ! -f "$HOME/.config/systemd/user/$HF_UNIT" ]; then echo missing; return; fi
  systemctl --user is-active "$HF_UNIT" 2>/dev/null || true
}

case "${1:-}" in
  aws-cli-install) aws_cli_install ;;
  hf-server-install|hf-server-update) hf_server_install ;;
  hf-server-start) systemctl --user start "$HF_UNIT" ;;
  hf-server-stop) systemctl --user stop "$HF_UNIT" ;;
  hf-server-status) hf_server_status ;;
  *) die "Unknown action: ${1:-}" ;;
esac
