# DevThread 0.2.0 검증 기록

2026-12-21, macOS/Python 3.11.2. 기존 0.1.0 기록은 [history/validation-0.1.md](history/validation-0.1.md)에 보존한다. 현재 요구사항 목록과 시나리오별 상태의 원본은 [coverage.md](coverage.md)다.

## 실행 결과

- 실제 전 기능 회귀 테스트 및 신규 저장소·관계·Git 통합·Team 인증 테스트를 실행했다. 최신 전체 회귀 실행은 81/81 PASS (155.843초)였다. 이후 기능 Context 연결 및 마이그레이션 경로 변경은 해당 통합 테스트를 재실행했다. 실행 기록은 `tests/reports/devthread-0.2.0-unit.txt`를 사용한다.
- 실제 HTTP Team 서버에서 다중 프로젝트 격리, 두 참여 사용자, Work Board와 Agent의 같은 공식 파일 저장소, Revision 및 타인 작업 수정 제한, 키 폐기/재발급, 로컬 내역 이관과 백업 복구, Git↔Team 및 공유→Local 전환을 확인했다.
- Git의 실제 Squash Merge와 Rebase 후 변경 비교, 하나의 Commit에 둘 이상의 Work UUID가 연결되는 경우, 대상 브랜치의 실제 검사 결과를 확인했다.
- Team 완료 요청은 실제 서버에 저장된 직후 응답 유실을 발생시켰고, 로컬 outbox와 저널 해소 이후 Revision이 한 번만 증가함을 확인했다.
- 실제 in-app 브라우저에서 Monitor 야간 Office 및 Team 주간 Office를 렌더링하고, 프로젝트 전환, 관리자 화면, 작업 등록 및 요약 갱신을 수행했다. 데스크톱 1280px과 모바일 390px에서 두 화면을 확인했다. 테스트 전용 프로젝트의 실제 HTTP API를 사용했다. 활성 Agent 관측이 없는 상태에서 캐릭터나 가짜 진행 상황을 생성하지 않았다.
- SpecThread 원본의 배경 및 캐릭터 6개 파일은 `cmp`로 정확히 일치하는 것을 확인했다. 원본 저장소의 기존 수정 내역은 보존했다.
- Core와 PyYAML pure-Python wheel을 만들고 새 임시 앱과 전용 가상환경에 `PIP_NO_INDEX=1` 오프라인 설치했다. 버전 0.2.0, `doctor` 성공 및 양쪽 Native Skill 설치 파일을 확인했다.
- Python compileall, JavaScript 문법 검사 및 Git diff 공백 검사를 수행했다.

## 미검증 환경

Codex와 Claude Code의 실제 신규 세션 Natural Language → Skill → 개발 → 완료 E2E, 실물 여러 PC 연결과 원격 HTTPS 운영, Windows/Linux/WSL 설치, Docker 실행, 복수 Agent 독립 작업 실행, 실제 Agent 로그 기반 캐릭터 이동 전 과정은 현재 검증하지 못했다. 로컬 브라우저·HTTP·로그 fixture 확인을 해당 운영 환경의 검증과 동일시하지 않는다. 실제 생산성 비교, 토큰 절감률, 비용, 품질 비교는 동일한 실환경 측정이 없어 결과를 만들지 않았다.

구현 상태와 57개 시나리오의 검증 집계는 coverage.md를 따른다. 모든 테스트가 통과해도 미검증 환경의 운영 수용 조건은 별도로 남는다.
