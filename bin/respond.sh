#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"
require jq python3 || exit 3
validate_config || exit 3
ACTIONS="$PROJECT_ROOT/logs/actions.log"
OWN_RULES="$PROJECT_ROOT/logs/blocked_ips.txt"
# Safe default: no firewall mutation unless explicitly requested.
APPLY=0
UNBLOCK=0
for arg in "$@"; do
  case "$arg" in
    --apply) APPLY=1;;
    --unblock-all) UNBLOCK=1;;
    --dry-run) APPLY=0;;
    *) log_error "Unknown option: $arg"; exit 3;;
  esac
done
if ((APPLY || UNBLOCK)); then
  require firewall-cmd || exit 3
  if ((EUID != 0)); then log_error 'firewall actions require sudo'; exit 3; fi
fi
if ((UNBLOCK)); then
  if [[ -f "$OWN_RULES" ]]; then
    while IFS= read -r ip; do
      [[ -z "$ip" ]] && continue
      rule="rule family=ipv4 source address=$ip reject"
      if firewall-cmd --query-rich-rule="$rule" >/dev/null 2>&1; then
        firewall-cmd --remove-rich-rule="$rule" >/dev/null
        printf '%s UNBLOCK ip=%s\n' "$(now)" "$ip" | tee -a "$ACTIONS"
      fi
    done < "$OWN_RULES"
    : > "$OWN_RULES"
  fi
  exit 0
fi
LW="$PROJECT_ROOT/logs/logwatch.json"
SA="$PROJECT_ROOT/logs/secaudit.json"
[[ -r "$LW" && -r "$SA" ]] || { log_error 'Required JSON report is missing'; exit 3; }
LIMIT=$(jq -er '.failed_logins' "$CONFIG")
mapfile -t IPS < <(jq -r --argjson lim "$LIMIT" '.top_failed_ips[]? | select(.count > $lim) | .ip' "$LW")
for raw in "${IPS[@]}"; do
  ip=$(python3 - "$raw" <<'PYIP'
import ipaddress,sys
try:
  a=ipaddress.IPv4Address(sys.argv[1])
  if a.is_loopback or a.is_multicast or a.is_unspecified or a.is_link_local or a.is_private:
    raise ValueError('not a public address')
  print(str(a))
except ValueError: sys.exit(1)
PYIP
) || { printf '%s SKIP invalid/unsafe IP=%s\n' "$(now)" "$raw" | tee -a "$ACTIONS"; continue; }
  rule="rule family=ipv4 source address=$ip reject"
  if ((APPLY)); then
    if firewall-cmd --query-rich-rule="$rule" >/dev/null 2>&1; then
      printf '%s SKIP existing IP=%s\n' "$(now)" "$ip" | tee -a "$ACTIONS"
      continue
    fi
    timeout=$(jq -r '.firewall_timeout // "10m"' "$CONFIG")
    [[ "$timeout" =~ ^[0-9]+[smh]$ ]] || { log_error 'Invalid timeout';exit 3; }
    firewall-cmd --add-rich-rule="$rule" --timeout="$timeout" >/dev/null
    printf '%s\n' "$ip" >> "$OWN_RULES"
    printf '%s BLOCK ip=%s reason=failed_logins\n' "$(now)" "$ip" | tee -a "$ACTIONS"
  else
    printf '%s DRY_RUN block ip=%s reason=failed_logins\n' "$(now)" "$ip" | tee -a "$ACTIONS"
  fi
done
unexpected=$(jq -r '.unexpected_ports | join(",")' "$SA")
if [[ -n "$unexpected" ]]; then
  printf '%s WARN unexpected_ports=%s (manual review required)\n' "$(now)" "$unexpected" | tee -a "$ACTIONS"
fi
latest=$(find "$PROJECT_ROOT/logs" -maxdepth 1 -type f -name 'health_*.log' | sort | tail -1)
if [[ -n "$latest" ]] && grep -q 'cpu=CRIT' "$latest"; then
  python3 "$PROJECT_ROOT/py/report.py" --top-processes --out "$PROJECT_ROOT/logs/top_processes.json"
  printf '%s INFO captured top_processes\n' "$(now)" | tee -a "$ACTIONS"
fi
