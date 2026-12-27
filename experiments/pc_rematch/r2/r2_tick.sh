#!/bin/bash
# r2_tick.sh: once an hour, ends when the bucket's number of files has changed (then the agent lists frc-2026/ through the Cloudflare tool). wrangler, read only.
cd "${FVS_WORK:-$(cd "$(dirname "$0")/../../.." && pwd)/data/work}/exp109_r2_videos_20261223/tmp"; n() { wrangler r2 bucket info frc-match-tracker-data 2>/dev/null | awk '/object_count/{gsub(",","",$2);print $2}'; }
a=${LAST:-$(n)}; while :; do sleep "${EVERY:-3600}"; b=$(n); [ -n "$b" ] && [ "$b" != "$a" ] && { echo "R2: $a files an hour ago, $b now ($(date '+%F %T'))"; exit; }; done
