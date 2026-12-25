import sys
import os
import json
import tempfile
import threading
import traceback
import webbrowser
from datetime import date, datetime, timedelta, timezone


import requests

from PyQt5.QtCore import Qt, QThread, pyqtSignal, QTimer, QObject
from PyQt5.QtGui import QColor, QFont, QIcon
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
    QMessageBox,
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
OVERLAY_WIDTH = 900
OVERLAY_HEIGHT = 158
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

UPCOMING_DAYS = 14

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
        "window_x": None,
        "window_y": None,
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

        games.sort(key=lambda item: item.get("gameDateTime", ""))
        return games

    def find_team_game(self, team_code):
        """
        오늘 경기 우선, 없으면 어제 경기에서 저장 구단 경기를 찾는다.
        더블헤더는 끝나지 않은 첫 경기, 모두 끝났으면 마지막 경기를 고른다.
        """
        today = now_kst().date()

        for target_date in [today, today - timedelta(days=1)]:
            date_text = target_date.strftime("%Y-%m-%d")
            try:
                games = self.get_games_by_date(date_text)
            except Exception:
                print(f"[일정 조회 실패] {date_text}")
                print(traceback.format_exc())
                return None

            matches = [
                game for game in games
                if game_has_team(game, team_code)
            ]

            if matches:
                matches.sort(key=lambda item: item.get("gameDateTime", ""))
                for game in matches:
                    if get_game_state(game)[0] not in ["RESULT", "CANCEL"]:
                        return game
                return matches[-1]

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
    return "예정" if game_date > today else game_date


def game_has_team(game, team_code):
    return team_code in [game.get("homeTeamCode"), game.get("awayTeamCode")]


def format_match_item(game):
    away = game.get("awayTeamName", "")
    home = game.get("homeTeamName", "")
    away_score = game.get("awayTeamScore", 0)
    home_score = game.get("homeTeamScore", 0)
    stadium = game.get("stadium", "")
    game_datetime = game.get("gameDateTime", "")
    date_text = format_date(game_datetime)
    time_text = format_time(game_datetime)
    state_code, state_text = get_game_state(game)

    prefix = f"[{day_label(game)}] {date_text} {time_text} | "
    series = postseason_name(game)
    if series:
        prefix += f"{series} | "

    if state_code == "RESULT":
        return f"{prefix}{away} {away_score} : {home_score} {home} | {stadium} | 경기종료"

    if state_code == "CANCEL":
        return f"{prefix}{away} vs {home} | {stadium} | 경기취소"

    return f"{prefix}{away} vs {home} | {stadium} | {state_text}"


def to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def format_situation(game):
    """볼카운트, 아웃, 주자와 현재 타자/투수를 두 줄로 만든다. 정보가 없으면 None이다."""
    relay = game.get("relay") or {}
    state = relay.get("currentGameState")
    if not state:
        return None

    def dots(key, size):
        count = min(max(to_int(state.get(key)), 0), size)
        return "●" * count + "○" * (size - count)

    names = {}
    for side in ["homeEntry", "awayEntry", "homeLineup", "awayLineup"]:
        for players in (relay.get(side) or {}).values():
            for player in players or []:
                names[str(player.get("pcode"))] = player.get("name")

    if to_int(state.get("out")) >= 3:
        count_line = "공수교대"
    else:
        # base 값은 0이면 빈 루, 아니면 그 루에 있는 주자의 타순이다.
        bases = [str(base) for base in (1, 2, 3) if to_int(state.get(f"base{base}"))]
        if len(bases) == 3:
            runners = "만루"
        elif bases:
            runners = f"주자 {'·'.join(bases)}루"
        else:
            runners = "주자 없음"
        count_line = f"B {dots('ball', 3)}  S {dots('strike', 2)}  O {dots('out', 2)} | {runners}"

    batter = names.get(str(state.get("batter"))) or "-"
    pitcher = names.get(str(state.get("pitcher"))) or "-"
    return f"{count_line}\n타자 {batter} / 투수 {pitcher}"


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


def format_score_text(game):
    if not game:
        return "경기 정보를 불러오지 못했습니다."

    sync_time = now_kst().strftime("%H:%M")
    away = game.get("awayTeamName", "")
    home = game.get("homeTeamName", "")
    away_score = game.get("awayTeamScore", 0)
    home_score = game.get("homeTeamScore", 0)
    stadium = game.get("stadium", "")
    game_datetime = game.get("gameDateTime", "")
    date_text = format_date(game_datetime)
    time_text = format_time(game_datetime)
    broadcast = game.get("broadChannel") or ""
    away_starter = game.get("awayStarterName") or "-"
    home_starter = game.get("homeStarterName") or "-"
    away_pitcher = game.get("awayCurrentPitcherName") or "-"
    home_pitcher = game.get("homeCurrentPitcherName") or "-"
    win_pitcher = game.get("winPitcherName") or "-"
    lose_pitcher = game.get("losePitcherName") or "-"
    state_code, state_text = get_game_state(game)
    series = postseason_name(game)
    if series:
        away = f"[{series}] {away}"

    if state_code == "CANCEL":
        return (
            f"{away} vs {home} | {state_text}\n"
            f"{date_text} {time_text} | {stadium} | 동기화 {sync_time}"
        )

    if state_code == "BEFORE":
        line2 = f"{date_text} {time_text} | {stadium}"
        if broadcast:
            line2 += f" | {broadcast}"
        return (
            f"{away} vs {home} | {state_text}\n"
            f"{line2}\n"
            f"선발 {game.get('awayTeamName', '')}: {away_starter} / {home}: {home_starter} | 동기화 {sync_time}"
        )

    if state_code == "RESULT":
        return (
            f"{away} {away_score} : {home_score} {home} | 경기종료\n"
            f"{date_text} {time_text} | {stadium}\n"
            f"승: {win_pitcher} / 패: {lose_pitcher} | 동기화 {sync_time}"
        )

    if state_code == "SUSPENDED":
        return (
            f"{away} {away_score} : {home_score} {home} | {state_text}\n"
            f"{date_text} {time_text} | {stadium} | 동기화 {sync_time}"
        )

    situation = format_situation(game)
    if situation:
        return (
            f"{away} {away_score} : {home_score} {home} | {state_text}\n"
            f"{situation} | 동기화 {sync_time}"
        )

    return (
        f"{away} {away_score} : {home_score} {home} | {state_text}\n"
        f"투수 {game.get('awayTeamName', '')}: {away_pitcher} / {home}: {home_pitcher} | 동기화 {sync_time}"
    )


# ============================================================
# 전체 일정 창
# ============================================================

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


class ScheduleDialog(QDialog):
    COLUMNS = ["날짜", "시간", "원정", "점수", "홈", "구장", "상태", "구분"]

    def __init__(self, favorite_team_code=None, parent=None):
        super().__init__(parent)
        self.selected_game_id = None
        self.months = {}
        self.rows = []
        today = now_kst().date()
        self.year_month = (today.year, today.month)

        self.setWindowTitle("KBO 전체 일정")
        self.resize(820, 560)
        layout = QVBoxLayout(self)

        controls = QHBoxLayout()
        self.previous_button = QPushButton("◀ 이전 달")
        self.month_label = QLabel()
        self.month_label.setAlignment(Qt.AlignCenter)
        self.month_label.setMinimumWidth(130)
        self.next_button = QPushButton("다음 달 ▶")
        self.today_button = QPushButton("이번 달")
        self.team_combo = QComboBox()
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
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.table, 1)

        bottom = QHBoxLayout()
        self.status_label = QLabel()
        self.show_button = QPushButton("이 경기 보기")
        self.close_button = QPushButton("닫기")
        bottom.addWidget(self.status_label, 1)
        bottom.addWidget(self.show_button)
        bottom.addWidget(self.close_button)
        layout.addLayout(bottom)

        self.previous_button.clicked.connect(lambda: self.move_month(-1))
        self.next_button.clicked.connect(lambda: self.move_month(1))
        self.today_button.clicked.connect(self.show_current_month)
        self.refresh_button.clicked.connect(self.refresh_month)
        self.team_combo.currentIndexChanged.connect(lambda: self.fill_table())
        self.table.itemDoubleClicked.connect(lambda: self.accept_selected_game())
        self.show_button.clicked.connect(self.accept_selected_game)
        self.close_button.clicked.connect(self.reject)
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
                    item.setBackground(QColor(255, 236, 179))
                    item.setForeground(QColor(20, 20, 20))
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

class MatchSelectorDialog(QDialog):
    def __init__(self, client, favorite_team_code=None, parent=None):
        super().__init__(parent)
        self.client = client
        self.favorite_team_code = favorite_team_code
        self.match_list = []
        self.selected_game_id = None
        self.selected_default_team_code = None
        self.save_default_team = False

        self.setWindowTitle("KBO 경기 선택")
        self.resize(940, 205)

        main_layout = QVBoxLayout(self)

        self.match_combo = QComboBox()
        main_layout.addWidget(self.match_combo)

        options = QHBoxLayout()
        self.save_check = QCheckBox("다음 실행부터 선택한 구단 경기 자동 표시")
        self.team_combo = QComboBox()
        self.team_combo.setMinimumWidth(150)

        for code, name in KBO_TEAM_NAMES.items():
            self.team_combo.addItem(name, code)

        options.addWidget(self.save_check)
        options.addWidget(self.team_combo)
        options.addStretch(1)
        main_layout.addLayout(options)

        buttons = QHBoxLayout()
        self.refresh_button = QPushButton("새로고침")
        self.schedule_button = QPushButton("전체 일정")
        self.start_button = QPushButton("시작")
        self.cancel_button = QPushButton("취소")
        buttons.addWidget(self.refresh_button)
        buttons.addWidget(self.schedule_button)
        buttons.addWidget(self.start_button)
        buttons.addWidget(self.cancel_button)
        main_layout.addLayout(buttons)

        self.refresh_button.clicked.connect(self.load_matches)
        self.schedule_button.clicked.connect(self.open_schedule)
        self.start_button.clicked.connect(self.accept_selected_match)
        self.cancel_button.clicked.connect(self.reject)
        self.match_combo.currentIndexChanged.connect(self.select_relevant_team)

        self.restore_team_selection()
        self.load_matches()

    def restore_team_selection(self):
        if not self.favorite_team_code:
            return
        for index in range(self.team_combo.count()):
            if self.team_combo.itemData(index) == self.favorite_team_code:
                self.team_combo.setCurrentIndex(index)
                break

    def load_matches(self):
        self.match_combo.clear()
        self.match_list = []
        self.match_combo.addItem("경기 목록 불러오는 중...")
        QApplication.processEvents()

        try:
            games = self.client.get_selectable_games()
        except Exception as error:
            self.match_combo.clear()
            self.match_combo.addItem("경기 목록 조회 실패")
            QMessageBox.warning(self, "오류", f"경기 목록 조회 실패:\n{error}")
            return

        self.match_combo.clear()
        if not games:
            self.match_combo.addItem("최근 및 예정된 KBO 경기가 없습니다.")
            return

        self.match_list = games
        for game in games:
            self.match_combo.addItem(format_match_item(game))

        self.match_combo.setCurrentIndex(self.default_match_index())

    def default_match_index(self):
        if not self.match_list:
            return 0

        today = now_kst().date().strftime("%Y-%m-%d")
        yesterday = (now_kst().date() - timedelta(days=1)).strftime("%Y-%m-%d")

        if self.favorite_team_code:
            for index, game in enumerate(self.match_list):
                if game.get("gameDate") == today and game_has_team(game, self.favorite_team_code):
                    return index

            for index, game in enumerate(self.match_list):
                if game.get("gameDate") == yesterday and game_has_team(game, self.favorite_team_code):
                    return index

        for index, game in enumerate(self.match_list):
            if game.get("gameDate", "") >= today:
                return index

        return 0

    def select_relevant_team(self):
        if self.favorite_team_code:
            return

        index = self.match_combo.currentIndex()
        if not self.match_list or index < 0 or index >= len(self.match_list):
            return

        away_code = self.match_list[index].get("awayTeamCode")
        for team_index in range(self.team_combo.count()):
            if self.team_combo.itemData(team_index) == away_code:
                self.team_combo.setCurrentIndex(team_index)
                break

    def open_schedule(self):
        dialog = ScheduleDialog(self.favorite_team_code, parent=self)
        if dialog.exec_() == QDialog.Accepted:
            self.finish_selection(dialog.selected_game_id)

    def accept_selected_match(self):
        index = self.match_combo.currentIndex()
        if not self.match_list or index < 0:
            QMessageBox.warning(self, "오류", "선택할 경기가 없습니다.")
            return

        self.finish_selection(self.match_list[index].get("gameId"))

    def finish_selection(self, game_id):
        self.selected_game_id = game_id
        if not self.selected_game_id:
            QMessageBox.warning(self, "오류", "경기 ID를 찾지 못했습니다.")
            return

        self.save_default_team = self.save_check.isChecked()
        self.selected_default_team_code = self.team_combo.currentData()
        self.accept()


# ============================================================
# 스코어 갱신 스레드
# ============================================================

class ScoreFetcher(QThread):
    score_updated = pyqtSignal(str, str)  # 경기 ID, 표시할 문구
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

            try:
                game = self.client.get_game_detail(game_id)
                if game:
                    text = format_score_text(game)
                    interval = self.next_interval(game)
                else:
                    text = "경기 정보를 불러오지 못했습니다."
                    interval = 10
            except Exception:
                print("[스코어 갱신 오류]")
                print(traceback.format_exc())
                text = "스코어 업데이트 실패"
                interval = 10

            if not self.running:
                break

            self.score_updated.emit(game_id, text)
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
# 버튼형 오버레이
# ============================================================

class ScoreOverlay(QWidget):
    change_game_requested = pyqtSignal()
    schedule_requested = pyqtSignal()
    reset_position_requested = pyqtSignal()
    hide_requested = pyqtSignal()
    quit_requested = pyqtSignal()

    def __init__(self, game_id=None):
        super().__init__(None)
        self.game_id = game_id
        self.target_url = None
        self.drag_start_global = None
        self.window_start = None
        self.build_ui()
        self.set_game_id(game_id)

    def build_ui(self):
        self.setWindowTitle(APP_NAME)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(OVERLAY_WIDTH, OVERLAY_HEIGHT)

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(5)

        self.score_label = QLabel("야구 스코어 연결 중...")
        self.score_label.setAlignment(Qt.AlignCenter)
        self.score_label.setWordWrap(True)
        self.score_label.setFont(QFont("Malgun Gothic", 12, QFont.Bold))
        self.score_label.setCursor(Qt.PointingHandCursor)
        self.set_highlight(False)
        self.highlight_timer = QTimer(self)
        self.highlight_timer.setSingleShot(True)
        self.highlight_timer.timeout.connect(lambda: self.set_highlight(False))
        self.score_label.mousePressEvent = self.score_label_mouse_press
        root.addWidget(self.score_label, 1)

        button_box = QWidget()
        button_box.setStyleSheet("""
            QWidget {
                background-color: rgba(30, 30, 30, 235);
                border-radius: 13px;
            }
            QPushButton {
                min-height: 28px;
                padding: 2px 14px;
                color: white;
                background-color: rgba(65, 65, 65, 230);
                border: 0;
                border-radius: 10px;
                font-family: Malgun Gothic;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: rgba(90, 90, 90, 245);
            }
            QPushButton:pressed {
                background-color: rgba(110, 110, 110, 255);
            }
        """)

        button_layout = QHBoxLayout(button_box)
        button_layout.setContentsMargins(8, 5, 8, 5)
        button_layout.setSpacing(6)

        self.change_button = QPushButton("경기 변경")
        self.schedule_button = QPushButton("전체 일정")
        self.reset_button = QPushButton("위치 초기화")
        self.hide_button = QPushButton("숨기기")
        self.quit_button = QPushButton("종료")

        self.change_button.clicked.connect(self.change_game_requested.emit)
        self.schedule_button.clicked.connect(self.schedule_requested.emit)
        self.reset_button.clicked.connect(self.reset_position_requested.emit)
        self.hide_button.clicked.connect(self.hide_requested.emit)
        self.quit_button.clicked.connect(self.quit_requested.emit)

        button_layout.addStretch(1)
        button_layout.addWidget(self.change_button)
        button_layout.addWidget(self.schedule_button)
        button_layout.addWidget(self.reset_button)
        button_layout.addWidget(self.hide_button)
        button_layout.addWidget(self.quit_button)
        button_layout.addStretch(1)
        root.addWidget(button_box)

    def set_highlight(self, enabled):
        background = "rgba(190, 70, 0, 250)" if enabled else "rgba(20, 20, 20, 245)"
        self.score_label.setStyleSheet(f"""
            QLabel {{
                background-color: {background};
                color: white;
                border-radius: 22px;
                padding: 8px 24px;
            }}
        """)

    def flash(self):
        """득점했을 때 점수판 색을 잠시 바꾼다."""
        self.set_highlight(True)
        self.highlight_timer.start(6000)

    def set_game_id(self, game_id):
        self.game_id = game_id
        self.target_url = (
            f"https://m.sports.naver.com/game/{game_id}"
            if game_id else None
        )

    def update_score(self, game_id, text):
        # 경기 변경 직전에 조회한 이전 경기의 결과는 무시한다.
        if game_id == self.game_id:
            self.score_label.setText(text)

    def score_label_mouse_press(self, event):
        if event.button() == Qt.LeftButton and self.target_url:
            webbrowser.open_new(self.target_url)
            event.accept()
            return
        QWidget.mousePressEvent(self, event)

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            self.drag_start_global = event.globalPos()
            self.window_start = self.pos()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (
            event.buttons() & Qt.RightButton
            and self.drag_start_global is not None
            and self.window_start is not None
        ):
            delta = event.globalPos() - self.drag_start_global
            self.move(self.window_start + delta)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.RightButton:
            self.drag_start_global = None
            self.window_start = None
            event.accept()
            return
        super().mouseReleaseEvent(event)


# ============================================================
# 앱 전체 제어 및 시스템 트레이
# ============================================================

class AppController(QObject):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.client = NaverSportsClient()
        self.config = load_config()
        self.overlay = None
        self.fetcher = None
        self.tray = None
        self.selector_open = False
        self.last_scores = None  # (경기 ID, 원정 점수, 홈 점수)

    def start(self):
        game_id = self.select_initial_game()
        if not game_id:
            self.app.quit()
            return

        self.overlay = ScoreOverlay(game_id)
        self.connect_overlay_buttons()
        self.restore_or_reset_position()
        self.overlay.show()

        # requests.Session을 스레드끼리 공유하지 않도록 별도 클라이언트를 사용한다.
        self.fetcher = ScoreFetcher(NaverSportsClient(), game_id)
        self.fetcher.score_updated.connect(self.overlay.update_score)
        self.fetcher.game_fetched.connect(self.notify_score_change)
        self.fetcher.next_game_found.connect(self.switch_to_next_game)
        self.update_auto_switch()
        self.fetcher.start()

        self.create_tray()

    def connect_overlay_buttons(self):
        self.overlay.change_game_requested.connect(self.open_match_selector)
        self.overlay.schedule_requested.connect(self.open_schedule)
        self.overlay.reset_position_requested.connect(self.reset_position)
        self.overlay.hide_requested.connect(self.hide_overlay)
        self.overlay.quit_requested.connect(self.quit_application)

    def select_initial_game(self):
        favorite_team = self.config.get("favorite_team_code")
        if favorite_team:
            game = self.client.find_team_game(favorite_team)
            if game:
                return game.get("gameId")

        selector = MatchSelectorDialog(
            self.client,
            favorite_team_code=favorite_team,
        )
        if selector.exec_() != QDialog.Accepted:
            return None

        self.apply_selector_preferences(selector)
        return selector.selected_game_id

    def open_match_selector(self):
        if self.selector_open:
            return

        self.selector_open = True
        try:
            selector = MatchSelectorDialog(
                self.client,
                favorite_team_code=self.config.get("favorite_team_code"),
                parent=self.overlay,
            )

            if selector.exec_() != QDialog.Accepted:
                return

            self.apply_selector_preferences(selector)
            self.show_game(selector.selected_game_id)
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
                self.show_game(dialog.selected_game_id)
                self.show_overlay()
        finally:
            self.selector_open = False

    def show_game(self, game_id):
        self.overlay.set_game_id(game_id)
        self.overlay.update_score(game_id, "경기 정보를 불러오는 중...")
        self.fetcher.change_game(game_id)

    def switch_to_next_game(self, finished_id, next_id):
        # 그 사이 사용자가 다른 경기를 골랐다면 바꾸지 않는다.
        if self.overlay.game_id == finished_id:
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
            self.overlay.flash()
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
        x = self.config.get("window_x")
        y = self.config.get("window_y")

        if isinstance(x, int) and isinstance(y, int):
            self.overlay.move(x, y)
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
        x = screen.x() + (screen.width() - self.overlay.width()) // 2
        y = screen.y() + 30
        self.overlay.move(x, y)

        if save:
            self.save_overlay_position()

    def save_overlay_position(self):
        if not self.overlay:
            return
        self.config["window_x"] = self.overlay.x()
        self.config["window_y"] = self.overlay.y()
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
        self.save_overlay_position()
        self.overlay.hide()

        if self.fetcher:
            self.fetcher.stop()

        for loader in list(MonthLoader.active):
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
    exit_code = app.exec_()

    if controller.fetcher and controller.fetcher.isRunning():
        controller.fetcher.stop()

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
