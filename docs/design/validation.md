# 구현·실제 검증 상태

2026-12-15 / DevThread 0.1.0 / macOS, Python 3.11.

**Phase 1 전체 실사용 판정: NOT_APPLICABLE.** Core 결정적 기능은 구현·검증했으나 실제 Codex·Claude Code의 자연어 등록/실행 종단간 검증이 완료되지 않았다. 이를 완료로 간주해 후속 Phase를 자동 구현하거나 Dogfooding 완료를 주장하지 않는다.

## 실제 실행

| 검증 | 결과와 근거 |
| --- | --- |
| 최종 Core 통합 테스트 | 31/31 PASS, 76.022초. [실행 로그](../../tests/reports/phase1-unit.txt) |
| 독립 패키지 설치 | Python 3.11 venv에 editable install 성공, .venv/bin/devthread --version → 0.1.0 |
| 정적 확인 | src/tests compileall 통과. 문서 내부 링크 점검 |
| Codex CLI | 설치 버전 0.172.0. 실제 등록 smoke 시 exit 1, 실행 환경이 파일시스템 접근 거부. 등록 0건, NOT_VERIFIED |
| Claude Code CLI | 설치 버전 2.1.346. 실제 등록 smoke 시 exit 1, 인증 이용 불가. 등록 0건, NOT_VERIFIED |
| 원본 보호 | 기존 SpecThread 6,547개 파일 해시 변경 없음, Git status·HEAD 동일. [비교 결과](../../tests/reports/source-protection.json) |
| 원격 공개·태그·릴리즈 | 수행하지 않음. 새 저장소 원격 미등록, 제품 소스 Commit 미수행 |

네이티브 smoke는 설정된 CLI의 보통 권한으로 임시 프로젝트에서 실행했다. 승인/Hook 신뢰를 우회하지 않았다. 버전 출력은 확인했지만 실제 등록이 성공한 것으로 표시하지 않는다. [결과](../../tests/reports/native-smoke.json)와 재현 스크립트 tests/native_smoke.py를 남겼다. 단순 등록만을 확인하는 smoke이며, 통과하더라도 실제 개발·재개·검사·완료 E2E는 추가 확인해야 한다.

원본 보호 해시는 .git 내부와 기존 tests/reports 내용을 제외했다. 기존 reports는 열람하지 않았다. 변경/미추적 파일 목록은 Git status 비교에 포함했다. 기존 SpecThread에서 쓰기·설치·테스트·Commit·Push는 수행하지 않았다.

## 통과한 테스트 범위

31개는 임시 bare remote와 Alice/Bob의 별도 Clone에서 실제 Git을 사용한 테스트다. 모델/Agent 응답을 성공 fixture로 대체하지 않았다. 네트워크 단절·원격 Push 거절은 실제 로컬 원격의 이동·서버 Hook으로 주입했고, 수락 응답 유실·확인 불가 상황은 Git 호출 결과를 대체해 재현했다.

- 등록만 수행·다른 Clone 조회, UUIDv7 1,000개와 입력 스키마·중복 키.
- staged/unstaged/untracked·source Index·HEAD·Git 설정 보존.
- 동일 작업 동시 claim 한 명만 성공, 서로 다른 작업 경쟁 시 모두 보존.
- Owner·session 검증, 명시적 재개, Suspended, 코드 없는 반환.
- 코드 변경 후 반환 거부, 재개 후에도 최초 claim의 변경 기준 보존.
- 검사 미실행·실패·stale·검사 중 변경·요구사항 변경 시 완료 차단.
- Completed와 소스 공유/통합 구분, 종료 작업 불변.
- Sync 실패 claim 차단·캐시 조회·Push 거절·응답 유실 확인·미확정 결과 resolve.
- 오프라인 완료 outbox와 복구 flush.
- 기존 Agent 지침 보존·제거, 관리 블록의 사용자 수정 보존, 기존 init 재사용.
- 공유 결과에서 터미널 출력·절대경로 제외.
- 실제 게시된 source commit 확인 후 handoff 및 수신자의 동일 commit checkout 후 accept.
- 미커밋 handoff 차단, 문자열을 실제 정지 확인 boolean으로 오인하지 않음.
- 공유 Work branch 삭제 감지, 공유 미허용 Direct 초기화, 빈 Git Greenfield, JSON stdin CLI 등록.

## 구현 범위와 미검증

| 요구 영역 | 현재 상태 |
| --- | --- |
| 독립 저장소·최소 CLI·Work·Owner·Revision·공유 브랜치 | IMPLEMENTED / 결정적 테스트 PASS |
| 검사 실행·입력 식별·완료 방어·결과·반환/인계·outbox | IMPLEMENTED / 결정적 테스트 PASS |
| Codex·Claude 지침 연동·보존·제거 | IMPLEMENTED / 파일·CLI 테스트 PASS, 네이티브 동작 미확인 |
| 실제 원격 호스팅·여러 물리 PC·권한/보호 브랜치·실네트워크 | NOT_VERIFIED; 로컬 bare remote/Clone과 구분 |
| 네이티브 자연어 개발 전체 흐름·세션 재시작 | NOT_VERIFIED; 실행 환경·인증 해소 후 수행 |
| Brownfield 의미 Discovery·Project Context·Delta Sync | Phase 2, NOT_IMPLEMENTED |
| 복수/전체 선택·의미 충돌 분석 결과 저장·통합 검증 | Phase 3, NOT_IMPLEMENTED |
| 실제 세션 자동 관측·토큰·픽셀 Monitor | Phase 4, NOT_IMPLEMENTED |
| Team·Office·인증·실시간 이벤트 | Phase 5, NOT_IMPLEMENTED |
| 모델별 비용·품질·생산성 비교 | Phase 6, NOT_MEASURED |

## 남은 제한과 다음 순서

현재 source checks는 config의 실제 명령 집합에 의존한다. 외부 환경·ignored 파일·검사 중 변경 후 원복까지 자동 증명하지 않는다. 미커밋 코드는 실제 파일 해시로 확인하며 현재 디렉터리의 변경을 특정 Agent가 만들었다고 귀속하지 않는다. 병렬 사전 의미 검토는 Agent 지침 책임이며 Core 의미 분석 엔진은 없다.

POSIX 파일 잠금으로 구현되어 Windows 실행은 미지원이다. 같은 user.name을 쓰는 다른 사람을 구분하지 않는다. 명시적 resume으로 이전 실행권을 바꿔도 오프라인 구 Agent의 source 쓰기를 원격 중지하지 못한다. 자동 감시·분산 Lock·lease는 없다.

다음은 접근 가능한 보통 터미널과 인증된 각 Agent에서 자연어 등록→등록만 수행 확인→단일 claim→구현→필수 검사→완료→재개/오류를 검증하는 것이다. 그 결과까지 충족한 뒤 Phase 1 실사용을 판정하고, 후속 작업을 실제 Work Record로 등록해 Dogfooding한다. 현재는 Phase 2 이후 제품 코드를 구현하지 않았다.
