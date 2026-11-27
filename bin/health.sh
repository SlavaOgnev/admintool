#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"
require jq ping df free awk date python3 || exit 3
validate_config || exit 3
CPU_LIMIT=$(config_num cpu)
MEM_LIMIT=$(config_num mem)
DISK_LIMIT=$(config_num disk)
LOSS_LIMIT=$(config_num loss)
PING_HOST=$(jq -r '.ping_host // "8.8.8.8"' "$CONFIG")
MOUNTS=$(jq -r '.mount_points // ["/", "/var", "/home"] | .[]' "$CONFIG")
CRITICAL_MULTIPLIER=$(jq -r '.critical_multiplier // 1.2' "$CONFIG")
status() {
  local value="$1" limit="$2"
  awk -v n="$value" -v t="$limit" -v m="$CRITICAL_MULTIPLIER" 'BEGIN {if(n > t*m) exit 2; if(n > t) exit 1; exit 0}'
}
STATUS=0
mark() { local rc=$1; if ((rc>STATUS)); then STATUS=$rc; fi; }
check_cpu() {
  local first second pct
  first=$(awk '/^cpu / {idle=$5+$6;total=0; for(i=2;i<=9;i++)total+=$i;print idle,total;exit}' /proc/stat)
  sleep 1
  second=$(awk '/^cpu / {idle=$5+$6;total=0; for(i=2;i<=9;i++)total+=$i;print idle,total;exit}' /proc/stat)
  pct=$(awk -v a="$first" -v b="$second" 'BEGIN{split(a,x," ");split(b,y," ");d=y[2]-x[2]; if(d<=0)print 0;else printf "%.1f",100*(1-(y[1]-x[1])/d)}')
  CPU_VALUE="$pct"
  local rc=0; status "$pct" "$CPU_LIMIT" || rc=$?
  mark "$rc"; CPU_STATUS=$(case $rc in 0) echo OK;;1) echo WARN;;2) echo CRIT;;esac)
}
check_mem() {
  local pct
  # Ubuntu 24.04: free "used" already accounts for cache; available is more meaningful.
  pct=$(free -m | awk '/^Mem:/ {if($2>0)printf "%.1f",100*($2-$7)/$2; else print 0}')
  MEM_VALUE="$pct"
  local rc=0; status "$pct" "$MEM_LIMIT" || rc=$?
  mark "$rc"; MEM_STATUS=$(case $rc in 0) echo OK;;1) echo WARN;;2) echo CRIT;;esac)
}
check_disk() {
  local m pct rc
  DISK_STATUS=OK; DISK_VALUE=""
  while IFS= read -r m; do
    [[ -z "$m" ]] && continue
    [[ -d "$m" ]] || { log_error "Mount path missing: $m"; continue; }
    pct=$(df -P "$m" | awk 'NR==2{gsub(/%/,"",$5); print $5}')
    [[ "$pct" =~ ^[0-9]+$ ]] || { log_error "Cannot read disk usage for $m"; continue; }
    DISK_VALUE+="${m}:${pct}% "
    rc=0; status "$pct" "$DISK_LIMIT" || rc=$?
    mark "$rc"
    ((rc == 2)) && DISK_STATUS=CRIT || { ((rc == 1)) && [[ "$DISK_STATUS" != CRIT ]] && DISK_STATUS=WARN || true; }
  done <<< "$MOUNTS"
}
check_net() {
  local output pct rc
  output=$(LC_ALL=C ping -c 5 -W 2 "$PING_HOST" 2>&1) || true
  pct=$(grep -oE '[0-9]+(\.[0-9]+)?% packet loss' <<< "$output" | head -1 | cut -d% -f1 || true)
  [[ -z "$pct" ]] && pct=100
  NET_VALUE="$pct"
  rc=0; status "$pct" "$LOSS_LIMIT" || rc=$?
  mark "$rc"; NET_STATUS=$(case $rc in 0) echo OK;;1) echo WARN;;2) echo CRIT;;esac)
}
check_cpu
check_mem
check_disk
check_net
LOAD_AVG=$(awk '{print $1","$2","$3}' /proc/loadavg)
MSG="$(now) | cpu=${CPU_STATUS}(${CPU_VALUE}%) load=${LOAD_AVG} | mem=${MEM_STATUS}(${MEM_VALUE}%) | disk=${DISK_STATUS}(${DISK_VALUE}) | net=${NET_STATUS}(${NET_VALUE}%)"
OUT="$PROJECT_ROOT/logs/health_$(date +%F_%H-%M-%S).log"
printf '%s\n' "$MSG" | tee "$OUT"
exit "$STATUS"
