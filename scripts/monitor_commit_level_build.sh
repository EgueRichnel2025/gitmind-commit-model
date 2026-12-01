#!/usr/bin/env bash
# Read-only watcher for the currently running GitMind commit-level build.
# It never signals, pauses, or modifies the build process.
set -u

PID="${1:-785860}"
DATA_ROOT="/home/richnel/Projet/gitmind-commit-model-data/commit_chronicle_f4_commit_level"
WORK_DIR="$DATA_ROOT/.work/train"
LOG_FILE="$DATA_ROOT/monitor_train.log"
INTERVAL_SECONDS="${INTERVAL_SECONDS:-60}"
WARN_FREE_BYTES=$((100 * 1024 * 1024 * 1024))
WARN_TEMP_BYTES=$((100 * 1024 * 1024 * 1024))

format_bytes() {
  awk -v b="$1" 'BEGIN {
    split("B KiB MiB GiB TiB",u," ");
    i=1; while (b>=1024 && i<5) { b/=1024; i++ }
    printf "%.2f %s",b,u[i]
  }'
}

sample() {
  local now proc stat etime cpu mem rss temp_bytes free_bytes total_bytes used_pct
  now="$(date '+%Y-%m-%d %H:%M:%S %Z')"
  if [[ ! -r "/proc/$PID/status" ]]; then
    printf '[%s] FINISHED_OR_STOPPED pid=%s\n' "$now" "$PID" | tee -a "$LOG_FILE"
    return 1
  fi

  stat="$(ps -p "$PID" -o stat= 2>/dev/null | xargs || true)"
  if [[ -z "$stat" || "$stat" == Z* ]]; then
    printf '[%s] FINISHED_OR_STOPPED pid=%s state=%s\n' "$now" "$PID" "${stat:-unknown}" | tee -a "$LOG_FILE"
    return 1
  fi

  read -r etime cpu mem rss < <(ps -p "$PID" -o etime=,%cpu=,%mem=,rss= 2>/dev/null | awk '{print $1,$2,$3,$4}')
  temp_bytes=0
  [[ -d "$WORK_DIR" ]] && temp_bytes="$(du -sb "$WORK_DIR" 2>/dev/null | awk '{print $1}')"
  read -r free_bytes total_bytes used_pct < <(df -B1 "$DATA_ROOT" | awk 'NR==2 {print $4,$2,$5}')
  local temp_h free_h rss_h warning=""
  temp_h="$(format_bytes "$temp_bytes")"
  free_h="$(format_bytes "$free_bytes")"
  rss_h="$(format_bytes "$((rss * 1024))")"

  if (( free_bytes < WARN_FREE_BYTES )); then
    warning=" WARNING: free disk below 100 GiB"
  fi
  if (( temp_bytes > WARN_TEMP_BYTES )); then
    warning="$warning WARNING: temp workspace above 100 GiB"
  fi

  local out="[$now] RUNNING pid=$PID elapsed=$etime CPU=${cpu}% RAM=$rss_h temp=$temp_h free=$free_h disk_used=$used_pct$warning"
  printf '%s\n' "$out" | tee -a "$LOG_FILE"

  if [[ -f "$DATA_ROOT/train/part-00000.parquet" ]]; then
    local out_bytes
    out_bytes="$(stat -c %s "$DATA_ROOT/train/part-00000.parquet" 2>/dev/null || echo 0)"
    printf '  train_parquet=%s\n' "$(format_bytes "$out_bytes")" | tee -a "$LOG_FILE"
  fi
  return 0
}

mkdir -p "$DATA_ROOT"
printf 'GitMind dataset monitor — read-only\nPID surveillé: %s\nIntervalle: %ss\nLog: %s\nCtrl+C arrête uniquement la surveillance, pas le traitement.\n\n' "$PID" "$INTERVAL_SECONDS" "$LOG_FILE"
while true; do
  sample || break
  sleep "$INTERVAL_SECONDS"
done
printf '\nSurveillance terminée. Le processus de préparation n’a pas été modifié.\n'
