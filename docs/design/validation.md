# 구현·실제 검증 상태

2026-12-15 / DevThread 0.1.0 / macOS, Python 3.11.

**Phase 1 전체 실사용 판정: NOT_APPLICABLE.** Core 결정적 기능은 구현·검증했으나 실제 Codex·Claude Code의 자연어 등록/실행 종단간 검증이 완료되지 않았다. 사용자 후속 지시에 따라 구현과 검증은 지시서 전체를 대상으로 이어가며, Dogfooding과 전체 제품 완료는 실제 결과에 근거해 판정한다.

## SpecThread 설치 경험을 유지하는 보완

사용자가 설치 대상 경로 선택과 기존 SpecThread 경험을 유지하라고 정정했다. 앞서 제안한 ~/.local 전역 명령·셸 PATH 방식은 채택하지 않는다. 현재 경로는 배포 폴더의 `python3 devthread install` → 앱 프로젝트 경로·Agent·공유 선택·배치 위치 확인 → 전용 캐시 환경과 앱 내부 실행기 배치 → 앱에서 `./devthread init`이다. 업데이트는 `python3 devthread update`로 마지막 앱 경로를 확인한다.

설치기는 배포 원본, 적용 앱, 앱의 관리 파일과 캐시 실행 환경의 경로를 구분해 표시한다. 셸 설정·PATH는 수정하지 않는다. 앱 실행기는 Python을 고정하고 Agent 지침도 ./devthread를 사용하여 일반 터미널·새 Agent 세션에서 PATH나 활성 가상환경을 가정하지 않는다.

공백·한글 앱 경로에서 프로젝트 설치→PATH 없는 실행→업데이트→사용자 수정 실행기 보존→제거를 실제 검증했다. 대상 경로 선택·기억, 취소 시 무변경, 대화형/자동화 입력을 포함해 전체 38개 테스트가 통과했다. 설치 검증은 임시 앱/캐시 경로와 offline 의존 패키지 재사용으로 수행하므로 실제 깨끗한 PC의 온라인 다운로드 성공까지 의미하지 않는다. 초기 전역 설치기의 36개 검증은 당시 결과로 보존하며 현재 설치 계약의 근거로 확대하지 않는다.

## Git 미연결 로컬 자동 저장 보완

사용자 후속 요청에 따라 원격이 없거나 공유를 사용하지 않는 프로젝트는 Work를 .devthread/local/works/{uuid}.yaml에 자동 저장한다. Git 저장소 자체가 없는 폴더에서도 설치·등록·진행·검증·완료가 가능하며 설치기가 Git을 강제로 초기화하지 않는다. Work 응답에는 local/unshared를 표시한다. 기존 공유 프로젝트 장애의 자동 로컬 전환과 이후 원격 추가 시 자동 업로드는 하지 않는다.

전체 47개 테스트가 통과했다. 로컬 전용 검증 9개는 비Git 전체 lifecycle·재실행 복원·파일 권한, Git 원격 없는 프로젝트의 무네트워크 저장, 나중에 원격 연결해도 내역 유지, 기존 공유 프로젝트 원격 삭제 시 fallback 차단, 동시 claim Revision 충돌, 검사 실패 완료 차단, 관리 내역 변경과 검증 입력 분리, Git 이름 없는 OS 사용자 식별, 실제 CLI 등록을 포함한다. 설치 테스트에서도 일반 폴더에 Git을 생성하지 않고 프로젝트 실행기로 로컬 작업을 저장하는 흐름을 실제 확인했다.

이전 검증 중 원격이 없을 때 관리 개발을 막던 계약은 이 사용자 변경으로 대체됐다. 공유 모드의 fetch/push·Owner·Revision·outbox·소스 Index 보호 검증은 계속 통과했다. 원격 연결/업로드 및 네이티브 Agent의 기존 미검증은 그대로 남아 있다.

## 실제 실행

| 검증 | 결과와 근거 |
| --- | --- |
| 로컬 자동 저장 도입 시 회귀 테스트 | 47/47 PASS, 87.735초. 기존 38개와 로컬 자동 저장 9개. [최신 실행 로그](../../tests/reports/local-work-unit.txt) |
| 독립 패키지 설치 | Python 3.11 venv에 editable install 성공, .venv/bin/devthread --version → 0.1.0 |
| 정적 확인 | src/tests compileall 통과. 문서 내부 링크 점검 |
| Codex CLI | 설치 버전 0.172.0. 실제 등록 smoke 시 exit 1, 실행 환경이 파일시스템 접근 거부. 등록 0건, NOT_VERIFIED |
| Claude Code CLI | 설치 버전 2.1.346. 실제 등록 smoke 시 exit 1, 인증 이용 불가. 등록 0건, NOT_VERIFIED |
| 원본 보호 | 기존 SpecThread 6,547개 파일 해시 변경 없음, Git status·HEAD 동일. [비교 결과](../../tests/reports/source-protection.json) |
| 원격·Commit·배포 | 초기 구현 이후 사용자 지시로 3f80643 커밋, 사용자가 GitHub Push 완료를 보고함. 로컬 origin 연결 확인. 태그·릴리즈 없음. 이번 간편 설치 변경은 로컬 수정 상태 |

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
| Monitor | 작업 기록 조회 구현. 실제 세션·토큰·픽셀 UI 미구현 |
| Team | 로컬 및 Git 작업 조회·등록·수정 구현. Office·인증·실시간 이벤트 미구현 |
| 모델별 비용·품질·생산성 비교 | Phase 6, NOT_MEASURED |

## 남은 제한과 다음 순서

현재 source checks는 config의 실제 명령 집합에 의존한다. 외부 환경·ignored 파일·검사 중 변경 후 원복까지 자동 증명하지 않는다. 미커밋 코드는 실제 파일 해시로 확인하며 현재 디렉터리의 변경을 특정 Agent가 만들었다고 귀속하지 않는다. 병렬 사전 의미 검토는 Agent 지침 책임이며 Core 의미 분석 엔진은 없다.

POSIX 파일 잠금으로 구현되어 Windows 실행은 미지원이다. 같은 user.name을 쓰는 다른 사람을 구분하지 않는다. 명시적 resume으로 이전 실행권을 바꿔도 오프라인 구 Agent의 source 쓰기를 원격 중지하지 못한다. 자동 감시·분산 Lock·lease는 없다.

Codex·Claude Code 자연어 흐름과 연속 Dogfooding은 실제 인증 환경에서 아직 검증하지 못했다. 이후 구현이 추가된 영역과 현재 빈 영역은 [전체 지시서 대응표](coverage.md)에 기록한다.


## 네이티브 스킬과 작업 조회

Core·설치·스킬·작업 조회 회귀 테스트 49개가 통과했다. 선택한 Agent의 프로젝트 경로에 dev-thread 스킬을 설치한다. 신규 설치와 이전 설치의 업데이트 및 제거에서 스킬 배치를 확인했다. 별도 검증으로 두 Agent 경로 및 사용자가 수정한 스킬이 보존되는 것을 확인했다. 실제 Codex·Claude Code 채팅에서 스킬 호출이 완료되는 종단간 검증은 아직 수행하지 못했다. Monitor는 저장된 로컬 작업을, Team은 별도 Clone에서 공유 작업을 조회한다. 실시간 Agent 관측, 토큰 수집, 픽셀 오피스와 Team 인증은 미구현이다.


## 전체 지시서 기준 확장 검증

- 52개 전체 회귀 테스트 통과. 이후 Context 저장 잠금과 Team 웹 요청 검증을 포함한 확장 대상 4개를 실행해 통과했다.
- 검증한 동작은 기존 문서 참조 재사용과 미커밋 변경 감지, 복수 작업의 등록 범위·의존성 사전 조회, 타 프로젝트 로그 제외 및 숫자 사용량 추출, Team 접근 토큰 확인과 Git 원격 Work Record 저장이다.
- 로컬 웹 리스너는 이 실행 환경에서 루프백 바인딩이 거부되었다. HTTP 요청 처리는 핸들러에 직접 입력해 검증했고 실제 브라우저 접속·렌더링은 미검증이다.
- SpecThread의 기준 HEAD와 작업 트리 상태를 이전 조사 기준과 비교해 동일함을 확인했다.

## Git 미연결 Team

전체 회귀 테스트 54개가 통과했다. Git이 없는 프로젝트에서 Agent가 기록한 작업을 Team CLI로 조회했다. 웹 요청 처리 테스트에서 로컬 Team이 작업을 등록하고 수정한 뒤 새 프로젝트 객체로 같은 YAML을 읽었다. 이전 Revision으로 다시 수정하면 충돌로 처리된다. 공유 Git Team 등록도 다시 확인했다. 이 실행 환경에서는 루프백 바인딩이 거부되어 실제 브라우저 접속 대신 인증된 요청 핸들러를 호출해 검증했다.

## 후속 전체 설계 구현 검증

- 전체 자동 회귀 60개 통과. 이후 변경에 대해 이관·이력·통합 품질·활동 인증 테스트 6개를 다시 실행해 모두 통과했다. 원격 이관의 UUID 충돌, Push 응답 유실 후 로컬 갱신 차단과 재개, 검증 커밋의 원격 포함 여부, 통합 tip의 별도 검사를 실제 임시 Git 원격으로 검증했다.
- 새 임시 폴더에 `python3 devthread install --agent none`으로 설치했다. 캐시 의존성을 사용하는 offline 모드에서 로컬 Monitor 및 Team CLI를 각각 실행하고 기존 Agent 지침이 생성되지 않은 것과 제거 성공을 확인했다. Dashboard JavaScript는 Node 구문 검사에 통과했다.
- Team 발행 토큰이 작업 조회에 거부되고 활동 이벤트만 전달하는 것을 요청 핸들러로 검증했다. 실제 브라우저와 여러 PC 전송 검증은 루프백 바인딩 제한 및 다중 PC 환경 부재로 수행하지 못했다.
- 실설치 CLI로 Native 등록 Smoke를 재시도했다. Codex는 파일 시스템 접근 제한, Claude Code는 인증 부재로 각각 종료 코드 1이며 등록 0건이다. 네이티브 초기화 및 실행, 브라운필드 재사용 실측, 교차 Agent 병렬 및 비교군 A/B/C/D 성과는 검증하거나 측정하지 못했다.
- SpecThread HEAD 및 기존 작업 트리 상태는 조사 기준과 동일하다. 현재 전체 판정은 INCOMPLETE / PARTIALLY_VERIFIED / NOT_APPLICABLE이며 구현 누락과 환경 제약은 [전체 추적표](coverage.md)에 기록했다.
