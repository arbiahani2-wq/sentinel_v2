#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SENTINELOPS_DIR="${SENTINELOPS_DIR:-$(cd "$SCRIPT_DIR/.." && pwd)}"
export SENTINELOPS_DIR
OTEL_DEMO_DIR="${OTEL_DEMO_DIR:-$HOME/opentelemetry-demo}"
OVERLAY_FILE="$SENTINELOPS_DIR/deploy/docker-compose.otel.yaml"

DEV_SERVICES=(
  prometheus
  otel-collector
  frontend
  checkout
  cart
  valkey-cart
)

usage() {
  cat <<'EOF'
Usage: ./scripts/otel_stack.sh <command> [extra docker compose args]

Commands:
  dev          Start lightweight OpenTelemetry Demo subset (6 core containers, --no-deps)
  demo         Start full OpenTelemetry Demo stack with SentinelIOps overlay
  status       Show running Compose services
  stop         Stop and remove Compose containers (preserves images and named volumes)
  disk         Show Docker disk usage and Compose images
  prune-cache  Prune unused Docker build cache safely (docker builder prune -f)
  help         Show this help message

Environment variables:
  OTEL_DEMO_DIR     Path to opentelemetry-demo repo (default: $HOME/opentelemetry-demo)
  SENTINELOPS_DIR   Path to sentinelops-ai repo (default: script parent directory)
EOF
}

require_paths() {
  if [[ ! -f "$OTEL_DEMO_DIR/compose.yaml" ]]; then
    echo "Error: $OTEL_DEMO_DIR/compose.yaml not found. Set OTEL_DEMO_DIR." >&2
    exit 1
  fi
  if [[ ! -f "$OVERLAY_FILE" ]]; then
    echo "Error: $OVERLAY_FILE not found." >&2
    exit 1
  fi
}

run_compose() {
  require_paths
  docker compose \
    --project-directory "$OTEL_DEMO_DIR" \
    -f "$OTEL_DEMO_DIR/compose.yaml" \
    -f "$OVERLAY_FILE" \
    "$@"
}

cmd="${1:-help}"
if [[ $# -gt 0 ]]; then
  shift
fi

case "$cmd" in
  dev)
    run_compose up -d --no-deps "${DEV_SERVICES[@]}" "$@"
    ;;
  demo)
    run_compose up -d "$@"
    ;;
  status)
    run_compose ps "$@"
    ;;
  stop)
    run_compose down "$@"
    ;;
  disk)
    docker system df
    echo ""
    run_compose images "$@"
    ;;
  prune-cache)
    docker builder prune -f
    ;;
  help|-h|--help)
    usage
    ;;
  *)
    echo "Unknown command: $cmd" >&2
    usage
    exit 1
    ;;
esac
