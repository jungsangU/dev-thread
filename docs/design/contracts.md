# Core Work·Context 계약 (0.2.0)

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

## 로컬 작업 자동 저장

원격 Git이 없거나 공유를 사용하지 않는 프로젝트에서는 Work를 `.devthread/local/works/{uuid}.yaml`에 자동 저장한다. Git 저장소가 없는 일반 폴더도 지원한다. 같은 UUID·상태·Owner·Revision·품질 계약으로 등록부터 완료까지 진행한다. 추가 저장 명령은 필요하지 않다.

config.work_storage의 local/git을 결정하여 보존한다. local 선택 후 원격을 추가해도 기존 내역을 숨기거나 자동 Push하지 않는다. 로컬 내역이 있으면 명시적 이관 전에 git 저장으로 바꾸는 것을 차단한다. 이관은 [이관 계약](completion-contracts.md)에 정의된 명령으로 수행한다. 기존 공유 프로젝트의 통신·인증 실패와 원격 삭제는 자동 로컬 전환 사유가 아니다.

로컬 갱신은 짧은 잠금과 expected Revision을 확인한 뒤 임시 파일→flush/fsync→atomic replace로 저장한다. 파일 권한은 0600이며 저장 실패는 성공으로 응답하지 않는다. .gitignore와 검증 입력 제외 규칙으로 로컬 내역·로그를 소스 변경과 구분한다. 응답은 storage:local/shared:false다.

Git user.name이 있으면 그대로 사용하고, 로컬 전용 환경에서 Git 이름이 없으면 현재 OS 사용자 이름을 사용한다. 이것을 인증된 Git/팀 계정으로 주장하지 않는다. 공유 환경의 Git 이름 요구는 유지한다. 로컬 반환은 파일을 보존하고 현재 fingerprint·남은 요구를 기록한다. 다른 개발자/PC로 인계하려면 공유 코드 계약이 필요하다.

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

Development Completed만 Completed 상태로 기록한다. code_published:false, integrated:false가 기본이고 Work branch Push를 source 공개로 간주하지 않는다. 0.2.0은 명시적 `work publish`와 `work integrate`로 원격 대상과 실제 품질 검증을 확인한다. 변경 동일성 비교와 선택적 Work UUID 참조 계약은 completion-contracts.md를 따른다.

## 설치 한 줄·실행 한 줄

SpecThread의 배포본→앱 선택→경로/내용 확인→전용 환경 준비→앱 연동→앱에서 실행 경험을 유지한다. 배포 폴더에서 `python3 devthread install` 한 줄로 시작하고, 설치 중 앱 경로·Agent·Work 공유와 실제 배치 위치를 안내한다. 선택한 앱 프로젝트의 Agent 채팅에서 Codex는 `$dev-thread init`, Claude Code는 `/dev-thread init`으로 시작한다. 스킬이 내부 `./devthread init`을 실행한다. 업데이트는 배포 폴더에서 `python3 devthread update`이며 마지막 앱 경로를 확인해 재사용한다.

제품 원본은 내려받은 배포본, Agent 지침·설정과 관리 실행 파일은 사용자가 선택한 앱 폴더, 전용 Python 환경은 ~/.cache/devthread/core-{source hash}/venv다. 캐시는 내부 실행환경이며 앱 설치 대상과 구분하여 표시한다. 다운로드/Clone 폴더를 앱으로 취급하지 않는다. PATH·셸 profile·전역 Python/Agent 설정을 변경하지 않는다. 가상환경·pip와 긴 실행기 경로는 사용자가 직접 다루지 않는다.

앱의 ./devthread는 해당 환경의 Python을 고정한 관리 명령이며 Agent Wrapper가 아니다. Agent 지침도 ./devthread를 사용한다. 기존 관리 실행 파일의 해시가 달라지면 사용자 변경으로 보고 보존한다. uninstall은 확인된 관리 실행 파일만 제거하며 캐시와 Work 데이터는 남긴다.

빈 앱 폴더와 비Git 폴더는 Git을 자동 생성하지 않고 로컬 Work 저장으로 초기화한다. 상위 저장소 내부의 하위 폴더는 별도 앱 루트로 오인하지 않고 중단한다. 공유 환경은 Git 사용자 이름을 요구하며 로컬 전용 환경은 OS 사용자 이름을 사용할 수 있다. 기존 프로젝트의 공유 정책과 지침은 재설치·업데이트 때 보존한다.

자동화용 --project/--agent/--share-work/--no-share-work/--yes를 제공한다. 대상이나 공유 권한을 자동 추측하지 않는다. 프로젝트 스킬은 Codex의 .agents/skills/dev-thread와 Claude Code의 .claude/skills/dev-thread에 선택 설치된다. 업데이트와 제거는 관리 파일의 해시로 사용자 수정을 보호한다.

## 초기화·제거

init은 Git 프로젝트 또는 일반 프로젝트 폴더에서 실행한다. 최초 Discovery·벡터 DB·전체 분석은 수행하지 않는다. 유효한 설치 manifest가 있으면 기존 정보를 재사용한다. 초기화가 프로젝트 Git을 자동 커밋하지 않는다. init은 git 저장일 때 원격 Work 브랜치를 Sync하고, local 저장일 때 자동 저장 위치를 표시한다. 연결 실패 시 work_connection.ready:false와 오류를 표시하며 신규 Managed 실행은 불가하다. 원격 저장소를 자동 생성하지 않는다.

변경된 사용자 관리 블록은 제거하지 않는다. 깨끗한 관리 블록은 제거하고 앞뒤 사용자 문장을 보존한다. config와 공유 이력·outbox는 제거 후에도 남는다. 전역 Agent 설정·Hook을 변경하지 않는다. Windows 잠금은 현재 미지원이다. 비Git 검증 입력은 로컬 Runtime과 의존 패키지 디렉터리를 제외한 실제 파일·심볼릭 링크를 기준으로 계산한다.


## Monitor와 Team의 작업 저장·조회

둘 다 프로젝트에 선택된 동일한 Work Store를 조회한다. Team의 등록과 수정도 그 저장소의 기존 Revision·Owner·상태 전이 검사를 거친다. 별도 Team 작업 DB나 복제 원본은 두지 않는다.

| 프로젝트 상태 | Team 조회·등록·수정 | 공유 상태 |
| --- | --- | --- |
| Git 원격 미연결, 공유 비활성, 또는 Git 없는 일반 폴더 | `.devthread/local/works/{uuid}.yaml`의 현재 기록 | `storage: local`, `shared: false`. 현재 프로젝트에 저장된 작업으로 표시 |
| 공유 Git Work 저장 선택 | 공유 Work 브랜치의 동일 작업 기록 | `storage: git`, `shared: true`. 명시적 캐시 조회는 조회 시점과 구분 |
| 기존 공유 환경에서 원격 장애 | 현재 조회·등록·수정은 기존 공유 저장소의 오류를 따른다. 명시적 캐시 조회만 가능 | 기존 공유 모드 유지 |

같은 프로젝트의 로컬 Agent와 Team이 서로의 저장 결과를 읽는다. 앱을 다시 열어도 기록은 유지된다. 뒤늦게 원격을 연결해도 기존 로컬 기록을 자동 이관하거나 업로드하지 않는다. 로컬 모드에서 다른 PC로의 Git 공유·인계 및 원격 통합 브랜치 상태는 제공되지 않는다. Team 웹은 두 모드 모두 기존 루프백 인증을 사용한다.

Monitor는 읽기 전용이다. 기록된 실행 세션과 현재 연결은 별개이며, 관측할 수 있는 Agent 활동과 토큰만 표시한다.


## 0.2.0 확장 계약

[제품 요구사항](product-requirements.md) 및 [Team 연결·저장·인증](team.md)의 Work 관계, Team 파일 저장, 배포와 연결 전환 계약을 현재 설계에 적용한다. 실행 기준 Commit은 squash 및 rebase 변경 비교의 근거로 보존한다. 검증 결과가 이전 기준과 일치하지 않으면 미확인 상태를 유지한다.
