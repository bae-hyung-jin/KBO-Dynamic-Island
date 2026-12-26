#!/bin/bash
# 일정을 새로 만들고, 바뀐 것이 있으면 GitHub에 올린다. cron이 6시간마다 실행한다.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

# 앞선 실행이 아직 끝나지 않았으면 건너뛴다.
exec 9> "$(git rev-parse --git-dir)/update.lock"
flock -n 9 || exit 0

# 다른 곳에서 올린 코드를 먼저 받아야 push가 거절되지 않는다.
timeout 120 git pull -q --rebase origin main

mkdir -p calendars
echo "[$(date '+%F %T')] $(python3 build_calendar.py calendars)"
git add calendars
git diff --cached --quiet || git commit -qm "일정 업데이트 $(date '+%F %H:%M')"

# 지난번에 인터넷 문제로 못 올린 것까지 함께 올린다.
if [ -n "$(git log origin/main..HEAD --oneline)" ]; then
    timeout 120 git push -q origin main
    echo "GitHub에 올림"
fi
