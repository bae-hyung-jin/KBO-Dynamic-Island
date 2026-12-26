#!/usr/bin/env python3
"""
네이버 스포츠 일정으로 KBO 구독 캘린더(.ics)를 만든다.

사용법: python3 build_calendar.py 출력폴더
추가 패키지 없이 Python 3.9 이상에서 실행된다.
조회가 하나라도 실패하면 기존 파일을 그대로 두고 오류로 끝난다.
"""

import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

API_URL = "https://api-gw.sports.naver.com/schedule/games"
HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Referer": "https://m.sports.naver.com/kbaseball/schedule/index",
}
KST = timezone(timedelta(hours=9))
MONTHS_BACK = 2
MONTHS_AHEAD = 11
GAME_HOURS = 3

# 구단 코드: (이름, 파일 이름)
TEAMS = {
    "HH": ("한화", "hanwha"),
    "HT": ("KIA", "kia"),
    "LG": ("LG", "lg"),
    "LT": ("롯데", "lotte"),
    "NC": ("NC", "nc"),
    "OB": ("두산", "doosan"),
    "SK": ("SSG", "ssg"),
    "SS": ("삼성", "samsung"),
    "WO": ("키움", "kiwoom"),
    "KT": ("KT", "kt"),
}
ROUNDS = {
    "kbo_e": "시범경기",
    "kbo_ps_wd": "와일드카드",
    "kbo_ps_sp": "준플레이오프",
    "kbo_ps_po": "플레이오프",
    "kbo_ps_ks": "한국시리즈",
}


def fetch_month(first_day):
    last_day = (first_day + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    query = urllib.parse.urlencode({
        "fields": "basic,schedule,baseball",
        "upperCategoryId": "kbaseball",
        "fromDate": first_day.isoformat(),
        "toDate": last_day.isoformat(),
        "size": 500,
    })
    request = urllib.request.Request(f"{API_URL}?{query}", headers=HEADERS)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                games = json.load(response)["result"]["games"]
            return [game for game in games if game.get("categoryId") == "kbo"]
        except (OSError, ValueError, KeyError):
            if attempt == 2:
                raise
            time.sleep(5)


def fetch_games(today):
    index = today.year * 12 + today.month - 1
    games = {}
    for offset in range(-MONTHS_BACK, MONTHS_AHEAD + 1):
        year, month = divmod(index + offset, 12)
        for game in fetch_month(date(year, month + 1, 1)):
            games[game["gameId"]] = game
    return sorted(games.values(), key=lambda game: (game["gameDateTime"], game["gameId"]))


def escape(text):
    return str(text).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line):
    """iCalendar 규격에 맞게 한 줄을 75바이트 이하로 나눈다."""
    parts, current = [], ""
    for character in line:
        if len((current + character).encode("utf-8")) > 74:
            parts.append(current)
            current = " "
        current += character
    return "\r\n".join(parts + [current])


def event_lines(game):
    away, home = game.get("awayTeamName", ""), game.get("homeTeamName", "")
    stadium = game.get("stadium") or ""
    round_name = ROUNDS.get(game.get("roundCode"), "")
    finished = game.get("statusCode") == "RESULT"

    match = f"{away} {game['awayTeamScore']}:{game['homeTeamScore']} {home}" if finished else f"{away}-{home}"
    title = f"{match} ({stadium})" if stadium else match
    if round_name:
        title = f"[{round_name}] {title}"
    if game.get("cancel"):
        title = f"[취소] {title}"

    start = datetime.fromisoformat(game["gameDateTime"]).replace(tzinfo=KST)
    if game.get("timeTbd"):
        next_day = start.date() + timedelta(days=1)
        times = [f"DTSTART;VALUE=DATE:{start:%Y%m%d}", f"DTEND;VALUE=DATE:{next_day:%Y%m%d}"]
    else:
        start = start.astimezone(timezone.utc)
        end = start + timedelta(hours=GAME_HOURS)
        times = [f"DTSTART:{start:%Y%m%dT%H%M%SZ}", f"DTEND:{end:%Y%m%dT%H%M%SZ}"]

    return [
        "BEGIN:VEVENT",
        f"UID:{game['gameId']}@kbo-calendar",
        # 내용이 같으면 파일도 같도록 만든 시각 대신 고정값을 쓴다.
        f"DTSTAMP:{game['gameDate'].replace('-', '')}T000000Z",
        *times,
        f"SUMMARY:{escape(title)}",
        f"LOCATION:{escape(stadium)}",
        f"URL:https://m.sports.naver.com/game/{game['gameId']}",
        "TRANSP:TRANSPARENT",
        "END:VEVENT",
    ]


def build_calendar(name, games):
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//kbo-live-score-overlay//KBO Calendar//KO",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{name}",
        "X-WR-TIMEZONE:Asia/Seoul",
        "REFRESH-INTERVAL;VALUE=DURATION:PT6H",
        "X-PUBLISHED-TTL:PT6H",
    ]
    for game in games:
        lines += event_lines(game)
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(line) for line in lines) + "\r\n"


def write_if_changed(path, content):
    data = content.encode("utf-8")
    if os.path.exists(path):
        with open(path, "rb") as file:
            if file.read() == data:
                return False
    temporary = path + ".tmp"
    with open(temporary, "wb") as file:
        file.write(data)
    os.replace(temporary, path)
    return True


def main():
    if len(sys.argv) != 2:
        sys.exit("사용법: python3 build_calendar.py 출력폴더")

    output = sys.argv[1]
    games = fetch_games(datetime.now(KST).date())
    if not games:
        sys.exit("경기가 하나도 없어 기존 파일을 유지합니다.")

    os.makedirs(output, exist_ok=True)
    changed = write_if_changed(os.path.join(output, "all.ics"), build_calendar("KBO 전체", games))
    for code, (name, filename) in TEAMS.items():
        team_games = [game for game in games if code in (game.get("awayTeamCode"), game.get("homeTeamCode"))]
        path = os.path.join(output, f"{filename}.ics")
        changed |= write_if_changed(path, build_calendar(f"KBO {name}", team_games))
    print(f"{len(games)}경기, {'변경됨' if changed else '변경 없음'}")


if __name__ == "__main__":
    main()
