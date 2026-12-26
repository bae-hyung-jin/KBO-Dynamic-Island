# KBO 구독 캘린더

KBO 일정을 캘린더 앱에서 구독할 수 있는 파일입니다. 6시간마다 일정 변경, 취소, 경기 결과를 확인해 반영합니다.

아래 주소를 캘린더 앱의 **구독 캘린더 추가**에 붙여 넣으세요.

| 구단 | 구독 주소 |
|---|---|
| 전체 | `https://raw.githubusercontent.com/bae-hyung-jin/KBO-Dynamic-Island/main/calendar/calendars/all.ics` |
| 한화 | `https://raw.githubusercontent.com/bae-hyung-jin/KBO-Dynamic-Island/main/calendar/calendars/hanwha.ics` |
| KIA | `https://raw.githubusercontent.com/bae-hyung-jin/KBO-Dynamic-Island/main/calendar/calendars/kia.ics` |
| LG | `https://raw.githubusercontent.com/bae-hyung-jin/KBO-Dynamic-Island/main/calendar/calendars/lg.ics` |
| 롯데 | `https://raw.githubusercontent.com/bae-hyung-jin/KBO-Dynamic-Island/main/calendar/calendars/lotte.ics` |
| NC | `https://raw.githubusercontent.com/bae-hyung-jin/KBO-Dynamic-Island/main/calendar/calendars/nc.ics` |
| 두산 | `https://raw.githubusercontent.com/bae-hyung-jin/KBO-Dynamic-Island/main/calendar/calendars/doosan.ics` |
| SSG | `https://raw.githubusercontent.com/bae-hyung-jin/KBO-Dynamic-Island/main/calendar/calendars/ssg.ics` |
| 삼성 | `https://raw.githubusercontent.com/bae-hyung-jin/KBO-Dynamic-Island/main/calendar/calendars/samsung.ics` |
| 키움 | `https://raw.githubusercontent.com/bae-hyung-jin/KBO-Dynamic-Island/main/calendar/calendars/kiwoom.ics` |
| KT | `https://raw.githubusercontent.com/bae-hyung-jin/KBO-Dynamic-Island/main/calendar/calendars/kt.ics` |

- 캘린더 앱에 반영되기까지 몇 시간에서 하루쯤 걸릴 수 있습니다.
- 네이버 스포츠의 비공식 API를 사용하는 개인 프로젝트이며, KBO나 네이버와 관련이 없습니다.

## 만드는 방법

`build_calendar.py`가 일정을 받아 `calendars` 폴더에 `.ics` 파일을 만들고, `update.sh`가 바뀐 내용을 GitHub에 올립니다. 추가 패키지 없이 Python 3.9 이상에서 실행됩니다.

```bash
python3 build_calendar.py calendars
```
