# KBO 실시간 스코어 오버레이

네이버 스포츠 경기 데이터를 이용해 어제와 오늘의 KBO 경기 정보를 화면 상단 오버레이로 표시하는 PyQt5 애플리케이션입니다.

## 주요 기능

- 어제와 오늘의 KBO 경기 선택 (오늘 경기가 없으면 14일 안의 다음 경기일도 표시)
- 와일드카드, 준플레이오프, 플레이오프, 한국시리즈 이름 표시
- 기본 응원 구단 저장
- 켜면 바로 저장 구단의 경기 표시 (오늘, 어제, 다음 예정 경기 순서), 저장한 구단이 없으면 오늘 또는 다음 경기 표시
- 예정 경기를 보여주는 동안 1시간마다 일정 변경 확인
- 경기전, 경기중, 경기종료, 경기취소, 서스펜디드 상태 표시
- 예정 시작 시각 전 API가 이닝 값을 반환해도 경기전으로 보정
- 경기중 10초 간격 갱신, 경기종료 또는 경기취소 후에는 10분 간격으로 확인
- 경기중 볼카운트, 아웃, 주자, 현재 타자와 투수 표시
- 평소에는 작은 알약, 마우스를 올리면 펼쳐지는 다이나믹 아일랜드형 화면
- 득점 시 자동으로 펼쳐지는 강조 표시와 트레이 알림 (트레이 메뉴에서 끄기 가능)
- 월별 전체 일정과 결과 보기, 구단별 필터, 일정에서 바로 경기 선택
- 응원 구단 경기가 끝나면 다음 경기일이나 더블헤더 2차전으로 자동 전환 (트레이 메뉴에서 끄기 가능)
- GUI 버튼으로 경기 변경, 위치 초기화, 숨기기, 종료
- 시스템 트레이에서 오버레이 다시 표시
- 오버레이 위치와 기본 구단을 `config/config.json`에 저장
- 점수 영역 클릭 시 네이버 경기 페이지 열기

## 조작법

- 마우스 올리기: 상세 정보와 버튼 펼치기
- 클릭: 현재 경기 페이지 열기
- 드래그: 위치 이동
- 경기 변경 버튼: 다른 경기 선택
- 일정 버튼: 월별 일정 보기, 더블클릭하면 해당 경기 표시
- 위치 버튼: 화면 상단 중앙으로 이동
- 숨기기 버튼: 시스템 트레이로 숨기기
- 종료 버튼: 프로그램 종료

## 실행 환경

- Python 3.10 이상 권장
- Windows 10/11
- macOS에서는 UI와 API 로직 테스트 가능
- Windows EXE는 Windows 환경 또는 GitHub Actions에서 빌드

## 로컬 실행

```bash
python -m venv .venv
```

### Windows PowerShell

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

### macOS

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

## Windows EXE 빌드

```powershell
python -m pip install pyinstaller
python -m PyInstaller --onefile --noconsole --name KBO실시간스코어 app.py
```

완성 파일은 `dist/KBO실시간스코어.exe`에 생성됩니다.

## GitHub Actions 빌드

`main` 브랜치에 push하면 Windows 환경에서 EXE를 자동 빌드합니다. GitHub 저장소의 **Actions** 탭에서 실행 결과를 확인하고, `KBO실시간스코어-Windows` artifact를 내려받을 수 있습니다.

## 설정 파일

첫 실행 후 기본 구단이나 위치를 저장하면 실행 파일 또는 `app.py` 옆에 다음 구조가 생성됩니다.

```text
config/
└─ config.json
```

실행 파일 옆에 쓸 수 없거나 macOS `.app`으로 실행하면 다음 위치에 저장합니다.

- Windows: `%APPDATA%\KBOLiveScoreOverlay\config.json`
- macOS: `~/Library/Application Support/KBOLiveScoreOverlay/config.json`

설정을 초기화하려면 위 위치의 `config.json`을 삭제하면 됩니다.

## 주의사항

- 이 프로젝트는 네이버 스포츠의 비공식 API 응답 구조에 의존합니다. API 구조가 변경되면 일부 기능이 동작하지 않을 수 있습니다.
- 팀 로고나 KBO 공식 이미지는 저장소에 포함하지 않았습니다.
- Windows SmartScreen 또는 백신이 개인이 빌드한 서명 없는 EXE에 경고를 표시할 수 있습니다.

## 개발 상태

현재 버전은 v2.0.0입니다. macOS에서 공통 UI와 API 코드를 개발하고, Windows에서 EXE와 시스템 트레이 동작을 최종 테스트하는 흐름을 권장합니다.



## macOS에서 실행하기

macOS에서는 GitHub에서 프로젝트를 내려받은 뒤 Python으로 직접 실행하는 방식을 권장합니다.

GitHub Actions에서 생성한 `.app` 파일은 Apple 개발자 서명과 공증이 적용되지 않은 테스트 빌드이므로, macOS에서 실행이 차단될 수 있습니다. 개발 및 기능 테스트 목적이라면 소스 코드를 내려받아 `python app.py`로 실행하는 것이 가장 간단합니다.

---

### 1. 프로젝트 다운로드

GitHub 저장소에 접속합니다.

```text
https://github.com/bae-hyung-jin/kbo-live-score-overlay
```

저장소 화면에서 다음 순서로 선택합니다.

```text
Code
→ Download ZIP
```

다운로드가 완료되면 macOS의 `다운로드` 폴더에 다음과 비슷한 파일이 생성됩니다.

```text
kbo-live-score-overlay-main.zip
```

---

### 2. ZIP 압축 해제

Finder에서 `다운로드` 폴더를 열고 다음 ZIP 파일을 더블클릭합니다.

```text
kbo-live-score-overlay-main.zip
```

압축이 해제되면 다음 폴더가 생성됩니다.

```text
kbo-live-score-overlay-main
```

폴더 이름을 간단하게 바꾸고 싶다면 다음처럼 변경해도 됩니다.

```text
kbo-live-score-overlay
```

최종 폴더 구조는 다음과 같습니다.

```text
kbo-live-score-overlay/
├─ app.py
├─ README.md
├─ requirements.txt
├─ LICENSE
└─ .github/
```

---

### 3. 터미널 열기

macOS에서 터미널을 실행합니다.

```text
Command + Space
→ 터미널 검색
→ Enter
```

프로젝트를 `다운로드` 폴더에 압축 해제했다면 다음 명령으로 이동합니다.

```bash
cd ~/Downloads/kbo-live-score-overlay-main
```

폴더 이름을 `kbo-live-score-overlay`로 변경했다면 다음 명령을 사용합니다.

```bash
cd ~/Downloads/kbo-live-score-overlay
```

현재 폴더의 파일을 확인합니다.

```bash
ls -la
```

다음 파일이 보이면 올바른 폴더에 들어온 것입니다.

```text
app.py
README.md
requirements.txt
```

---

### 4. Python 설치 확인

다음 명령으로 Python이 설치되어 있는지 확인합니다.

```bash
python3 --version
```

정상적으로 설치되어 있다면 다음과 비슷한 결과가 표시됩니다.

```text
Python 3.12.0
```

Python을 찾을 수 없다는 오류가 나오면 Python 공식 홈페이지나 Homebrew를 이용하여 Python을 설치해야 합니다.

Homebrew가 설치되어 있다면 다음 명령을 사용할 수 있습니다.

```bash
brew install python
```

설치가 끝나면 다시 확인합니다.

```bash
python3 --version
```

---

### 5. 가상환경 만들기

프로젝트별 Python 패키지를 분리하기 위해 가상환경을 만듭니다.

```bash
python3 -m venv .venv
```

명령이 정상적으로 완료되면 프로젝트 폴더 안에 숨김 폴더인 `.venv`가 생성됩니다.

```text
kbo-live-score-overlay/
├─ .venv/
├─ app.py
├─ README.md
└─ requirements.txt
```

---

### 6. 가상환경 활성화

다음 명령으로 가상환경을 활성화합니다.

```bash
source .venv/bin/activate
```

정상적으로 활성화되면 터미널의 명령줄 앞에 `(.venv)`가 표시됩니다.

```text
(.venv) 사용자이름@MacBook kbo-live-score-overlay %
```

---

### 7. 필요한 패키지 설치

먼저 pip를 업데이트합니다.

```bash
python -m pip install --upgrade pip
```

프로젝트 실행에 필요한 패키지를 설치합니다.

```bash
python -m pip install -r requirements.txt
```

이 프로젝트에서는 주로 다음 패키지를 사용합니다.

```text
PyQt5
requests
```

설치가 정상적으로 완료되었는지 확인하려면 다음 명령을 실행합니다.

```bash
python -m pip list
```

목록에 `PyQt5`와 `requests`가 표시되면 정상입니다.

---

### 8. 프로그램 실행

다음 명령으로 프로그램을 실행합니다.

```bash
python app.py
```

실행하면 화면 위쪽에 아일랜드가 바로 표시됩니다.

마우스를 올리고 경기 변경 버튼을 누르면 다음 옵션을 사용할 수 있습니다.

```text
응원 구단으로 저장하고 켤 때마다 자동 표시
```

이 옵션을 선택하면 다음 실행부터 저장된 구단의 오늘 경기가 자동으로 표시됩니다.

오늘 해당 구단의 경기가 없다면 어제 경기를 찾습니다.

---

## 프로그램 사용 방법

오버레이에 마우스를 올리면 다음 버튼이 표시됩니다.

### 경기 변경

```text
경기 변경
```

어제와 오늘의 KBO 경기 목록을 열고 다른 경기를 선택합니다.

### 위치 초기화

```text
위치
```

오버레이를 현재 화면의 상단 중앙으로 이동합니다.

### 숨기기

```text
숨기기
```

오버레이를 화면에서 숨깁니다.

숨긴 뒤에는 macOS 메뉴 막대에 표시되는 앱 아이콘을 눌러 다시 표시할 수 있습니다.

### 종료

```text
종료
```

스코어 갱신 스레드와 프로그램을 안전하게 종료합니다.

### 경기 페이지 열기

오버레이를 클릭하면 현재 경기의 네이버 스포츠 페이지가 열립니다.

### 오버레이 이동

오버레이를 누른 채 드래그하면 위치를 이동할 수 있습니다.

---

## 설정 파일

프로그램을 실행하면 프로젝트 폴더 안에 `config` 폴더가 자동으로 생성됩니다.

```text
kbo-live-score-overlay/
├─ app.py
├─ requirements.txt
└─ config/
   └─ config.json
```

설정 파일에는 다음 정보가 저장됩니다.

```text
기본 응원 구단
오버레이 X 좌표
오버레이 Y 좌표
```

예시:

```json
{
  "favorite_team_code": "HH",
  "island_x": 960,
  "island_y": 8
}
```

기본 구단과 오버레이 위치를 초기화하려면 프로그램을 종료한 후 다음 명령을 실행합니다.

```bash
rm -f config/config.json
```

다음 실행 시 구단과 위치가 초기 상태로 표시됩니다.

---

## 두 번째 실행부터

가상환경과 패키지가 이미 설치되어 있다면 처음부터 다시 설치할 필요가 없습니다.

터미널에서 프로젝트 폴더로 이동합니다.

```bash
cd ~/Downloads/kbo-live-score-overlay
```

가상환경을 활성화합니다.

```bash
source .venv/bin/activate
```

프로그램을 실행합니다.

```bash
python app.py
```

정리하면 두 번째 실행부터는 다음 세 명령만 사용하면 됩니다.

```bash
cd ~/Downloads/kbo-live-score-overlay
source .venv/bin/activate
python app.py
```

---

## 프로그램 종료 후 가상환경 해제

프로그램 테스트가 끝났다면 다음 명령으로 가상환경을 종료할 수 있습니다.

```bash
deactivate
```

가상환경을 해제하면 터미널 앞의 `(.venv)` 표시가 사라집니다.

---

## 최신 버전으로 업데이트하기

### ZIP으로 프로젝트를 받은 경우

GitHub 저장소에서 새로운 ZIP을 다시 다운로드합니다.

```text
Code
→ Download ZIP
```

기존 프로젝트의 `config/config.json`을 유지하고 싶다면 새 프로젝트 폴더의 `config` 폴더로 복사합니다.

가상환경인 `.venv` 폴더는 복사하지 않아도 됩니다. 새 프로젝트 폴더에서 다시 가상환경을 만들거나 기존 가상환경을 사용할 수 있습니다.

### Git으로 저장소를 받은 경우

Git으로 저장소를 복제했다면 다음 명령으로 최신 코드를 받을 수 있습니다.

```bash
cd ~/Downloads/kbo-live-score-overlay
git pull
```

필요한 패키지 목록이 변경되었을 수 있으므로 다음 명령도 실행합니다.

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
```

그다음 프로그램을 실행합니다.

```bash
python app.py
```

---

## Git으로 다운로드하는 방법

ZIP 대신 Git을 사용하려면 다음 명령을 실행합니다.

```bash
cd ~/Downloads
```

저장소를 복제합니다.

```bash
git clone https://github.com/bae-hyung-jin/kbo-live-score-overlay.git
```

프로젝트 폴더로 이동합니다.

```bash
cd kbo-live-score-overlay
```

가상환경을 만들고 활성화합니다.

```bash
python3 -m venv .venv
source .venv/bin/activate
```

필요한 패키지를 설치합니다.

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

프로그램을 실행합니다.

```bash
python app.py
```

---

## GitHub Actions에서 만든 macOS 앱

GitHub Actions에서는 macOS용 `.app` 테스트 빌드도 제공합니다.

다운로드 경로:

```text
GitHub 저장소
→ Actions
→ Build macOS App
→ 최근 성공한 실행
→ Artifacts
→ KBO실시간스코어-macOS
```

GitHub의 Artifact는 자동으로 ZIP 형식으로 제공됩니다.

현재 워크플로에 따라 ZIP 안에 앱 보존용 ZIP이 한 번 더 들어 있을 수 있습니다.

```text
GitHub Artifact ZIP
└─ KBO실시간스코어-macOS.zip
   └─ KBO실시간스코어.app
```

이 경우 압축을 두 번 풀어야 최종 `.app` 파일이 나옵니다.

```text
KBO실시간스코어.app
```

이 앱은 Apple 개발자 인증서로 서명되거나 공증된 정식 배포본이 아닌 테스트 빌드입니다.

macOS에서 실행이 차단될 수 있으므로 개발과 기능 테스트에는 다음 방식을 권장합니다.

```bash
python app.py
```

빌드된 `.app`을 실행해야 하는 경우 Finder에서 다음 방식으로 시도할 수 있습니다.

```text
KBO실시간스코어.app 우클릭
→ 열기
→ 열기
```

신뢰할 수 있는 직접 빌드한 파일인 경우에만 검역 속성을 제거할 수 있습니다.

```bash
xattr -dr com.apple.quarantine "/앱이/있는/경로/KBO실시간스코어.app"
```

이후 앱을 실행합니다.

```bash
open "/앱이/있는/경로/KBO실시간스코어.app"
```

앱이 실행되지 않을 경우 내부 실행 파일을 터미널에서 직접 실행하면 오류를 확인할 수 있습니다.

```bash
"/앱이/있는/경로/KBO실시간스코어.app/Contents/MacOS/KBO실시간스코어"
```

---

## macOS에서 자주 발생하는 문제

### `ModuleNotFoundError` 오류

가상환경이 활성화되지 않았거나 필요한 패키지가 설치되지 않은 경우입니다.

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

### `python: command not found` 오류

`python` 대신 `python3`를 사용합니다.

```bash
python3 app.py
```

가상환경을 활성화한 뒤에는 일반적으로 `python` 명령을 사용할 수 있습니다.

### `No such file or directory` 오류

터미널이 프로젝트 폴더에 있지 않거나 파일 경로가 잘못된 경우입니다.

현재 위치를 확인합니다.

```bash
pwd
```

현재 폴더의 파일을 확인합니다.

```bash
ls -la
```

`app.py`가 보이지 않으면 프로젝트 폴더로 다시 이동합니다.

```bash
cd ~/Downloads/kbo-live-score-overlay
```

### 앱 창을 숨긴 뒤 다시 표시할 수 없는 경우

macOS 메뉴 막대에서 앱 아이콘을 찾습니다.

메뉴 막대 아이콘을 클릭한 뒤 다음 메뉴를 선택합니다.

```text
오버레이 표시
```

메뉴 막대 아이콘이 보이지 않으면 터미널에서 실행 중인 프로그램을 종료한 뒤 다시 실행합니다.

```text
Control + C
```

그다음:

```bash
python app.py
```

### 설정을 완전히 초기화하고 싶은 경우

프로그램을 종료한 뒤 다음 파일을 삭제합니다.

```bash
rm -f config/config.json
```

다시 실행합니다.

```bash
python app.py
```

---

## macOS 권장 실행 방식 요약

처음 실행:

```bash
cd ~/Downloads/kbo-live-score-overlay
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python app.py
```

두 번째 실행부터:

```bash
cd ~/Downloads/kbo-live-score-overlay
source .venv/bin/activate
python app.py
```

설정 초기화:

```bash
rm -f config/config.json
```

최신 코드 받기:

```bash
git pull
```