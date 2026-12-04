#!/usr/bin/env bash
set -e

ACTION=$1
MODE=$2

case "$ACTION" in
  status)
    D_STATE=$(systemctl is-active docker 2>/dev/null || echo "inactive")
    O_STATE=$(systemctl is-active ollama 2>/dev/null || echo "inactive")
    O_NET="local"
    if [ -f /etc/systemd/system/ollama.service.d/override.conf ] && grep -q "0.0.0.0" /etc/systemd/system/ollama.service.d/override.conf; then
      O_NET="network"
    fi
    W_STATE="stopped"
    W_NET="local"
    if [ "$D_STATE" = "active" ]; then
      if docker ps --format '{{.Names}}' 2>/dev/null | grep -q '^open-webui$'; then
        W_STATE="running"
      fi
      PORT_INFO=$(docker inspect -f '{{json .HostConfig.PortBindings}}' open-webui 2>/dev/null || echo "")
      if echo "$PORT_INFO" | grep -qE '"HostIp":"(0\.0\.0\.0)?"'; then
        W_NET="network"
      fi
    fi
    echo "$D_STATE|$O_STATE|$O_NET|$W_STATE|$W_NET"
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
    mkdir -p /etc/systemd/system/ollama.service.d
    if [ "$MODE" = "network" ]; then
      HOST_VAL="0.0.0.0:11434"
    else
      HOST_VAL="127.0.0.1:11434"
    fi
    printf "[Service]\nEnvironment=\"OLLAMA_HOST=%s\"\n" "$HOST_VAL" > /etc/systemd/system/ollama.service.d/override.conf
    systemctl daemon-reload
    if systemctl is-active --quiet ollama; then
      systemctl restart ollama
    fi
    ;;
  webui-start)
    if docker ps -a --format '{{.Names}}' | grep -q '^open-webui$'; then
      docker start open-webui
    else
      docker run -d -p 127.0.0.1:3000:8080 \
        --add-host=host.docker.internal:host-gateway \
        -v open-webui:/app/backend/data \
        --name open-webui --restart always \
        ghcr.io/open-webui/open-webui:main
    fi
    ;;
  webui-stop)
    docker stop open-webui
    ;;
  webui-net)
    if [ "$MODE" = "network" ]; then
      PORT_BIND="0.0.0.0:3000:8080"
    else
      PORT_BIND="127.0.0.1:3000:8080"
    fi
    WAS_RUNNING=false
    if docker ps --format '{{.Names}}' | grep -q '^open-webui$'; then
      WAS_RUNNING=true
    fi
    docker rm -f open-webui >/dev/null 2>&1 || true
    docker create -p "$PORT_BIND" \
      --add-host=host.docker.internal:host-gateway \
      -v open-webui:/app/backend/data \
      --name open-webui --restart always \
      ghcr.io/open-webui/open-webui:main >/dev/null
    if [ "$WAS_RUNNING" = true ]; then
      docker start open-webui >/dev/null
    fi
    ;;
  *)
    echo "Unknown command"
    exit 1
    ;;
esac
