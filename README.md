# KBO 실시간 스코어 오버레이

네이버 스포츠 경기 데이터를 이용해 어제와 오늘의 KBO 경기 정보를 화면 상단 오버레이로 표시하는 PyQt5 애플리케이션입니다.

## 주요 기능

- 어제와 오늘의 KBO 경기 선택
- 기본 응원 구단 저장
- 다음 실행 시 저장 구단의 오늘 경기 자동 선택, 오늘 경기가 없으면 어제 경기 선택
- 경기전, 경기중, 경기종료, 경기취소, 서스펜디드 상태 표시
- 예정 시작 시각 전 API가 이닝 값을 반환해도 경기전으로 보정
- 경기중 20초 간격 갱신
- 경기종료 또는 경기취소 후 API 갱신 정지
- GUI 버튼으로 경기 변경, 위치 초기화, 숨기기, 종료
- 시스템 트레이에서 오버레이 다시 표시
- 오버레이 위치와 기본 구단을 `config/config.json`에 저장
- 점수 영역 클릭 시 네이버 경기 페이지 열기

## 조작법

- 점수 영역 좌클릭: 현재 경기 페이지 열기
- 오버레이 빈 영역 우클릭 드래그: 위치 이동
- 경기 변경 버튼: 다른 경기 선택
- 위치 초기화 버튼: 화면 상단 중앙으로 이동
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

설정을 초기화하려면 `config/config.json`을 삭제하면 됩니다.

## 주의사항

- 이 프로젝트는 네이버 스포츠의 비공식 API 응답 구조에 의존합니다. API 구조가 변경되면 일부 기능이 동작하지 않을 수 있습니다.
- 팀 로고나 KBO 공식 이미지는 저장소에 포함하지 않았습니다.
- Windows SmartScreen 또는 백신이 개인이 빌드한 서명 없는 EXE에 경고를 표시할 수 있습니다.

## 개발 상태

현재 버전은 v2 베타입니다. macOS에서 공통 UI와 API 코드를 개발하고, Windows에서 EXE와 시스템 트레이 동작을 최종 테스트하는 흐름을 권장합니다.
