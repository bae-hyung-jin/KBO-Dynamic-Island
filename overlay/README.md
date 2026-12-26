# KBO 실시간 스코어 오버레이

KBO 경기 점수를 화면 위쪽에 작게 띄워 주는 Windows, macOS용 프로그램입니다. 평소에는 작은 알약 모양이고, 마우스를 올리거나 득점하면 펼쳐집니다.

**[최신 버전 내려받기](https://github.com/bae-hyung-jin/kbo-live-score-overlay/releases/latest)**

![이전 화면과 새 화면 비교](docs/images/v2-before-after.png)

## 설치

[Releases](https://github.com/bae-hyung-jin/kbo-live-score-overlay/releases/latest)에서 컴퓨터에 맞는 파일을 받습니다. Python은 필요 없습니다.

| 컴퓨터 | 파일 |
| --- | --- |
| Windows 10, 11 | `KBO-Live-Score-v2.0.0.exe` |
| Mac (M1 이후) | `KBO-Live-Score-v2.0.0-AppleSilicon.dmg` |
| Mac (Intel) | `KBO-Live-Score-v2.0.0-Intel.dmg` |

### Windows

받은 EXE를 실행합니다. `Windows의 PC 보호` 창이 뜨면 `추가 정보 → 실행`을 누릅니다.

### Mac

1. DMG를 열고 `KBO실시간스코어`를 `Applications` 폴더로 끌어다 놓습니다.
2. 응용 프로그램에서 앱을 실행합니다. 처음에는 차단됩니다.
3. `시스템 설정 → 개인정보 보호 및 보안`에서 `그래도 열기`를 누릅니다. 처음 한 번만 하면 됩니다.

Mac 종류는 `Apple 메뉴 → 이 Mac에 관하여`에서 확인할 수 있습니다.

처음 실행할 때 경고가 뜨는 것은 유료 개발자 인증서로 서명하지 않았기 때문입니다.

## 주요 기능

![경기 전, 경기 중, 득점, 경기 종료 화면](docs/images/v2-states.png)

- **경기 상황:** 점수, 이닝, 볼카운트, 아웃, 주자, 현재 타자와 투수를 10초마다 갱신합니다.
- **득점 알림:** 점수가 나면 화면이 펼쳐지고 알림이 뜹니다.
- **응원 구단:** 저장해 두면 켤 때마다 그 구단의 경기를 보여주고, 경기가 끝나면 다음 경기로 자동 전환합니다.
- **전체 일정:** 월별 일정과 결과를 구단별로 볼 수 있습니다.
- **포스트시즌:** 와일드카드부터 한국시리즈까지 표시합니다.
- **경기가 없는 날:** 다음 경기 날짜와 D-day를 보여주고, 일정이 바뀌었는지 1시간마다 확인합니다.

![경기 선택 창과 전체 일정 창](docs/images/v2-windows.png)

## 사용 방법

| 동작 | 결과 |
| --- | --- |
| 마우스 올리기 | 상세 정보와 버튼 펼치기 |
| 클릭 | 네이버 스포츠의 경기 페이지 열기 |
| 드래그 | 위치 옮기기 |
| `경기 변경` | 다른 경기 고르기, 응원 구단 저장 |
| `일정` | 월별 일정 보기, 더블클릭하면 그 경기 표시 |
| `위치` | 화면 위쪽 가운데로 되돌리기 |
| `숨기기` | 트레이(Mac은 메뉴 막대)로 숨기기 |
| `종료` | 프로그램 끄기 |

숨긴 화면은 트레이나 메뉴 막대의 아이콘에서 `오버레이 표시`를 누르면 다시 나옵니다. 득점 알림과 자동 전환도 이 메뉴에서 끌 수 있습니다.

## 설정 초기화

프로그램을 끄고 `config.json`을 삭제한 뒤 다시 실행합니다.

| 실행 방법 | 파일 위치 |
| --- | --- |
| Windows EXE | EXE 옆의 `config\config.json` |
| Windows EXE (옆에 저장할 수 없을 때) | `%APPDATA%\KBOLiveScoreOverlay\config.json` |
| Mac 앱 | `~/Library/Application Support/KBOLiveScoreOverlay/config.json` |
| 소스 코드 | `app.py` 옆의 `config/config.json` |

## 문제 해결

- **`연결이 불안정해요`가 계속 보일 때:** 인터넷 연결을 확인합니다. 연결되면 자동으로 다시 불러옵니다.
- **화면이 안 보일 때:** 트레이나 메뉴 막대 아이콘에서 `오버레이 표시`를 누르고, 그래도 없으면 `위치 초기화`를 누릅니다.
- **Mac 앱이 켜지지 않을 때:** 터미널에서 아래 명령을 실행하면 오류 내용을 볼 수 있습니다.

  ```bash
  "/Applications/KBO실시간스코어.app/Contents/MacOS/KBOLiveScore"
  ```

## 개발

### 소스 코드로 실행

Python 3.10 이상을 권장합니다.

```bash
git clone https://github.com/bae-hyung-jin/kbo-live-score-overlay.git
cd kbo-live-score-overlay
```

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

두 번째부터는 가상환경을 활성화하고 `python app.py`만 실행하면 됩니다. `ModuleNotFoundError`가 나오면 가상환경이 활성화되어 있는지 확인합니다.

### 빌드

`main`에 push하거나 **Actions** 탭에서 직접 실행하면 GitHub가 빌드하고, 만든 앱이 실제로 켜지는지 검사합니다.

| 워크플로 | 결과물 |
| --- | --- |
| `Build Windows EXE` | Windows용 EXE |
| `Build macOS App` | Apple Silicon, Intel용 DMG |

## 알아두기

- 네이버 스포츠의 비공식 API를 사용합니다. 네이버가 API를 바꾸면 일부 기능이 동작하지 않을 수 있습니다.
- KBO나 네이버의 공식 프로그램이 아니며, 구단 로고와 공식 이미지는 포함하지 않았습니다.

이 앱을 만들며 사람과 AI가 주고받은 기록은 [인간 vs AI](HUMAN_VS_AI.md)에 있습니다. 라이선스는 [MIT](LICENSE)입니다.
