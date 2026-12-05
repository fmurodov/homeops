#!/usr/bin/env bash
# Start or stop the Home Assistant test copy on talos1018. Each start restores
# the newest HA backup from B2. Flux is suspended while it runs.
set -euo pipefail

k=(kubectl -n home-assistant-test)

case "${1:-}" in
  up)
    flux suspend kustomization home-assistant-test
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
    flux resume kustomization home-assistant-test
    ;;
  *)
    echo "Usage: $0 up [image] | down" >&2
    exit 1
    ;;
esac
