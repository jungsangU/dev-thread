# 전체 요구사항 구현·검증 추적 (0.2.0)

2026-12-21 확정 [제품 요구사항](product-requirements.md)과 기존 계약을 기준으로 한다. 원래 상태는 [0.1.0 이력](history/coverage-0.1.md)에 보존한다. 구현 상태와 검증 상태는 독립적으로 판단한다. 아래 17개 요구사항 묶음은 구현 범위를, 다음 표 57개 검증 시나리오는 검증 범위를 집계한다. 실측되지 않은 Agent·플랫폼·운영 환경은 미검증이다.

| ID | 요구사항 및 공식 계약 | 구현 위치 | 구현 상태 | 검증 및 남은 조건 |
|---|---|---|---|---|
| DT-F01 | 제품 철학, Native 직접·관리 개발 (§3–5) | `native.py`, `install.py`, `scripts/install.py` | IMPLEMENTED | 설치 및 직접·관리 Core 동작 확인, 실제 Agent E2E 미검증 |
| DT-F02 | 초기화·Brownfield·Context 재사용 (§6) | `context.py`, `native.py` | IMPLEMENTED | 영역별 지문, 재사용, 무관 HEAD 변경 테스트, 실제 신규 세션 의미 분석 미검증 |
| DT-F03 | 작업 등록·검색·실행·재개·인계 (§7) | `core.py`, `cli.py`, `native.py` | IMPLEMENTED | Core lifecycle·타인 수정 제한, Native 실행 미검증 |
| DT-F04 | 병렬 선택과 사전 분석 (§8) | `parallel.py`, `native.py`, `views.py` | IMPLEMENTED | 범위·의존성 확인, 실제 Agent 병렬 실행 미검증 |
| DT-D01 | 다중 프로젝트 관리 (§9, team.md) | `team_registry.py`, `team_server.py`, `web/team.js` | IMPLEMENTED | 실제 HTTP 격리·브라우저 프로젝트 전환 확인 |
| DT-D02 | Git 원본과 활동 결합 (§10, team.md) | `team_registry.py`, `team_connection.py`, `activity.py` | IMPLEMENTED | bare Git 조회 및 연결, 외부 호스팅 검증 대기 |
| DT-D03 | 개인 인증·키 분리 (§11, team.md) | `team_registry.py`, `team_server.py` | IMPLEMENTED | 발행 키 격리, 중복 username, 키 폐기 확인 |
| DT-D04 | 관리자·개발자 권한 (§12) | `team_server.py`, `team_registry.py` | IMPLEMENTED | 프로젝트 접근·타인 작업 변경 차단, 실제 관리자 화면 |
| DT-D05 | Local/Git/Team 저장·전환·백업 (§13) | `core.py`, `migration.py`, `team_store.py`, `team_migration.py`, `team_registry.py` | IMPLEMENTED | 저장소별 lifecycle·파일 백업·복구·전환, 운영 다중 PC cutover 미검증 |
| DT-D06 | 장애 복구·중복 방지 (§14) | `core.py`, `team_store.py`, `activity.py`, `views.py` | IMPLEMENTED | 오프라인 품질·완료·응답 유실 재조정, 실네트워크 중단 미검증 |
| DT-D07 | Git 게시·통합·Squash/Rebase (§15) | `integration.py` | IMPLEMENTED | SHA 및 Squash 대상 검증, 실제 Rebase 및 복수 Work 트레일러도 통과 |
| DT-D08 | 생명주기·후속 관계 (§16) | `relations.py`, `core.py`, `parallel.py`, 웹 | IMPLEMENTED | 참조 무결성·순환·이력 보존 테스트 |
| DT-D09 | 버전·배포·업데이트 (§17, versions.md) | `__init__.py`, `native.py`, `scripts/install.py`, `scripts/build-offline.py`, `Dockerfile` | IMPLEMENTED | macOS 설치·업데이트, Windows/Linux/WSL 및 Docker 운영 미검증 |
| DT-F05 | Local Monitor (§18) | `observation.py`, `views.py`, `web/monitor.*` | IMPLEMENTED | 양쪽 로그 형식, 실제 브라우저, 실제 양쪽 Agent 동시 세션 미검증 |
| DT-F06 | Team 화면·원본 디자인 (§19) | `web/team.*`, `team_server.py`, 패키지 그래픽 | IMPLEMENTED | 실제 브라우저 화면·프로젝트 전환·작업 등록, 관측 캐릭터 애니메이션 실측 대기 |
| DT-F07 | 품질·완료 (§20) | `core.py`, `integration.py` | IMPLEMENTED | 테스트 실패·변경 후 무효화·게시 및 통합 분리 |
| DT-F08 | 보안·데이터 최소화 (§21) | `activity.py`, `dashboard.py`, `team_server.py`, `core.py` | IMPLEMENTED | 인증, API 접근, 경로 보호, 원본 보호, 운영 TLS 미검증 |

구현 상태는 기능 경로 제공을 기준으로 17/17이다. 기존 Git Work Store 클라이언트는 관리 브랜치 직접 쓰기 능력이 있으므로 저장소 전환 전 모든 참여 PC가 0.2 이상인지 확인해야 한다. 과거 개발 내역의 실행 기준 Commit이 없는 경우 변경 내용 동일성은 미확인으로 유지한다.

## 통합 시나리오 검증 (§22)

PASS는 실제 테스트 또는 브라우저로 해당 시나리오를 통과한 경우다. PARTIAL은 일부 경로만 확인된 경우이며, NOT_VERIFIED는 실제 해당 환경 실행 근거가 없는 경우다.

| ID | 시나리오 | 검증 | 근거 또는 남은 환경 |
|---|---|---|---|
| V01 | 신규 설치 | PASS | installation |
| V02 | 기존 설치 업데이트 | PASS | installation |
| V03 | 설치 실패 복구 | PARTIAL | 실패 보호 테스트, 백업 롤백 I/O 장애 주입 미수행 |
| V04 | 기존 사용자 설정 보호 | PASS | installation/core |
| V05 | Core/Skill 호환 | PARTIAL | 버전 manifest 및 Skill 검사, 불일치 전용 E2E 미수행 |
| V06 | 플랫폼별 설치·실행 | PARTIAL | macOS 확인, Windows/Linux/WSL 환경 없음 |
| V07 | 오프라인 설치 | PASS | clean bundled wheelhouse 설치 |
| V08 | Team Docker 실행 | NOT_VERIFIED | Docker 운영 환경 미실행 |
| V09 | Greenfield 초기화 | PASS | core |
| V10 | Brownfield 초기 분석 | PARTIAL | context 후보·근거 저장, 실제 Agent 분석 미검증 |
| V11 | 기존 Context 재사용 | PASS | product extensions |
| V12 | 신규 세션 Context 재사용 | NOT_VERIFIED | 실제 Agent 신규 세션 |
| V13 | 변경 기반 Context 갱신 | PASS | completion contracts |
| V14 | Codex Native Skill 실행 | NOT_VERIFIED | 파일시스템 제약 |
| V15 | Claude Code Native Skill 실행 | NOT_VERIFIED | 인증 제약 |
| V16 | 등록 및 조회 | PASS | core/local/team |
| V17 | 단일 작업 실행 | PASS | Core claim·실행·품질·완료 |
| V18 | 복수 작업 실행 | PARTIAL | 복수 선택·사전 분석, 실제 Native 실행 미검증 |
| V19 | 전체 대기 작업 실행 | PARTIAL | 전체 선택·사전 분석, 실제 Native 실행 미검증 |
| V20 | 직접 개발 | PASS | 직접 초기화 및 로그 분류 |
| V21 | 소유권 충돌 | PASS | core/local/team |
| V22 | 재개 및 인계 | PASS | core |
| V23 | 관계 등록 | PASS | team registry |
| V24 | 후속 작업 생성 | PARTIAL | 관계 저장, 실제 자연어 후속 식별 미검증 |
| V25 | Local Store | PASS | local work |
| V26 | Git Store | PASS | core |
| V27 | Team Store | PASS | 실제 HTTP 및 파일 저장 |
| V28 | 저장소 마이그레이션 | PASS | Local→Git/Team, Team↔Git, Git/Team→Local 테스트 |
| V29 | 동시 수정 충돌 | PASS | core/local/team |
| V30 | 마이그레이션 실패 복구 | PARTIAL | Local→Git 응답 유실 확인, 모든 서버 cutover 장애 지점 미주입 |
| V31 | 독립 작업 병렬 실행 | NOT_VERIFIED | 실제 복수 Native Agent 환경 |
| V32 | 중복 파일 사전 감지 | PASS | parallel preview |
| V33 | 작업 의존성 분석 | PASS | 관계 및 parallel preview |
| V34 | 실행 중 범위 변경 | PARTIAL | 수정·재검토 계약, 실제 Agent 작업 확대 미검증 |
| V35 | 테스트 실패 처리 | PASS | core |
| V36 | 작업 완료 처리 | PASS | core/local/team |
| V37 | Git 게시 및 통합 | PASS | completion contracts |
| V38 | Squash Merge 추적 | PASS | 실제 Git squash·대상 검사 |
| V39 | Rebase 추적 | PASS | 실제 Git rebase·대상 검사 |
| V40 | 복수 Work와 단일 Commit | PASS | 동일 Commit의 두 UUID 개별 통합 검증 |
| V41 | 실제 Agent 세션 관측 | PARTIAL | Native 형식 로그 fixture, 실제 활성 Agent E2E 미검증 |
| V42 | 세션 시작 및 종료 | PARTIAL | 로그·프로세스 fixture, 실제 양쪽 Agent 미검증 |
| V43 | 직접/관리 개발 구분 | PASS | product extensions |
| V44 | 실제 활동 이벤트 반영 | PARTIAL | 관측 구조·HTTP 전달 테스트, 실제 Agent 세션 미검증 |
| V45 | 다중 프로젝트 등록·전환 | PASS | 실제 HTTP·브라우저 |
| V46 | 프로젝트별 데이터 격리 | PASS | 실제 HTTP |
| V47 | 개발자 인증 | PASS | 실제 HTTP |
| V48 | 관리자/개발자 권한 | PASS | 실제 HTTP·관리 화면 |
| V49 | Team 원격 웹 접근 | PARTIAL | loopback 실제 동작, 외부 HTTPS 운영 미검증 |
| V50 | Team 등록·수정 | PASS | 실제 HTTP·브라우저 |
| V51 | 다중 PC 활동 발행 | PARTIAL | 독립 사용자 클라이언트, 실제 물리적 다중 PC 미검증 |
| V52 | Git 미연결 협업 | PASS | 실제 두 로컬 앱과 Team HTTP |
| V53 | 연결 장애 및 복구 | PASS | Git 오프라인·Team 응답 유실 복구 |
| V54 | 중복 이벤트 처리 | PASS | Presence snapshot·sanitize |
| V55 | 키 폐기 및 재발급 | PASS | 폐기 후 재발급된 키와 기존 키 접근 확인 |
| V56 | 반응형 동작 | PASS | 실제 데스크톱 1280px 및 모바일 390px 화면 확인 |
| V57 | 실제 데이터 기반 애니메이션 | PARTIAL | 실제 화면 및 이벤트 값 수집, 관측 캐릭터 이동 E2E 미검증 |

기존 A/B/C/D 비교 및 토큰·시간·품질·비용 Dogfooding은 동일 실제 Agent 환경 없이 측정하지 않았다. 검증 완료율은 37/57 = 64.9%이며 미측정 효율성 비교는 별도 상태로 남긴다. 검증 결과의 상세 기록은 [validation.md](validation.md)를 참조한다.
