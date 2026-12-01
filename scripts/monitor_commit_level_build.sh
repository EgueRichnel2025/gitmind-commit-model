#!/usr/bin/env bash
# Read-only monitor for the full train + validation commit-level build.
set -u
PID="${1:?Usage: $0 <build-pid>}"
OUT="/home/richnel/Projet/gitmind-commit-model-data/commit_chronicle_f4_commit_level"
LOG="$OUT/monitor_build.log"
INTERVAL_SECONDS="${INTERVAL_SECONDS:-30}"
WARN_FREE_BYTES=$((100 * 1024 * 1024 * 1024))
WARN_TEMP_BYTES=$((100 * 1024 * 1024 * 1024))

format_bytes() {
  awk -v b="$1" 'BEGIN {
    split("B KiB MiB GiB TiB",u," ");
    i=1; while (b>=1024 && i<5) { b/=1024; i++ }
    printf "%.2f %s",b,u[i]
  }'
}

while true; do
  now="$(date '+%Y-%m-%d %H:%M:%S %Z')"
  if [[ ! -r "/proc/$PID/status" ]]; then
    printf '[%s] BUILD_FINISHED_OR_STOPPED pid=%s\n' "$now" "$PID" | tee -a "$LOG"
    break
  fi

  read -r etime cpu mem rss stat < <(ps -p "$PID" -o etime=,%cpu=,%mem=,rss=,stat= 2>/dev/null | awk '{print $1,$2,$3,$4,$5}')
  active_split="train"
  work_dir="$OUT/.work/train"
  if [[ ! -d "$work_dir" && -d "$OUT/.work/validation" ]]; then
    active_split="validation"
    work_dir="$OUT/.work/validation"
  fi
  temp_bytes=0
  [[ -d "$work_dir" ]] && temp_bytes="$(du -sb "$work_dir" 2>/dev/null | awk '{print $1}')"
  read -r free_bytes used_pct < <(df -B1 "$OUT" | awk 'NR==2 {print $4,$5}')
  ram_available="$(awk '/MemAvailable/ {print $2*1024}' /proc/meminfo)"
  ram_h="$(format_bytes "$((rss * 1024))")"
  temp_h="$(format_bytes "$temp_bytes")"
  free_h="$(format_bytes "$free_bytes")"

  progress="progress unavailable"
  progress_file="$OUT/.progress.json"
  if [[ -f "$progress_file" ]]; then
    progress="$(python3 - "$progress_file" <<'PY'
import json, sys
try:
    d=json.load(open(sys.argv[1], encoding="utf-8"))
    overall=d.get("overall_progress_percent")
    query=d.get("query_progress_percent")
    phase=d.get("phase","")
    split=d.get("split","")
    overall_text=f"{overall:.1f}%" if isinstance(overall,(int,float)) else "n/a"
    query_text=f"{query:.1f}%" if isinstance(query,(int,float)) else "n/a"
    print(f"{split} overall={overall_text} query={query_text} phase={phase}")
except Exception:
    print("progress file unreadable")
PY
)"
  fi
  bucket_dir="$work_dir/buckets"
  bucket_count=0
  [[ -d "$bucket_dir" ]] && bucket_count="$(find "$bucket_dir" -mindepth 1 -maxdepth 1 -type d 2>/dev/null | wc -l)"
  output_files=0
  [[ -d "$OUT/train" ]] && output_files=$((output_files + $(find "$OUT/train" -maxdepth 1 -type f -name 'part-*.parquet' 2>/dev/null | wc -l)))
  [[ -d "$OUT/validation" ]] && output_files=$((output_files + $(find "$OUT/validation" -maxdepth 1 -type f -name 'part-*.parquet' 2>/dev/null | wc -l)))

  warning=""
  (( free_bytes < WARN_FREE_BYTES )) && warning=" WARNING: free disk below 100 GiB"
  (( temp_bytes > WARN_TEMP_BYTES )) && warning="$warning WARNING: temp workspace above 100 GiB"
  (( ram_available < 536870912 )) && warning="$warning WARNING: available RAM below 512 MiB"

  line="[$now] RUNNING pid=$PID split=$active_split elapsed=$etime CPU=${cpu}% RAM=$ram_h temp=$temp_h buckets=$bucket_count output_parquet_files=$output_files free=$free_h disk_used=$used_pct | $progress$warning"
  printf '%s\n' "$line" | tee -a "$LOG"
  sleep "$INTERVAL_SECONDS"
done
printf '\nSurveillance terminée. Le build n’a pas été modifié.\n'
