# Phase 1 현재 계약

## Work와 상태

등록은 title, requirements:{purpose,items:[문자열],acceptance:[문자열]}가 필요하다. scope는 아는 경우에만 제공한다. UUIDv7, created_by(user.name), created_at, revision:1, pending을 생성한다. Owner·가짜 실행 정보는 생성하지 않는다. UUID·등록 정보는 편집 명령으로 수정할 수 없다. 스키마 1을 지원하며 중복 키와 1 MiB 초과 입력을 거부한다.

Pending→In Progress는 claim, In Progress→Suspended는 suspend, 진행/보류→In Progress는 resume이다. 완료는 In Progress에서 유효한 필수 검사와 모든 완료 기준의 실제 근거를 요구한다. Completed·Cancelled는 종료 상태다. 수정 가능한 검사 오류는 In Progress를 유지한다.

Owner는 프로젝트 git config user.name이며 이름 변경은 명시적 handoff/accept로 처리한다. 별도 사용자 UUID가 없다. execution UUID는 실행 식별자이며 사용자 ID가 아니다.

| 명령 | JSON 입력 |
| --- | --- |
| add | title, requirements, 선택 scope |
| claim | session |
| resume | session, 이전 실행이 active이면 previous_stopped:true |
| suspend | session, reason |
| complete | session, summary, acceptance_evidence:[각 criterion의 근거] |
| cancel | reason, 진행/보류인 경우 previous_stopped:true |
| edit | 변경할 title/requirements/scope |
| return | previous_stopped:true, commit, ref:refs/heads/BRANCH, remaining; 코드 없는 경우 no_code:true |
| handoff | previous_stopped:true, commit, ref, remaining, to:수신 user.name |
| accept | session; 먼저 clean checkout과 handoff commit 일치 |

add를 제외한 위 변경에는 --revision N --stdin이 필요하다. expected Revision이 달라지면 자동 덮어쓰지 않는다. handoff 제안 중 Owner는 기존 개발자이며 accept 시에만 바뀐다. 코드 없는 반환의 fingerprint는 최초 claim 당시 기준을 resume 이후에도 보존한다.

## Git 공유

Work 전용 bare Git store와 GIT_INDEX_FILE을 사용한다. fetch/ls-remote→최신 레코드 검증→관리 tree/commit→일반 Push→원격 이력에서 commit 확인 순으로 수행한다. 원격 부모가 달라진 Push는 실패하고, 다른 작업 변경이면 최신 부모에서 제한 재시도한다. 동일 작업 revision 변경은 충돌로 반환한다. Force Push·일반 source checkout/pull/merge/rebase/stash/clean을 하지 않는다.

모든 mutation은 프로젝트 로컬 짧은 파일 잠금으로 store 갱신을 직렬화하고 fetch에는 별도 짧은 잠금을 사용한다. 서로 다른 Clone·PC의 경합은 원격 Git 갱신과 Revision으로 처리한다. 자동 장기 소유권 만료·Heartbeat가 없다.

Push 직전에 operation UUID·commit을 journal에 기록한다. 원격 이력에서 commit을 찾으면 수락을 확인한다. 응답이 유실되고 원격 조회도 불가능하면 UNRESOLVED이며 이후 동일 작업 mutation을 막는다. resolve로 수락·미관측을 구분한다. 이후 최신 레코드를 다시 읽어야 하며 이전 실행정보를 무조건 재사용하지 않는다.

오프라인은 신규 claim을 막는다. 기존 Owner는 캐시와 실제 로컬 입력으로 검사할 수 있다. offline complete는 검증된 로컬 결과를 outbox에 보존하고 status를 completion_pending_sync로 반환한다. 공유 Work가 Completed가 된 것은 아니다. flush는 원래 expected revision·현재 Owner·검증 대상과 요구사항을 재검사한다. Push 단계 이후 결과가 불확실하면 outbox 자동 재시도 대신 journal resolve가 우선이다.

작업 목록 기본은 최신 Sync이며 --cached를 사용하면 cached:true로 표시한다. 원격 이력이 비정상적으로 변경/삭제되면 쓰기를 중단한다. 서버 보호 설정 및 악의적인 직접 Git 변경까지 Core가 통제하지는 않는다.

## 품질과 공유 정보

config checks는 실제 실행 argv 배열의 필수 집합이다. quality run은 전체 집합을 실행하고 각 exit code와 시각·정의 해시·요구사항 해시·execution ID·입력 전후 fingerprint를 보존한다. 검사 stdout/stderr는 Runtime 로컬 파일에만 둔다. 공유 Work에는 원문 명령·출력·절대경로를 전송하지 않는다. 실행 명령의 원본은 프로젝트 config를 통해 확인할 수 있다.

fingerprint는 HEAD, 추적·미추적 비무시 파일의 실제 내용·실행 mode·삭제·심볼릭 링크 대상을 포함한다. 하위 모듈/디렉터리 입력은 UNKNOWN으로 차단한다. ignored 환경 입력·외부 서비스·환경 값까지 전부 증명하지 않는다. 별도 검증이 필요한 프로젝트는 checks에서 확인해야 한다. 동시 변경 후 원복까지 원자적으로 탐지한다고 보장하지 않는다.

complete는 필수 검사 성공·전후 fingerprint 일치·현재 fingerprint 일치·요구사항/실행/검사 정의 불변을 확인한다. acceptance_evidence는 Agent 의미 판단이며 Core 실행 결과와 별개다. 검증 결과를 사람이 임의 편집할 수 있는 로컬 환경에서 서명된 부인방지 증거라고 표현하지 않는다.

Development Completed만 Completed 상태로 기록한다. code_published:false, integrated:false가 기본이고 Work branch Push를 source 공개로 간주하지 않는다. 이 버전에는 공개/통합 상태를 자동 검증하여 true로 올리는 기능이 없다.

## 초기화·제거

init은 기존 Git 프로젝트에서 실행한다. 최초 Discovery·벡터 DB·전체 분석은 수행하지 않는다. 유효한 설치 manifest가 있으면 기존 정보를 재사용한다. 초기화가 프로젝트 Git을 자동 커밋하지 않는다. init은 공유를 허용한 경우 원격 Work 브랜치를 Sync한다. 연결 실패 시 work_connection.ready:false와 오류를 표시하며 신규 Managed 실행은 불가하다. 원격 저장소를 자동 생성하지 않는다.

변경된 사용자 관리 블록은 제거하지 않는다. 깨끗한 관리 블록은 제거하고 앞뒤 사용자 문장을 보존한다. config와 공유 이력·outbox는 제거 후에도 남는다. 전역 Agent 설정·Hook을 변경하지 않는다. Windows 잠금과 비Git 디렉터리 초기화는 현재 미지원이다.
