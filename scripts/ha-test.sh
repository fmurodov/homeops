#!/usr/bin/env bash
# Start or stop the Home Assistant test copy on ocivm-1. Each start restores
# talos1018's newest backup from B2. Flux is suspended while it runs.
set -euo pipefail

kc=(--kubeconfig "$HOME/.kube/ocivm-1")
k=(kubectl "${kc[@]}" -n home-automation)

case "${1:-}" in
  up)
    flux "${kc[@]}" suspend kustomization home-assistant
    # Try a new version first, e.g. the image from a Renovate PR.
    if [ -n "${2:-}" ]; then
      "${k[@]}" set image deploy/home-assistant restore="$2" home-assistant="$2"
    fi
    "${k[@]}" scale deploy/home-assistant --replicas=1
    "${k[@]}" rollout status deploy/home-assistant --timeout=30m
    echo "http://localhost:8123 (Ctrl-C stops the port-forward, not HA)"
    "${k[@]}" port-forward deploy/home-assistant 8123:8123
    ;;
  down)
    "${k[@]}" scale deploy/home-assistant --replicas=0
    flux "${kc[@]}" resume kustomization home-assistant
    ;;
  *)
    echo "Usage: $0 up [image] | down" >&2
    exit 1
    ;;
esac
