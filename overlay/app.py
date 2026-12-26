import sys
import os
import json
import tempfile
import threading
import traceback
import webbrowser
from datetime import date, datetime, timedelta, timezone


import requests

from PyQt5.QtCore import (
    Qt,
    QThread,
    pyqtSignal,
    QTimer,
    QObject,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QEasingCurve,
    QVariantAnimation,
)
from PyQt5.QtGui import QColor, QCursor, QFont, QIcon, QPainter, QPen, QPolygonF
from PyQt5.QtWidgets import (
    QApplication,
    QWidget,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QHBoxLayout,
    QDialog,
    QComboBox,
    QCheckBox,
    QListWidget,
    QListWidgetItem,
    QSystemTrayIcon,
    QMenu,
    QAction,
    QTableWidget,
    QTableWidgetItem,
    QAbstractItemView,
    QHeaderView,
)


# ============================================================
# 기본 설정
# ============================================================

APP_NAME = "KBO 실시간 스코어"
LIVE_INTERVAL = 10
BEFORE_INTERVAL = 60
FINISHED_INTERVAL = 600
COMPACT_SIZE = (300, 40)
EXPANDED_SIZE = (420, 184)
EXPANDED_LIVE_SIZE = (420, 216)  # 주자와 볼카운트가 있을 때
REQUEST_TIMEOUT = (3, 5)  # (연결, 응답) 초
KST = timezone(timedelta(hours=9))

KBO_TEAM_NAMES = {
    "HH": "한화",
    "HT": "KIA",
    "LG": "LG",
    "LT": "롯데",
    "NC": "NC",
    "OB": "두산",
    "SK": "SSG",
    "SS": "삼성",
    "WO": "키움",
    "KT": "KT",
}

# 검은 배경에서 구분되도록 밝기를 조정한 구단 색상
TEAM_COLORS = {
    "HH": "#FF6A13",
    "HT": "#F0283C",
    "LG": "#E0246A",
    "LT": "#6CB4EE",
    "NC": "#4F86D9",
    "OB": "#7C83E0",
    "SK": "#E8384F",
    "SS": "#3D8BF2",
    "WO": "#C2286A",
    "KT": "#D0D0D0",
}

UPCOMING_DAYS = 14
SEARCH_MONTHS = 6  # 비시즌에 다음 경기를 찾아볼 개월 수
RETRY_SECONDS = 15
SCHEDULE_CHECK_SECONDS = 3600  # 예정 경기를 보여주는 동안 일정 변경을 확인하는 간격

# 포스트시즌 경기 ID는 연도 대신 시리즈 번호로 시작한다. (예: 77771103SSKT02026)
POSTSEASON_ID_PREFIXES = {
    "4444": "와일드카드",
    "3333": "준플레이오프",
    "5555": "플레이오프",
    "7777": "한국시리즈",
}
POSTSEASON_ROUND_CODES = {
    "kbo_ps_wd": "와일드카드",
    "kbo_ps_sp": "준플레이오프",
    "kbo_ps_po": "플레이오프",
    "kbo_ps_ks": "한국시리즈",
}


def postseason_name(game):
    """포스트시즌 시리즈 이름을 반환한다. 포스트시즌이 아니면 빈 문자열이다."""
    return (
        POSTSEASON_ROUND_CODES.get(game.get("roundCode"))
        or POSTSEASON_ID_PREFIXES.get(str(game.get("gameId") or "")[:4], "")
    )


def game_type_name(game):
    if game.get("roundCode") == "kbo_e":
        return "시범경기"
    return postseason_name(game) or "정규시즌"


def is_kbo_game(game):
    return game.get("categoryId") == "kbo" or bool(postseason_name(game))


def app_base_dir():
    """일반 실행 시 py 파일 옆, exe 실행 시 exe 옆 경로를 반환한다."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def now_kst():
    """API의 경기 시각과 비교할 수 있도록 PC 시간대와 무관한 한국 시각을 반환한다."""
    return datetime.now(KST).replace(tzinfo=None)


def user_config_dir():
    if sys.platform == "win32":
        root = os.environ.get("APPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        root = os.path.expanduser("~/Library/Application Support")
    else:
        root = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(root, "KBOLiveScoreOverlay")


def find_config_dir():
    """
    실행 파일 옆 config 폴더를 우선 사용한다.
    쓸 수 없는 위치이거나 macOS .app 내부라면 사용자 설정 폴더를 사용한다.
    """
    portable_dir = os.path.join(BASE_DIR, "config")
    if getattr(sys, "frozen", False) and sys.platform == "darwin":
        return user_config_dir()

    try:
        os.makedirs(portable_dir, exist_ok=True)
        with tempfile.TemporaryFile(dir=portable_dir):
            pass
        return portable_dir
    except OSError:
        return user_config_dir()


BASE_DIR = app_base_dir()
CONFIG_DIR = find_config_dir()
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")


def resource_path(name):
    """PyInstaller onefile 내부 리소스와 일반 파일 실행을 함께 지원한다."""
    base = getattr(sys, "_MEIPASS", BASE_DIR)
    return os.path.join(base, name)


def load_config():
    default = {
        "favorite_team_code": None,
        "island_x": None,
        "island_y": None,
        "score_alert": True,
        "auto_switch": True,
    }
    if not os.path.exists(CONFIG_FILE):
        return default

    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as file:
            saved = json.load(file)
        default.update(saved)
    except Exception:
        print("[설정 읽기 실패]")
        print(traceback.format_exc())

    return default


def save_config(config):
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(CONFIG_FILE, "w", encoding="utf-8") as file:
            json.dump(config, file, ensure_ascii=False, indent=2)
    except Exception:
        print("[설정 저장 실패]")
        print(traceback.format_exc())


# ============================================================
# 네이버 스포츠 API
# ============================================================

class NaverSportsClient:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/125.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
            "Referer": "https://m.sports.naver.com/kbaseball/schedule/index",
            "Origin": "https://m.sports.naver.com",
        })

    def get_json(self, url, params=None):
        response = self.session.get(url, params=params, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        return response.json()

    def get_games_by_date(self, date_text, to_date_text=None):
        url = "https://api-gw.sports.naver.com/schedule/games"
        params = {
            "fields": "basic,schedule,baseball,manualRelayUrl",
            "upperCategoryId": "kbaseball",
            "fromDate": date_text,
            "toDate": to_date_text or date_text,
            "size": 500,
        }
        data = self.get_json(url, params=params)
        games = data.get("result", {}).get("games", [])
        return [game for game in games if is_kbo_game(game)]

    def get_next_games(self, today):
        """내일부터 UPCOMING_DAYS일 안에서 가장 가까운 경기일의 경기를 반환한다."""
        games = self.get_games_by_date(
            (today + timedelta(days=1)).strftime("%Y-%m-%d"),
            (today + timedelta(days=UPCOMING_DAYS)).strftime("%Y-%m-%d"),
        )
        next_date = min((game.get("gameDate") or "9999" for game in games), default=None)
        return [game for game in games if game.get("gameDate") == next_date]

    def get_selectable_games(self):
        """어제와 오늘 경기. 오늘 경기가 없으면 다음 경기일의 경기도 포함한다."""
        today = now_kst().date()
        games = []

        for target_date in [today - timedelta(days=1), today]:
            date_text = target_date.strftime("%Y-%m-%d")
            try:
                day_games = self.get_games_by_date(date_text)
            except Exception:
                print(f"[일정 조회 실패] {date_text}")
                print(traceback.format_exc())
                if target_date == today:
                    # 네트워크 오류를 "경기 없음"으로 잘못 표시하지 않는다.
                    raise
                continue

            games.extend(day_games)

            if target_date == today and not day_games:
                # 포스트시즌 이동일이나 시리즈 사이에도 다음 경기를 고를 수 있게 한다.
                try:
                    games.extend(self.get_next_games(today))
                except Exception:
                    print("[다음 경기 조회 실패]")
                    print(traceback.format_exc())

        if not games:
            # 비시즌에는 가장 가까운 경기일의 경기를 보여준다.
            upcoming = self.find_upcoming_game(None)
            if upcoming:
                games = self.get_games_by_date(upcoming.get("gameDate"))

        games.sort(key=lambda item: item.get("gameDateTime", ""))
        return games

    def find_team_game(self, team_code):
        """
        오늘 경기 우선, 없으면 어제 경기에서 저장 구단 경기를 찾는다.
        더블헤더는 끝나지 않은 첫 경기, 모두 끝났으면 마지막 경기를 고른다.
        """
        today = now_kst().date()

        for target_date in [today, today - timedelta(days=1)]:
            games = self.get_games_by_date(target_date.strftime("%Y-%m-%d"))
            matches = [game for game in games if game_has_team(game, team_code)]
            if matches:
                return self.pick_active_game(matches)

        return None

    @staticmethod
    def pick_active_game(games):
        games = sorted(games, key=lambda item: item.get("gameDateTime", ""))
        for game in games:
            if get_game_state(game)[0] not in ["RESULT", "CANCEL"]:
                return game
        return games[-1]

    def find_start_game(self, team_code):
        """
        앱을 켰을 때 보여줄 경기를 찾는다.
        응원 구단의 오늘/어제 경기, 오늘의 다른 경기, 다음 예정 경기 순서이다.
        """
        today = now_kst().date()
        if team_code:
            game = self.find_team_game(team_code)
            if game:
                return game

        today_games = self.get_games_by_date(today.strftime("%Y-%m-%d"))
        if today_games:
            return self.pick_active_game(today_games)
        return self.find_upcoming_game(team_code)

    def find_upcoming_game(self, team_code):
        """비시즌에도 다음 경기를 찾는다. 응원 구단이 있으면 그 구단 경기를 우선한다."""
        now = now_kst()
        today = now.strftime("%Y-%m-%d")
        for offset in range(SEARCH_MONTHS + 1):
            index = now.year * 12 + now.month - 1 + offset
            games = [
                game for game in self.get_month_games(index // 12, index % 12 + 1)
                if game.get("gameDate", "") > today and get_game_state(game)[0] == "BEFORE"
            ]
            team_games = [game for game in games if team_code and game_has_team(game, team_code)]
            if team_games or games:
                return (team_games or games)[0]
        return None

    def get_month_games(self, year, month):
        first = date(year, month, 1)
        last = (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        games = self.get_games_by_date(first.isoformat(), last.isoformat())
        return sorted(games, key=lambda item: item.get("gameDateTime", ""))

    def find_next_team_game(self, team_code, current_game):
        """
        끝난 경기 다음에 보여줄 응원 구단의 오늘 경기 ID를 찾는다. 없으면 None이다.
        더블헤더 2차전은 1차전 결과를 볼 수 있도록 시작 30분 전부터 넘어간다.
        """
        now = now_kst()
        today = now.strftime("%Y-%m-%d")
        for game in sorted(
            self.get_games_by_date(today),
            key=lambda item: item.get("gameDateTime", ""),
        ):
            if (
                game.get("gameId") == current_game.get("gameId")
                or not game_has_team(game, team_code)
                or get_game_state(game)[0] in ["RESULT", "CANCEL"]
            ):
                continue

            start_time = parse_game_datetime(game.get("gameDateTime", ""))
            if (
                current_game.get("gameDate") != today
                or not start_time
                or start_time - now <= timedelta(minutes=30)
            ):
                return game.get("gameId")
        return None

    def get_game_detail(self, game_id):
        """경기 정보에 문자중계(볼카운트, 주자, 타자)를 relay 키로 붙여 반환한다."""
        url = f"https://api-gw.sports.naver.com/schedule/games/{game_id}"
        try:
            result = self.get_json(f"{url}/game-polling").get("result") or {}
            game = result.get("game")
            if game:
                game["relay"] = result.get("textRelayData")
                return game
        except (requests.RequestException, ValueError):
            print("[문자중계 조회 실패] 기본 경기 정보로 대체")
            print(traceback.format_exc())

        return (self.get_json(url).get("result") or {}).get("game") or {}


# ============================================================
# 경기 데이터 표시 및 상태 보정
# ============================================================

def parse_game_datetime(value):
    if not value:
        return None

    candidates = [
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%dT%H:%M:%S.%f",
    ]

    for pattern in candidates:
        try:
            return datetime.strptime(value, pattern)
        except ValueError:
            continue

    return None


def get_game_state(game):
    """
    취소와 종료를 우선 처리한다.
    예정 시작 시각 전에는 API에 이닝값이 있어도 경기전으로 보정한다.
    """
    if game.get("cancel", False):
        return "CANCEL", game.get("statusInfo") or game.get("info") or "경기취소"

    if game.get("suspended", False):
        return "SUSPENDED", game.get("statusInfo") or game.get("info") or "서스펜디드"

    status_code = game.get("statusCode", "")
    status_info = game.get("statusInfo", "")
    current_inning = game.get("currentInning", "")

    if status_code == "RESULT":
        return "RESULT", "경기종료"

    start_time = parse_game_datetime(game.get("gameDateTime", ""))
    if start_time and now_kst() < start_time:
        return "BEFORE", status_info if status_info and status_info != current_inning else "경기전"

    if status_code == "BEFORE":
        return "BEFORE", status_info or "경기전"

    return "LIVE", current_inning or status_info or "경기중"


def format_date(value):
    return value.split("T")[0] if value and "T" in value else ""


def format_short_date(value):
    try:
        day = datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return value
    return f"{day.month}/{day.day} ({'월화수목금토일'[day.weekday()]})"


def format_time(value):
    return value.split("T")[1][:5] if value and "T" in value else ""


def day_label(game):
    game_date = game.get("gameDate", "")
    today = now_kst().date().strftime("%Y-%m-%d")
    yesterday = (now_kst().date() - timedelta(days=1)).strftime("%Y-%m-%d")

    if game_date == today:
        return "오늘"
    if game_date == yesterday:
        return "어제"
    return "예정" if game_date > today else ""


def game_has_team(game, team_code):
    return team_code in [game.get("homeTeamCode"), game.get("awayTeamCode")]


def format_match_item(game):
    state_code, state_text = get_game_state(game)
    away, home = game.get("awayTeamName", ""), game.get("homeTeamName", "")
    if state_code in ["RESULT", "LIVE", "SUSPENDED"]:
        match = f"{away} {to_int(game.get('awayTeamScore'))} : {to_int(game.get('homeTeamScore'))} {home}"
    else:
        match = f"{away} vs {home}"

    status = {"RESULT": "종료", "CANCEL": "취소", "BEFORE": ""}.get(state_code, state_text)
    parts = [
        f"{day_label(game)} {format_short_date(game.get('gameDate', ''))} {format_time(game.get('gameDateTime', ''))}",
        match,
        game.get("stadium"),
        postseason_name(game),
        status,
    ]
    return "   ".join(part for part in parts if part)


def to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def read_situation(game):
    """문자중계에서 볼카운트, 아웃, 주자, 타자, 투수를 읽는다. 정보가 없으면 None이다."""
    relay = game.get("relay") or {}
    state = relay.get("currentGameState")
    if not state:
        return None

    names = {}
    for side in ["homeEntry", "awayEntry", "homeLineup", "awayLineup"]:
        for players in (relay.get(side) or {}).values():
            for player in players or []:
                names[str(player.get("pcode"))] = player.get("name")

    changing = to_int(state.get("out")) >= 3
    return {
        "changing": changing,
        "ball": 0 if changing else min(to_int(state.get("ball")), 3),
        "strike": 0 if changing else min(to_int(state.get("strike")), 2),
        "out": 0 if changing else to_int(state.get("out")),
        # base 값은 0이면 빈 루, 아니면 그 루에 있는 주자의 타순이다.
        "bases": [
            not changing and to_int(state.get(f"base{base}")) > 0
            for base in (1, 2, 3)
        ],
        "batter": names.get(str(state.get("batter"))) or "-",
        "pitcher": names.get(str(state.get("pitcher"))) or "-",
    }


def format_score_alert(previous, game):
    """직전 점수보다 늘었으면 알림 문구를, 아니면 None을 반환한다."""
    away_score = to_int(game.get("awayTeamScore"))
    home_score = to_int(game.get("homeTeamScore"))
    scorers = []
    if away_score > previous[0]:
        scorers.append(f"{game.get('awayTeamName', '')} +{away_score - previous[0]}")
    if home_score > previous[1]:
        scorers.append(f"{game.get('homeTeamName', '')} +{home_score - previous[1]}")
    if not scorers:
        return None
    return (
        f"득점! {', '.join(scorers)}\n"
        f"{game.get('awayTeamName', '')} {away_score} : {home_score} {game.get('homeTeamName', '')}"
        f" | {game.get('currentInning') or ''}"
    )


def days_left_text(game):
    start_time = parse_game_datetime(game.get("gameDateTime", ""))
    days = (start_time.date() - now_kst().date()).days if start_time else 0
    return f"D-{days}" if days > 0 else ""


def build_view(game):
    """경기 정보를 아일랜드에 그릴 값으로 바꾼다."""
    state_code, state_text = get_game_state(game)
    game_datetime = game.get("gameDateTime", "")
    start_text = "시간 미정" if game.get("timeTbd") else format_time(game_datetime)
    is_today = game.get("gameDate") == now_kst().strftime("%Y-%m-%d")
    day_text = "" if is_today else format_short_date(game.get("gameDate", "")).split(" ")[0]
    situation = read_situation(game) if state_code == "LIVE" else None

    center = {
        "BEFORE": f"{day_text} {start_text}".strip(),
        "RESULT": "종료",
        "CANCEL": "취소",
        "SUSPENDED": "중단",
    }.get(state_code, state_text)

    if situation:
        detail = f"타자 {situation['batter']}   투수 {situation['pitcher']}"
    elif state_code == "BEFORE":
        detail = f"선발 {game.get('awayStarterName') or '미정'} : {game.get('homeStarterName') or '미정'}"
    elif state_code == "RESULT":
        detail = f"승 {game.get('winPitcherName') or '-'}   패 {game.get('losePitcherName') or '-'}"
    elif state_code == "LIVE":
        detail = (
            f"투수 {game.get('awayCurrentPitcherName') or '-'}"
            f" : {game.get('homeCurrentPitcherName') or '-'}"
        )
    else:
        detail = state_text

    info = [
        postseason_name(game),
        game.get("stadium"),
        day_text if state_code != "BEFORE" else days_left_text(game),
        start_text if state_code != "BEFORE" else "",
        game.get("broadChannel"),
    ]
    return {
        "state": state_code,
        "away": game.get("awayTeamName", ""),
        "home": game.get("homeTeamName", ""),
        "away_color": TEAM_COLORS.get(game.get("awayTeamCode"), "#8E8E93"),
        "home_color": TEAM_COLORS.get(game.get("homeTeamCode"), "#8E8E93"),
        "away_score": to_int(game.get("awayTeamScore")),
        "home_score": to_int(game.get("homeTeamScore")),
        "show_score": state_code in ["LIVE", "RESULT", "SUSPENDED"],
        "center": center,
        "info": "  ·  ".join(part for part in info if part),
        "situation": situation,
        "detail": detail,
        "sync": now_kst().strftime("%H:%M"),
    }


# ============================================================
# 전체 일정 창
# ============================================================

def island_font(size, weight=QFont.DemiBold):
    font = QFont()
    font.setFamilies([
        "Pretendard",
        "Apple SD Gothic Neo",
        "Malgun Gothic",
        "Noto Sans CJK KR",
        "Noto Sans KR",
    ])
    font.setPixelSize(size)
    font.setWeight(weight)
    return font


DIALOG_STYLE = """
    QLabel { color: #EBEBF0; background: transparent; }
    QLabel#hint { color: #98989F; }
    QPushButton {
        color: #EBEBF0;
        background-color: #1F1F21;
        border: 0;
        border-radius: 16px;
        padding: 0 16px;
        min-height: 32px;
    }
    QPushButton:hover { background-color: #3A3A3C; }
    QPushButton:pressed { background-color: #545456; }
    QPushButton#primary { color: #000000; background-color: #30D158; }
    QPushButton#primary:hover { background-color: #4ADE70; }
    QPushButton#close { min-height: 28px; max-height: 28px; border-radius: 14px; padding: 0; }
    QComboBox {
        color: #EBEBF0;
        background-color: #1F1F21;
        border: 0;
        border-radius: 16px;
        padding: 0 30px 0 14px;
        min-height: 32px;
    }
    QComboBox:hover { background-color: #3A3A3C; }
    QComboBox::drop-down { border: 0; width: 26px; }
    QComboBox::down-arrow { image: none; }
    QComboBox QAbstractItemView {
        color: #EBEBF0;
        background-color: #1F1F21;
        border: 1px solid #3A3A3C;
        selection-color: #FFFFFF;
        selection-background-color: #3A3A3C;
        outline: 0;
    }
    QCheckBox { color: #D1D1D6; background: transparent; spacing: 8px; }
    QCheckBox::indicator { width: 16px; height: 16px; border-radius: 8px; background-color: #3A3A3C; }
    QCheckBox::indicator:checked { background-color: #30D158; }
    QListWidget, QTableWidget {
        color: #EBEBF0;
        background-color: #111112;
        border: 0;
        border-radius: 18px;
        padding: 6px;
        outline: 0;
        gridline-color: transparent;
    }
    QListWidget::item { min-height: 38px; padding: 0 12px; border-radius: 12px; }
    QListWidget::item:hover { background-color: #1F1F21; }
    QListWidget::item:selected { color: #FFFFFF; background-color: #2C2C2E; }
    QTableWidget::item { border-bottom: 1px solid #1F1F21; }
    QTableWidget::item:selected { color: #FFFFFF; background-color: #2C2C2E; }
    QHeaderView, QHeaderView::section {
        color: #98989F;
        background-color: #111112;
        border: 0;
        min-height: 28px;
    }
    QScrollBar:vertical { background: transparent; width: 8px; margin: 6px 0; }
    QScrollBar::handle:vertical { background: #48484A; border-radius: 4px; min-height: 30px; }
    QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
    QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
"""


class IslandComboBox(QComboBox):
    """스타일시트로 사라지는 펼침 화살표를 직접 그리는 콤보박스."""

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor("#98989F"), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        x, y = self.width() - 18, self.height() / 2
        painter.drawPolyline(QPolygonF([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)]))


class IslandDialog(QDialog):
    """아일랜드와 같은 검고 둥근 창. 빈 곳을 끌어 옮길 수 있다."""

    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.drag_offset = None
        self.setWindowTitle(title)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFont(island_font(13))
        self.setStyleSheet(DIALOG_STYLE)

        self.content = QVBoxLayout(self)
        self.content.setContentsMargins(24, 18, 24, 22)
        self.content.setSpacing(14)

        header = QHBoxLayout()
        title_label = QLabel(title)
        title_label.setFont(island_font(18, QFont.Bold))
        close_button = QPushButton("✕")
        close_button.setObjectName("close")
        close_button.setFixedWidth(28)
        close_button.setAutoDefault(False)
        close_button.clicked.connect(self.reject)
        header.addWidget(title_label)
        header.addStretch(1)
        header.addWidget(close_button)
        self.content.addLayout(header)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor(255, 255, 255, 40), 1))
        painter.setBrush(QColor(0, 0, 0))
        painter.drawRoundedRect(QRectF(1, 1, self.width() - 2, self.height() - 2), 30, 30)

    def showEvent(self, event):
        super().showEvent(event)
        # 부모인 작은 아일랜드가 아니라 화면을 기준으로 가운데에 놓는다.
        parent = self.parentWidget()
        point = parent.geometry().center() if parent else QCursor.pos()
        screen = QApplication.screenAt(point) or QApplication.primaryScreen()
        self.move(screen.availableGeometry().center() - self.rect().center())

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag_offset = event.globalPos() - self.pos()

    def mouseMoveEvent(self, event):
        if self.drag_offset is not None:
            self.move(event.globalPos() - self.drag_offset)

    def mouseReleaseEvent(self, event):
        self.drag_offset = None


class MonthLoader(QThread):
    """화면이 멈추지 않도록 한 달 일정을 별도 스레드에서 조회한다."""
    loaded = pyqtSignal(object, object)  # (연, 월), 경기 목록 또는 None
    active = set()

    def __init__(self, year, month):
        super().__init__()
        self.year_month = (year, month)
        # 창을 먼저 닫아도 실행 중인 스레드 객체가 삭제되지 않게 붙잡아 둔다.
        MonthLoader.active.add(self)
        self.finished.connect(lambda: MonthLoader.active.discard(self))

    def run(self):
        try:
            games = NaverSportsClient().get_month_games(*self.year_month)
        except Exception:
            print("[월간 일정 조회 실패]")
            print(traceback.format_exc())
            games = None
        self.loaded.emit(self.year_month, games)


class ScheduleDialog(IslandDialog):
    COLUMNS = ["날짜", "시간", "원정", "점수", "홈", "구장", "상태", "구분"]

    def __init__(self, favorite_team_code=None, parent=None):
        super().__init__("전체 일정", parent)
        self.selected_game_id = None
        self.months = {}
        self.rows = []
        today = now_kst().date()
        self.year_month = (today.year, today.month)

        self.resize(860, 600)
        layout = self.content

        controls = QHBoxLayout()
        self.previous_button = QPushButton("이전 달")
        self.month_label = QLabel()
        self.month_label.setAlignment(Qt.AlignCenter)
        self.month_label.setMinimumWidth(130)
        self.month_label.setFont(island_font(15, QFont.Bold))
        self.next_button = QPushButton("다음 달")
        self.today_button = QPushButton("이번 달")
        self.team_combo = IslandComboBox()
        self.team_combo.addItem("전체 구단", None)
        for code, name in KBO_TEAM_NAMES.items():
            self.team_combo.addItem(name, code)
        self.team_combo.setCurrentIndex(max(self.team_combo.findData(favorite_team_code), 0))
        self.refresh_button = QPushButton("새로고침")
        for widget in [self.previous_button, self.month_label, self.next_button, self.today_button]:
            controls.addWidget(widget)
        controls.addStretch(1)
        controls.addWidget(self.team_combo)
        controls.addWidget(self.refresh_button)
        layout.addLayout(controls)

        self.table = QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.setShowGrid(False)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.horizontalHeader().setHighlightSections(False)
        self.table.horizontalHeader().setFont(island_font(12))
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.table, 1)

        bottom = QHBoxLayout()
        self.status_label = QLabel()
        self.status_label.setObjectName("hint")
        self.show_button = QPushButton("이 경기 보기")
        self.show_button.setObjectName("primary")
        bottom.addWidget(self.status_label, 1)
        bottom.addWidget(self.show_button)
        layout.addLayout(bottom)

        self.previous_button.clicked.connect(lambda: self.move_month(-1))
        self.next_button.clicked.connect(lambda: self.move_month(1))
        self.today_button.clicked.connect(self.show_current_month)
        self.refresh_button.clicked.connect(self.refresh_month)
        self.team_combo.currentIndexChanged.connect(lambda: self.fill_table())
        self.table.itemDoubleClicked.connect(lambda: self.accept_selected_game())
        self.show_button.clicked.connect(self.accept_selected_game)
        # Enter가 월 이동 버튼을 누르지 않게 한다.
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)

        self.show_month()

    def move_month(self, offset):
        year, month = self.year_month
        index = year * 12 + month - 1 + offset
        self.year_month = (index // 12, index % 12 + 1)
        self.show_month()

    def show_current_month(self):
        today = now_kst().date()
        self.year_month = (today.year, today.month)
        self.show_month()

    def refresh_month(self):
        self.months.pop(self.year_month, None)
        self.show_month()

    def show_month(self):
        self.month_label.setText(f"{self.year_month[0]}년 {self.year_month[1]}월")
        if self.year_month in self.months:
            self.fill_table()
            return

        self.rows = []
        self.table.setRowCount(0)
        self.status_label.setText("일정을 불러오는 중...")
        loader = MonthLoader(*self.year_month)
        loader.loaded.connect(self.receive_month)
        loader.start()

    def receive_month(self, year_month, games):
        if games is not None:
            self.months[year_month] = games
        if year_month != self.year_month:
            return
        if games is None:
            self.status_label.setText("일정을 불러오지 못했습니다. 새로고침을 눌러 주세요.")
            return
        self.fill_table()

    def fill_table(self):
        if self.year_month not in self.months:
            return

        team_code = self.team_combo.currentData()
        self.rows = [
            game for game in self.months[self.year_month]
            if not team_code or game_has_team(game, team_code)
        ]
        today = now_kst().strftime("%Y-%m-%d")
        scroll_row = None
        self.table.setRowCount(len(self.rows))

        for row, game in enumerate(self.rows):
            game_date = game.get("gameDate", "")
            state_code, state_text = get_game_state(game)
            has_score = state_code in ["RESULT", "LIVE", "SUSPENDED"]
            values = [
                format_short_date(game_date),
                "미정" if game.get("timeTbd") else format_time(game.get("gameDateTime", "")),
                game.get("awayTeamName", ""),
                f"{game.get('awayTeamScore', 0)} : {game.get('homeTeamScore', 0)}" if has_score else "vs",
                game.get("homeTeamName", ""),
                game.get("stadium", ""),
                state_text,
                game_type_name(game),
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value or ""))
                item.setTextAlignment(Qt.AlignCenter)
                if game_date == today:
                    item.setForeground(QColor("#30D158"))
                elif state_code in ["RESULT", "CANCEL"]:
                    item.setForeground(QColor("#98989F"))
                self.table.setItem(row, column, item)
            if scroll_row is None and game_date >= today:
                scroll_row = row

        self.status_label.setText(f"{len(self.rows)}경기" if self.rows else "이 달에는 경기가 없습니다.")
        if scroll_row is not None:
            self.table.scrollToItem(self.table.item(scroll_row, 0), QAbstractItemView.PositionAtTop)

    def accept_selected_game(self):
        row = self.table.currentRow()
        if not 0 <= row < len(self.rows):
            self.status_label.setText("표에서 경기를 먼저 선택해 주세요.")
            return
        self.selected_game_id = self.rows[row].get("gameId")
        self.accept()


# ============================================================
# 경기 선택 창
# ============================================================

class MatchLoader(QThread):
    loaded = pyqtSignal(object)  # 경기 목록 또는 None
    active = set()

    def __init__(self):
        super().__init__()
        MatchLoader.active.add(self)
        self.finished.connect(lambda: MatchLoader.active.discard(self))

    def run(self):
        try:
            games = NaverSportsClient().get_selectable_games()
        except Exception:
            print("[경기 목록 조회 실패]")
            print(traceback.format_exc())
            games = None
        self.loaded.emit(games)


class MatchSelectorDialog(IslandDialog):
    def __init__(self, favorite_team_code=None, parent=None):
        super().__init__("경기 선택", parent)
        self.favorite_team_code = favorite_team_code
        self.match_list = []
        self.selected_game_id = None
        self.selected_default_team_code = None
        self.save_default_team = False
        self.resize(620, 420)

        self.match_view = QListWidget()
        self.match_view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.content.addWidget(self.match_view, 1)

        self.status_label = QLabel()
        self.status_label.setObjectName("hint")
        self.content.addWidget(self.status_label)

        options = QHBoxLayout()
        self.save_check = QCheckBox("응원 구단으로 저장하고 켤 때마다 자동 표시")
        self.team_combo = IslandComboBox()
        self.team_combo.setMinimumWidth(110)
        for code, name in KBO_TEAM_NAMES.items():
            self.team_combo.addItem(name, code)
        options.addWidget(self.team_combo)
        options.addWidget(self.save_check)
        options.addStretch(1)
        self.content.addLayout(options)

        buttons = QHBoxLayout()
        self.refresh_button = QPushButton("새로고침")
        self.schedule_button = QPushButton("전체 일정")
        self.start_button = QPushButton("이 경기 보기")
        self.start_button.setObjectName("primary")
        buttons.addWidget(self.refresh_button)
        buttons.addWidget(self.schedule_button)
        buttons.addStretch(1)
        buttons.addWidget(self.start_button)
        self.content.addLayout(buttons)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)

        self.refresh_button.clicked.connect(self.load_matches)
        self.schedule_button.clicked.connect(self.open_schedule)
        self.start_button.clicked.connect(self.accept_selected_match)
        self.match_view.itemDoubleClicked.connect(lambda: self.accept_selected_match())
        self.match_view.currentRowChanged.connect(self.select_relevant_team)
        # 구단을 직접 고르면 저장하려는 뜻이므로 체크까지 해 준다.
        self.team_combo.activated.connect(lambda: self.save_check.setChecked(True))

        if favorite_team_code:
            self.team_combo.setCurrentIndex(max(self.team_combo.findData(favorite_team_code), 0))
        self.load_matches()

    def load_matches(self):
        self.match_list = []
        self.match_view.clear()
        self.status_label.setText("경기 목록을 불러오는 중...")
        self.refresh_button.setEnabled(False)
        loader = MatchLoader()
        loader.loaded.connect(self.receive_matches)
        loader.start()

    def receive_matches(self, games):
        self.refresh_button.setEnabled(True)
        if games is None:
            self.status_label.setText("목록을 불러오지 못했어요. 인터넷 연결을 확인하고 새로고침해 주세요.")
            return
        if not games:
            self.status_label.setText("가까운 날짜에 경기가 없어요. 전체 일정에서 고를 수 있어요.")
            return

        self.match_list = games
        for game in games:
            self.match_view.addItem(QListWidgetItem(format_match_item(game)))
        self.match_view.setCurrentRow(self.default_match_index())
        self.status_label.setText("더블클릭하면 바로 표시돼요.")

    def default_match_index(self):
        if not self.match_list:
            return 0

        today = now_kst().date().strftime("%Y-%m-%d")
        yesterday = (now_kst().date() - timedelta(days=1)).strftime("%Y-%m-%d")

        if self.favorite_team_code:
            for target_date in [today, yesterday]:
                for index, game in enumerate(self.match_list):
                    if game.get("gameDate") == target_date and game_has_team(game, self.favorite_team_code):
                        return index

        for index, game in enumerate(self.match_list):
            if game.get("gameDate", "") >= today:
                return index

        return 0

    def select_relevant_team(self, index):
        """저장된 구단이 없으면 고른 경기의 원정 구단을 미리 선택해 둔다."""
        if self.favorite_team_code or self.save_check.isChecked() or not 0 <= index < len(self.match_list):
            return
        team_index = self.team_combo.findData(self.match_list[index].get("awayTeamCode"))
        if team_index >= 0:
            self.team_combo.setCurrentIndex(team_index)

    def open_schedule(self):
        dialog = ScheduleDialog(self.favorite_team_code, parent=self)
        if dialog.exec_() == QDialog.Accepted:
            self.finish_selection(dialog.selected_game_id)

    def accept_selected_match(self):
        index = self.match_view.currentRow()
        if 0 <= index < len(self.match_list):
            self.finish_selection(self.match_list[index].get("gameId"))
        elif self.save_check.isChecked():
            # 경기가 없는 날에도 응원 구단만 저장할 수 있게 한다.
            self.finish_selection(None)
        else:
            self.status_label.setText("먼저 경기를 골라 주세요.")

    def finish_selection(self, game_id):
        self.selected_game_id = game_id
        self.save_default_team = self.save_check.isChecked()
        self.selected_default_team_code = self.team_combo.currentData()
        self.accept()


# ============================================================
# 스코어 갱신 스레드
# ============================================================

class StartGameFinder(QThread):
    """앱을 켰을 때 보여줄 경기를 화면을 막지 않고 찾는다."""
    found = pyqtSignal(object)  # 경기 정보, 없으면 None
    failed = pyqtSignal()

    def __init__(self, team_code, parent=None):
        super().__init__(parent)
        self.team_code = team_code

    def run(self):
        try:
            game = NaverSportsClient().find_start_game(self.team_code)
        except Exception:
            print("[시작 경기 조회 실패]")
            print(traceback.format_exc())
            self.failed.emit()
            return
        self.found.emit(game)


class ScoreFetcher(QThread):
    fetch_failed = pyqtSignal(str, str)  # 경기 ID, 안내 문구
    game_fetched = pyqtSignal(str, object)  # 경기 ID, 경기 정보
    next_game_found = pyqtSignal(str, str)  # 끝난 경기 ID, 다음 경기 ID

    def __init__(self, client, game_id, parent=None):
        super().__init__(parent)
        self.client = client
        self.game_id = game_id
        self.running = True
        self.wake_event = threading.Event()
        self.auto_switch_team = None  # 끝난 경기에서 자동으로 이어 볼 구단
        self.watch_state = None  # (경기 ID, 고른 날짜, 끝나기 전부터 봤는지)

    def run(self):
        while self.running:
            # 조회 도중 경기가 바뀌면 wake_event가 다시 켜져 대기 없이 재조회한다.
            self.wake_event.clear()
            game_id = self.game_id
            game = None
            if not game_id:
                self.wake_event.wait()
                continue

            try:
                game = self.client.get_game_detail(game_id)
                if game:
                    text = ""
                    interval = self.next_interval(game)
                else:
                    text = "경기 정보를 불러오지 못했어요"
                    interval = 10
            except Exception:
                print("[스코어 갱신 오류]")
                print(traceback.format_exc())
                game = None
                text = "연결이 불안정해요"
                interval = 10

            if not self.running:
                break

            if text:
                self.fetch_failed.emit(game_id, text)
            if game:
                self.game_fetched.emit(game_id, game)
                self.check_next_game(game_id, game)
            self.wake_event.wait(interval)

    def next_interval(self, game):
        """다음 조회까지의 초를 반환한다."""
        state_code, _ = get_game_state(game)
        if state_code == "LIVE":
            return LIVE_INTERVAL
        if state_code == "BEFORE":
            return self.before_interval(game)
        if state_code in ["RESULT", "CANCEL"]:
            return FINISHED_INTERVAL
        return BEFORE_INTERVAL

    def check_next_game(self, game_id, game):
        today = now_kst().date()
        finished = get_game_state(game)[0] in ["RESULT", "CANCEL"]
        if not self.watch_state or self.watch_state[0] != game_id:
            self.watch_state = (game_id, today, False)
        if not finished:
            self.watch_state = (game_id, self.watch_state[1], True)
            return

        # 지난 경기를 일부러 골라 보는 중이라면 그날은 다른 경기로 넘기지 않는다.
        _, selected_date, watched_live = self.watch_state
        team_code = self.auto_switch_team
        if (
            not team_code
            or not game_has_team(game, team_code)
            or not (watched_live or today > selected_date)
        ):
            return

        try:
            next_id = self.client.find_next_team_game(team_code, game)
        except Exception:
            print("[다음 경기 확인 실패]")
            print(traceback.format_exc())
            return
        if next_id:
            self.next_game_found.emit(game_id, next_id)

    def before_interval(self, game):
        start_time = parse_game_datetime(game.get("gameDateTime", ""))
        if not start_time:
            return BEFORE_INTERVAL

        seconds_left = (start_time - now_kst()).total_seconds()

        if seconds_left > 86400:
            return 3600
        if seconds_left > 1800:
            return 300
        if seconds_left > 600:
            return 120
        if seconds_left > 120:
            return 60
        if seconds_left > 0:
            return 15
        return 10

    def change_game(self, game_id):
        if game_id:
            self.game_id = game_id
            self.wake_event.set()

    def stop(self):
        self.running = False
        self.wake_event.set()
        # 진행 중인 요청이 제한 시간 안에 끝날 때까지 기다린다.
        self.wait((sum(REQUEST_TIMEOUT) + 2) * 1000)


# ============================================================
# 다이나믹 아일랜드형 오버레이
# ============================================================

class ScoreOverlay(QWidget):
    """평소에는 작은 알약, 마우스를 올리거나 득점하면 펼쳐지는 점수판."""
    change_game_requested = pyqtSignal()
    schedule_requested = pyqtSignal()
    reset_position_requested = pyqtSignal()
    hide_requested = pyqtSignal()
    quit_requested = pyqtSignal()

    WHITE = QColor("#FFFFFF")
    GRAY = QColor("#98989F")
    DIM = QColor("#3A3A3C")
    GREEN = QColor("#30D158")
    YELLOW = QColor("#FFD60A")
    RED = QColor("#FF453A")

    def __init__(self, game_id=None):
        super().__init__(None)
        self.game_id = None
        self.target_url = None
        self.view = None
        self.message = "연결 중"
        self.stale = False
        self.progress = 0.0
        self.expanded = False
        self.alert_side = None
        self.anchor = QPoint(0, 0)  # 아일랜드 윗변의 가운데
        self.press_global = None
        self.press_anchor = None
        self.dragging = False

        self.setWindowTitle(APP_NAME)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setCursor(Qt.PointingHandCursor)
        self.build_buttons()

        self.animation = QVariantAnimation(self)
        self.animation.valueChanged.connect(self.set_progress)
        self.collapse_timer = QTimer(self)
        self.collapse_timer.setSingleShot(True)
        self.collapse_timer.timeout.connect(self.collapse_if_idle)
        self.alert_timer = QTimer(self)
        self.alert_timer.setSingleShot(True)
        self.alert_timer.timeout.connect(self.end_alert)

        self.set_game_id(game_id)
        self.update_shape()

    def build_buttons(self):
        self.button_bar = QWidget(self)
        layout = QHBoxLayout(self.button_bar)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        for text, signal in [
            ("경기 변경", self.change_game_requested),
            ("일정", self.schedule_requested),
            ("위치", self.reset_position_requested),
            ("숨기기", self.hide_requested),
            ("종료", self.quit_requested),
        ]:
            button = QPushButton(text)
            button.setFont(island_font(12))
            button.setFixedHeight(28)
            button.setFocusPolicy(Qt.NoFocus)
            button.clicked.connect(signal.emit)
            layout.addWidget(button)
        self.button_bar.setStyleSheet("""
            QPushButton {
                color: #EBEBF0;
                background-color: #1F1F21;
                border: 0;
                border-radius: 14px;
                padding: 0 12px;
            }
            QPushButton:hover { background-color: #3A3A3C; }
            QPushButton:pressed { background-color: #545456; }
        """)
        self.button_bar.hide()

    # ---------- 데이터 ----------

    def set_game_id(self, game_id):
        if game_id != self.game_id:
            self.view = None
            self.message = "불러오는 중"
            self.end_alert()
        self.game_id = game_id
        self.target_url = (
            f"https://m.sports.naver.com/game/{game_id}"
            if game_id else None
        )
        self.update()

    def show_message(self, text):
        """아직 보여줄 경기가 없을 때의 안내."""
        self.message = text
        self.update()

    def peek(self, milliseconds=5000):
        """처음 켰을 때 잠시 펼쳐서 어떤 기능이 있는지 보여준다."""
        self.set_expanded(True)
        self.collapse_timer.start(milliseconds)

    def update_game(self, game_id, game):
        # 경기 변경 직전에 조회한 이전 경기의 결과는 무시한다.
        if game_id == self.game_id:
            self.view = build_view(game)
            self.stale = False
            self.update_shape()

    def show_failure(self, game_id, text):
        """마지막 점수가 있으면 그대로 두고 연결 문제만 표시한다."""
        if game_id == self.game_id:
            self.message = text
            self.stale = True
            self.update()

    def flash(self, side):
        """득점하면 잠시 펼쳐서 득점한 구단을 강조한다."""
        self.alert_side = side
        self.set_expanded(True)
        self.alert_timer.start(6000)
        self.update()

    def end_alert(self):
        self.alert_side = None
        if not self.collapse_timer.isActive():
            self.collapse_if_idle()
        self.update()

    # ---------- 크기와 위치 ----------

    def expanded_size(self):
        has_situation = self.view and self.view["situation"]
        return EXPANDED_LIVE_SIZE if has_situation else EXPANDED_SIZE

    def set_anchor(self, point):
        self.anchor = QPoint(point)
        self.update_shape()

    def set_expanded(self, expanded):
        if expanded == self.expanded:
            return
        self.expanded = expanded
        self.animation.stop()
        if expanded:
            curve = QEasingCurve(QEasingCurve.OutBack)
            curve.setOvershoot(1.1)
            self.animation.setDuration(420)
        else:
            curve = QEasingCurve(QEasingCurve.OutCubic)
            self.animation.setDuration(260)
        self.animation.setEasingCurve(curve)
        self.animation.setStartValue(self.progress)
        self.animation.setEndValue(1.0 if expanded else 0.0)
        self.animation.start()

    def set_progress(self, value):
        self.progress = float(value)
        self.update_shape()

    def update_shape(self):
        width, height = [
            round(small + (large - small) * self.progress)
            for small, large in zip(COMPACT_SIZE, self.expanded_size())
        ]
        rect = QRect(self.anchor.x() - width // 2, self.anchor.y(), width, height)

        # 화면 가장자리에서 펼쳐져도 밖으로 나가지 않게 한다.
        screen = QApplication.screenAt(self.anchor)
        if screen:
            area = screen.availableGeometry()
            rect.moveLeft(max(area.left(), min(rect.left(), area.right() + 1 - width)))
            rect.moveTop(max(area.top(), min(rect.top(), area.bottom() + 1 - height)))

        self.setGeometry(rect)
        self.button_bar.setVisible(self.progress > 0.85)
        self.button_bar.setGeometry(20, height - 44, width - 40, 28)
        self.update()

    def collapse_if_idle(self):
        if self.alert_side is None and not self.dragging and not self.geometry().contains(QCursor.pos()):
            self.set_expanded(False)

    def enterEvent(self, event):
        self.collapse_timer.stop()
        self.set_expanded(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.collapse_timer.start(350)
        super().leaveEvent(event)

    # ---------- 마우스 ----------

    def mousePressEvent(self, event):
        if event.button() in [Qt.LeftButton, Qt.RightButton]:
            self.press_global = event.globalPos()
            self.press_anchor = QPoint(self.anchor)
            self.dragging = False

    def mouseMoveEvent(self, event):
        if self.press_global is None:
            return
        delta = event.globalPos() - self.press_global
        if self.dragging or delta.manhattanLength() >= QApplication.startDragDistance():
            self.dragging = True
            self.set_anchor(self.press_anchor + delta)

    def mouseReleaseEvent(self, event):
        if self.press_global is None:
            return
        clicked = event.button() == Qt.LeftButton and not self.dragging
        self.press_global = None
        self.dragging = False
        self.collapse_timer.start(350)
        if clicked and self.target_url:
            webbrowser.open_new(self.target_url)

    # ---------- 그리기 ----------

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        width, height = self.width(), self.height()

        radius = min(height / 2, 36)
        border = QColor(255, 255, 255, 28)
        if self.view and self.alert_side:
            border = QColor(self.view[f"{self.alert_side}_color"])
        painter.setPen(QPen(border, 2 if self.alert_side else 1))
        painter.setBrush(QColor(0, 0, 0))
        painter.drawRoundedRect(QRectF(1, 1, width - 2, height - 2), radius - 1, radius - 1)

        compact_opacity = max(0.0, 1 - self.progress * 2.5)
        expanded_opacity = min(1.0, max(0.0, (self.progress - 0.5) * 2))

        if not self.view:
            # 펼쳤을 때는 버튼 위쪽 공간의 가운데에 안내를 놓는다.
            space = COMPACT_SIZE[1] + (height - 48 - COMPACT_SIZE[1]) * min(max(self.progress, 0), 1)
            self.draw_text(painter, QRectF(0, 0, width, space), self.message, 14, self.GRAY)
            return
        if compact_opacity > 0:
            painter.setOpacity(compact_opacity)
            self.paint_compact(painter, width)
        if expanded_opacity > 0:
            painter.setOpacity(expanded_opacity)
            self.paint_expanded(painter, width)

    def draw_text(self, painter, rect, text, size, color, align=Qt.AlignCenter, weight=QFont.DemiBold):
        painter.setFont(island_font(size, weight))
        painter.setPen(color)
        painter.drawText(rect, int(align | Qt.TextSingleLine), str(text))

    def draw_dot(self, painter, x, y, radius, color):
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(color))
        painter.drawEllipse(QPointF(x, y), radius, radius)

    def center_color(self):
        if self.stale:
            return self.YELLOW
        return self.GREEN if self.view["state"] == "LIVE" else self.GRAY

    def score_color(self, side):
        """끝난 경기는 진 팀의 점수를 흐리게 표시한다."""
        other = "home" if side == "away" else "away"
        lost = self.view[f"{side}_score"] < self.view[f"{other}_score"]
        return self.GRAY if self.view["state"] == "RESULT" and lost else self.WHITE

    def paint_compact(self, painter, width):
        view = self.view
        height = COMPACT_SIZE[1]
        middle = height / 2
        left, right = Qt.AlignLeft | Qt.AlignVCenter, Qt.AlignRight | Qt.AlignVCenter

        self.draw_dot(painter, 20, middle, 4.5, view["away_color"])
        self.draw_dot(painter, width - 20, middle, 4.5, view["home_color"])
        self.draw_text(painter, QRectF(32, 0, 50, height), view["away"], 14, self.WHITE, left)
        self.draw_text(painter, QRectF(width - 82, 0, 50, height), view["home"], 14, self.WHITE, right)
        if view["show_score"]:
            self.draw_text(painter, QRectF(74, 0, 34, height), view["away_score"], 17,
                           self.score_color("away"), right, QFont.Bold)
            self.draw_text(painter, QRectF(width - 108, 0, 34, height), view["home_score"], 17,
                           self.score_color("home"), left, QFont.Bold)
        self.draw_text(painter, QRectF(90, 0, width - 180, height), view["center"], 13, self.center_color())

    def paint_expanded(self, painter, width):
        view = self.view
        center = width / 2
        info = f"{self.message}  ·  {view['sync']} 기준" if self.stale else view["info"]
        self.draw_text(painter, QRectF(20, 12, width - 40, 20), info, 12,
                       self.YELLOW if self.stale else self.GRAY, weight=QFont.Medium)

        for side, x in [("away", 24), ("home", width - 144)]:
            name_color = view[f"{side}_color"]
            if not view["show_score"]:
                self.draw_text(painter, QRectF(x, 48, 120, 46), view[side], 26, QColor(name_color), weight=QFont.Bold)
            else:
                self.draw_text(painter, QRectF(x, 38, 120, 22), view[side], 16, QColor(name_color), weight=QFont.Bold)
                color = QColor(name_color) if self.alert_side == side else self.score_color(side)
                self.draw_text(painter, QRectF(x, 58, 120, 54), view[f"{side}_score"], 44, color, weight=QFont.Bold)

        situation = view["situation"]
        if not situation:
            self.draw_text(painter, QRectF(center - 75, 54, 150, 34), view["center"],
                           22 if len(view["center"]) <= 6 else 17, self.center_color(), weight=QFont.Bold)
        else:
            title = "공수교대" if situation["changing"] else view["center"]
            self.draw_text(painter, QRectF(center - 60, 38, 120, 22), title, 15, self.center_color(), weight=QFont.Bold)
            self.paint_bases(painter, center, 86, situation["bases"])
            self.paint_count(painter, center, 126, situation)

        self.draw_text(painter, QRectF(20, self.expanded_size()[1] - 76, width - 40, 22), view["detail"], 13, QColor("#D1D1D6"))

    def paint_bases(self, painter, x, y, bases):
        """1루는 오른쪽, 2루는 위, 3루는 왼쪽에 마름모로 그린다."""
        size = 9
        for occupied, dx, dy in zip(bases, (15, 0, -15), (6, -9, 6)):
            points = [(0, -size), (size, 0), (0, size), (-size, 0)]
            painter.setPen(Qt.NoPen)
            painter.setBrush(self.YELLOW if occupied else self.DIM)
            painter.drawPolygon(QPolygonF([QPointF(x + dx + px, y + dy + py) for px, py in points]))

    def paint_count(self, painter, x, y, situation):
        groups = [("B", "ball", 3, self.GREEN), ("S", "strike", 2, self.YELLOW), ("O", "out", 2, self.RED)]
        cursor = x - 71
        for label, key, total, color in groups:
            self.draw_text(painter, QRectF(cursor, y - 9, 12, 18), label, 11, self.GRAY)
            cursor += 18
            for index in range(total):
                self.draw_dot(painter, cursor + 1, y, 4, color if index < situation[key] else self.DIM)
                cursor += 12
            cursor += 6


# ============================================================
# 앱 전체 제어 및 시스템 트레이
# ============================================================

class AppController(QObject):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.config = load_config()
        self.overlay = None
        self.fetcher = None
        self.tray = None
        self.selector_open = False
        self.last_scores = None  # (경기 ID, 원정 점수, 홈 점수)
        self.finder = None
        self.auto_game_id = None  # 사용자가 고르지 않고 앱이 정한 경기
        self.quitting = False
        self.schedule_timer = QTimer(self)
        self.schedule_timer.timeout.connect(self.check_schedule_change)

    def start(self):
        self.overlay = ScoreOverlay()
        self.connect_overlay_buttons()
        self.restore_or_reset_position()
        self.overlay.show()

        # requests.Session을 스레드끼리 공유하지 않도록 별도 클라이언트를 사용한다.
        self.fetcher = ScoreFetcher(NaverSportsClient(), None)
        self.fetcher.game_fetched.connect(self.overlay.update_game)
        self.fetcher.fetch_failed.connect(self.overlay.show_failure)
        self.fetcher.game_fetched.connect(self.notify_score_change)
        self.fetcher.next_game_found.connect(self.switch_to_next_game)
        self.update_auto_switch()
        self.fetcher.start()

        self.create_tray()
        self.overlay.peek()
        self.find_start_game()
        self.schedule_timer.start(SCHEDULE_CHECK_SECONDS * 1000)

    def check_schedule_change(self):
        """앞으로 열릴 경기나 빈 화면을 보여주는 중이면 바뀐 일정으로 다시 찾는다."""
        view = self.overlay.view
        waiting = not self.overlay.game_id or (
            self.overlay.game_id == self.auto_game_id and view and view["state"] in ["BEFORE", "CANCEL"]
        )
        if waiting:
            self.find_start_game()

    def find_start_game(self):
        if self.quitting or (self.finder and self.finder.isRunning()):
            return
        self.finder = StartGameFinder(self.config.get("favorite_team_code"), self)
        self.finder.found.connect(self.receive_start_game)
        self.finder.failed.connect(self.retry_start_game)
        self.finder.start()

    def receive_start_game(self, game):
        # 찾는 동안 사용자가 직접 경기를 골랐다면 그대로 둔다.
        if self.overlay.game_id != self.auto_game_id:
            return
        game_id = game.get("gameId") if game else None
        if not game_id:
            self.overlay.show_message("예정된 경기가 없어요")
        elif game_id != self.overlay.game_id:
            self.auto_game_id = game_id
            self.show_game(game_id)

    def retry_start_game(self):
        if not self.overlay.game_id:
            self.overlay.show_message("연결이 불안정해요")
            QTimer.singleShot(RETRY_SECONDS * 1000, self.find_start_game)

    def connect_overlay_buttons(self):
        self.overlay.change_game_requested.connect(self.open_match_selector)
        self.overlay.schedule_requested.connect(self.open_schedule)
        self.overlay.reset_position_requested.connect(self.reset_position)
        self.overlay.hide_requested.connect(self.hide_overlay)
        self.overlay.quit_requested.connect(self.quit_application)

    def open_match_selector(self):
        if self.selector_open:
            return

        self.selector_open = True
        try:
            selector = MatchSelectorDialog(
                favorite_team_code=self.config.get("favorite_team_code"),
                parent=self.overlay,
            )

            if selector.exec_() != QDialog.Accepted:
                return

            self.apply_selector_preferences(selector)
            if selector.selected_game_id:
                self.choose_game(selector.selected_game_id)
            else:
                # 응원 구단만 저장했으면 그 구단의 경기를 다시 찾는다.
                self.auto_game_id = None
                self.overlay.set_game_id(None)
                self.fetcher.game_id = None
                self.find_start_game()
            self.show_overlay()
        finally:
            self.selector_open = False

    def open_schedule(self):
        if self.selector_open:
            return

        self.selector_open = True
        try:
            dialog = ScheduleDialog(self.config.get("favorite_team_code"), parent=self.overlay)
            if dialog.exec_() == QDialog.Accepted and dialog.selected_game_id:
                self.choose_game(dialog.selected_game_id)
                self.show_overlay()
        finally:
            self.selector_open = False

    def choose_game(self, game_id):
        """사용자가 직접 고른 경기는 일정 확인으로 바꾸지 않는다."""
        self.auto_game_id = None
        self.show_game(game_id)

    def show_game(self, game_id):
        self.overlay.set_game_id(game_id)
        self.fetcher.change_game(game_id)

    def switch_to_next_game(self, finished_id, next_id):
        # 그 사이 사용자가 다른 경기를 골랐다면 바꾸지 않는다.
        if self.overlay.game_id == finished_id:
            self.auto_game_id = next_id
            self.show_game(next_id)

    def update_auto_switch(self):
        if self.fetcher:
            self.fetcher.auto_switch_team = (
                self.config.get("favorite_team_code") if self.config.get("auto_switch", True) else None
            )

    def notify_score_change(self, game_id, game):
        if game_id != self.overlay.game_id:
            return

        scores = (to_int(game.get("awayTeamScore")), to_int(game.get("homeTeamScore")))
        previous, self.last_scores = self.last_scores, (game_id, *scores)
        if not self.config.get("score_alert", True) or not previous or previous[0] != game_id:
            return

        message = format_score_alert(previous[1:], game)
        if message:
            self.overlay.flash("away" if scores[0] > previous[1] else "home")
            if self.tray:
                self.tray.showMessage(APP_NAME, message, QSystemTrayIcon.Information, 5000)

    def set_option(self, key, enabled):
        self.config[key] = enabled
        save_config(self.config)
        self.update_auto_switch()

    def apply_selector_preferences(self, selector):
        if selector.save_default_team and selector.selected_default_team_code:
            self.config["favorite_team_code"] = selector.selected_default_team_code
            save_config(self.config)
            self.update_auto_switch()

    def restore_or_reset_position(self):
        x = self.config.get("island_x")
        y = self.config.get("island_y")

        if isinstance(x, int) and isinstance(y, int):
            self.overlay.set_anchor(QPoint(x, y))
            if self.is_overlay_on_screen():
                return

        self.reset_position(save=False)

    def is_overlay_on_screen(self):
        """모니터 구성이 바뀌어도 버튼을 누를 수 있을 만큼 화면에 보이는지 확인한다."""
        rect = self.overlay.geometry()
        for screen in QApplication.screens():
            visible = screen.availableGeometry().intersected(rect)
            if visible.width() >= rect.width() // 2 and visible.height() >= rect.height() // 2:
                return True
        return False

    def reset_position(self, save=True):
        screen = QApplication.primaryScreen().availableGeometry()
        self.overlay.set_anchor(QPoint(screen.x() + screen.width() // 2, screen.y() + 8))

        if save:
            self.save_overlay_position()

    def save_overlay_position(self):
        if not self.overlay:
            return
        self.config["island_x"] = self.overlay.anchor.x()
        self.config["island_y"] = self.overlay.anchor.y()
        save_config(self.config)

    def hide_overlay(self):
        self.save_overlay_position()

        if not self.tray:
            # 트레이가 없으면 숨긴 창을 되살릴 방법이 없으므로 최소화한다.
            self.overlay.showMinimized()
            return

        self.overlay.hide()
        if self.tray.isVisible():
            self.tray.showMessage(
                APP_NAME,
                "오버레이를 숨겼습니다. 트레이 아이콘을 눌러 다시 표시할 수 있습니다.",
                QSystemTrayIcon.Information,
                2500,
            )

    def show_overlay(self):
        self.overlay.showNormal()
        self.overlay.raise_()
        self.overlay.activateWindow()

    def create_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return

        icon_path = resource_path("icon.ico")
        icon = QIcon(icon_path) if os.path.exists(icon_path) else self.app.style().standardIcon(self.app.style().SP_ComputerIcon)

        self.tray = QSystemTrayIcon(icon, self.app)
        self.tray.setToolTip(APP_NAME)

        menu = QMenu()
        show_action = QAction("오버레이 표시", menu)
        change_action = QAction("경기 변경", menu)
        schedule_action = QAction("전체 일정", menu)
        alert_action = QAction("득점 알림", menu)
        switch_action = QAction("응원 구단 다음 경기로 자동 전환", menu)
        for action, key in [(alert_action, "score_alert"), (switch_action, "auto_switch")]:
            action.setCheckable(True)
            action.setChecked(bool(self.config.get(key, True)))
            action.toggled.connect(lambda enabled, key=key: self.set_option(key, enabled))
        reset_action = QAction("위치 초기화", menu)
        quit_action = QAction("종료", menu)

        show_action.triggered.connect(self.show_overlay)
        change_action.triggered.connect(self.open_match_selector)
        schedule_action.triggered.connect(self.open_schedule)
        # triggered가 넘기는 checked 값이 save 인자로 들어가지 않게 한다.
        reset_action.triggered.connect(lambda: self.reset_position())
        quit_action.triggered.connect(self.quit_application)

        menu.addAction(show_action)
        menu.addAction(change_action)
        menu.addAction(schedule_action)
        menu.addAction(reset_action)
        menu.addSeparator()
        menu.addAction(alert_action)
        menu.addAction(switch_action)
        menu.addSeparator()
        menu.addAction(quit_action)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self.handle_tray_activation)
        self.tray.show()

    def handle_tray_activation(self, reason):
        if reason in [QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick]:
            self.show_overlay()

    def quit_application(self):
        self.quitting = True
        self.save_overlay_position()
        self.overlay.hide()

        if self.fetcher:
            self.fetcher.stop()

        loaders = [*MonthLoader.active, *MatchLoader.active]
        if self.finder:
            loaders.append(self.finder)
        for loader in loaders:
            loader.wait((sum(REQUEST_TIMEOUT) + 2) * 1000)

        if self.tray:
            self.tray.hide()

        self.app.quit()


# ============================================================
# 실행
# ============================================================

def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    icon_path = resource_path("icon.ico")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    controller = AppController(app)
    app.controller = controller

    QTimer.singleShot(0, controller.start)
    if "--self-test" in sys.argv:
        # 빌드 서버에서 EXE가 화면을 띄우고 정상 종료되는지 확인할 때 쓴다.
        QTimer.singleShot(3000, controller.quit_application)
    exit_code = app.exec_()

    if controller.fetcher and controller.fetcher.isRunning():
        controller.fetcher.stop()

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
