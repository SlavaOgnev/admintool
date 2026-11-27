#!/usr/bin/env bash
# shellcheck shell=bash
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
mkdir -p "$PROJECT_ROOT/logs"
ERR_LOG="$PROJECT_ROOT/logs/admintool.err"
CONFIG="$PROJECT_ROOT/conf/thresholds.json"
now() { date '+%F %T'; }
log_error() { printf '%s ERROR %s\n' "$(now)" "$*" | tee -a "$ERR_LOG" >&2; }
require() {
  local dep
  for dep in "$@"; do
    if ! command -v "$dep" >/dev/null 2>&1; then
      log_error "Missing dependency: $dep"; return 3
    fi
  done
}
config_num() {
  jq -er --arg key "$1" '.[$key] | select(type == "number")' "$CONFIG"
}
validate_config() {
  if [[ ! -r "$CONFIG" ]] || ! jq -e 'all([.cpu,.mem,.disk,.loss,.failed_logins][]; type == "number" and . >= 0 and . <= 100)' "$CONFIG" >/dev/null; then
    log_error "Missing or invalid configuration: $CONFIG"; return 3
  fi
}
