#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"
require python3 jq ping ss df free || exit 3
validate_config || exit 3
SELECTED=()
FORMAT=html
while (($#)); do
  case "$1" in
    --health) SELECTED+=(health);;
    --logs) SELECTED+=(logs);;
    --audit) SELECTED+=(audit);;
    --respond) SELECTED+=(respond);;
    --report) SELECTED+=(report);;
    --all) SELECTED=(health logs audit respond report);;
    --format) shift; [[ $# -gt 0 ]] || { log_error 'Missing --format value';exit 3; }; FORMAT="$1";;
    *) log_error "Unknown option: $1";exit 3;;
  esac
  shift
done
[[ ${#SELECTED[@]} -gt 0 ]] || { echo 'Use --health --logs --audit --respond --report or --all';exit 3; }
[[ "$FORMAT" == 'html' || "$FORMAT" == 'json' ]] || { log_error 'Invalid format';exit 3; }
for step in "${SELECTED[@]}"; do
  start=$(date +%s%N)
  rc=0
  case "$step" in
    health) bash "$PROJECT_ROOT/bin/health.sh" || rc=$?;;
    logs) python3 "$PROJECT_ROOT/py/logwatch.py" --source journal --out "$PROJECT_ROOT/logs/logwatch.json" || rc=$?;;
    audit) python3 "$PROJECT_ROOT/py/secaudit.py" --out "$PROJECT_ROOT/logs/secaudit.json" || rc=$?;;
    respond) bash "$PROJECT_ROOT/bin/respond.sh" --dry-run || rc=$?;;
    report) python3 "$PROJECT_ROOT/py/report.py" --format "$FORMAT" --out "$PROJECT_ROOT/logs/report.$FORMAT" || rc=$?;;
  esac
  finish=$(date +%s%N)
  duration=$(awk -v a="$start" -v b="$finish" 'BEGIN{printf "%.3f",(b-a)/1000000000}')
  printf '%s step=%s code=%s duration=%ss\n' "$(now)" "$step" "$rc" "$duration" | tee -a "$PROJECT_ROOT/logs/admintool.log"
  # Distinct exit-code contracts: logwatch 1=warning; secaudit 2=critical.
  if (( rc == 3 )) || (( rc > 3 )) || { [[ "$step" == 'logs' ]] && (( rc == 2 )); }; then
    log_error "Stopping after step=$step code=$rc"; exit 3
  fi
  if [[ "$step" == 'report' ]] && (( rc == 2 )); then
    log_error 'No report data in requested period';exit 3
  fi
done
