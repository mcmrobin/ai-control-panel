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

case "${1:-}" in
  aws-cli-install) aws_cli_install ;;
  *) die "Unknown action: ${1:-}" ;;
esac
