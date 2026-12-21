# 출처와 재사용

DevThread Core·지침·테스트는 독립 작성했다. 자산 분석과 제품 설계 의도는 docs/design/foundation-review.md에 기록했다.

## SpecThread 디자인

2026-12-15 사용자가 SpecThread(https://github.com/jungsangU/spec-thread)를 원천으로 확인하고 디자인 요소만 가져오도록 지시했다. 이전의 그래픽 재사용 보류를 대체한다. 기준은 commit 60c81ecd25a977cfa9bed247e4246fd3c69a4f11이다. DevThread 화면은 기존 SpecThread 자산과 디자인 계약을 사용하되 각각의 정보와 동작을 DevThread 설계에 맞춰 구성한다. 2026-12-21 사용자 지시로 원본 배경·캐릭터·색상을 복원했다.

| src/devthread/web/ | 원본 | 변경 | SHA-256 |
| --- | --- | --- | --- |
| office-night.webp | monitor/specthread_monitor/ui/office-night.webp | 원본 동일 | eb54e4232aba3a6b1018a63f5f82a3a5cd43e9ec12864798408aca4a6f6c95b9 |
| office-characters.webp | monitor/specthread_monitor/ui/office-characters.webp | 원본 동일 | b2e8d8af2b2aca712bc551b4808d842590e03ad7a3b24a8b6393089e3b559946 |
| office-day.png | team/frontend/public/office-day.png | 원본 동일 | 4efbd3021ef266398f91b43e995231e19eb1da8cfefd805ef5a61a27213e86bc |
| office-sprites.webp | team/frontend/public/office-sprites.webp | 원본 동일 | 1332f6dcda1134b6f625cc3a49c4d43517bed0b4922416edfb64222f6fd7c0b8 |
| office-sprites-bob.webp | team/frontend/public/office-sprites-bob.webp | 원본 동일 | ec7becbaffec957160789beb631ef1005d6e1c583f683eb781f2a6b94aca3713 |
| office-sprites-curls.webp | team/frontend/public/office-sprites-curls.webp | 원본 동일 | 67a49895662b0d33966c57098f9c2a23c4ad33966f8fb335edd08f4a8f909414 |

team.js의 캐릭터 시트 처리(배경 제거, 옷 색 구분, 발 위치)와 사무실 좌석 좌표는 team/frontend/src/office.tsx에서 옮겼다. SpecThread 저장소에는 라이선스 파일과 이미지 제작 출처 기록이 없다. 공개 배포 라이선스를 정할 때 이미지의 제작 방법과 권리를 별도로 확인한다.

## 그 밖의 의존성

런타임 의존성 PyYAML 및 개발/배포 도구 setuptools는 각 배포본의 라이선스를 따른다. 이 저장소는 해당 의존성 소스를 vendoring하지 않는다.

이 제품의 공개 라이선스는 아직 선택하지 않았다. 임의로 공개 라이선스나 제3자 자산에 대한 권한을 부여하지 않는다. 원격 공개·릴리즈·태그는 수행하지 않았다.
