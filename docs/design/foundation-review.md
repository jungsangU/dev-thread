# DevThread v0.1.0 통합 설계·구현 전 검토안

작성일: 2026-12-15 (Asia/Seoul)
상태: 사용자 검토용 제안. 제품 구현 및 독립 저장소 생성 전.
제품: Agent Native Development Management Platform / Manage Work. Develop Freely.
입력: 첨부 「DevThread v0.1.0 — 통합 설계 및 구현 작업 지시서」 1–29절.

## 1. 현재 결론과 범위

이번 결과는 지시서 §27의 1–7번에 해당한다. 실제 로컬 자산을 조사하고 독립 제품의 구조와 Phase 1 구현 계약을 제안했다. 8번의 사용자 확인 전이므로 dev-thread 디렉터리·Git 저장소·제품 코드는 생성하지 않았다. 원격 조회·Push·태그·릴리즈도 수행하지 않았다.

실사용 판정: **NOT_APPLICABLE**. DevThread 구현·제품 테스트·네이티브 Agent 종단간 검증은 아직 수행하지 않았다. 기존 소스의 존재를 실행 성공으로 해석하지 않는다.

확정 요구는 사용자 지시서에 있는 제품 철학·경계다. 이 문서의 구체적인 스키마·명령·기술 선택은 승인 전 설계 제안이다. 아래의 중요한 선택 3건을 확인하면 Phase 0의 독립 프로젝트 구성과 Phase 1 구현을 시작할 수 있다.

## 2. 조사 기준과 실제 상태

| 항목 | 확인 결과 |
| --- | --- |
| 실제 조사 원본 | /Users/jsy/Documents/ChatGPT/개발방법론/spec-thread |
| Git | main, origin/main 추적. 로컬 HEAD 60c81ecd25a977cfa9bed247e4246fd3c69a4f11 |
| 원격 설정 | https://github.com/jungsangU/spec-thread.git (설정만 조회, Fetch하지 않음) |
| 버전 | pyproject.toml Core 0.9.0 / docs/design/README.md 설계 3.0 |
| 로컬 변경 | docs/design/DECISIONS.md, OPEN-ISSUES.md, ai-human-design-history.md 수정 상태. tests/reports/ 아래 미추적 결과 파일 다수 |
| 다른 복사본 | demo/spec-thread, spec-thread-monitor-demo도 존재. 이번 기준으로 사용하지 않음 |
| 실행 환경 | 기본 python3는 3.7.7, 기존 제품 요구는 Python >=3.11. 구현 전 별도 3.11 이상 실행기 확인 필요 |
| Agent | codex, claude 실행 파일 경로 존재. 버전·실제 실행·Hook 신뢰·종단간 기능은 미확인 |
| 라이선스 | 루트 LICENSE 없음, Git 추적 라이선스로 team/frontend/public/LICENSE-shadcn.txt 확인. 전체 코드·그래픽 권리 범위 미확정 |

최신 원격과 일치한다고 주장하지 않는다. 분석 기준은 미커밋 설계 변경을 포함한 현재 로컬 상태다. 기존 tests/reports 내용은 열람하지 않았고 기존 보고서 수치를 이번 검증으로 인용하지 않았다.

확인한 설계 원본: AGENTS.md, 설계 목차, architecture.md, DECISIONS.md, OPEN-ISSUES.md의 관련 구간, team.md, 설치·Agent runtime·병렬 개발·Monitor 문서의 구성과 관련 계약. 모든 설계 문서를 전수 정독한 것은 아니다.

확인한 구현: Core의 work_items.py, records.py, inputs.py, concurrency.py, evidence.py, cli.py, setup.py, version_sync.py 관련 구간 및 함수 목록. Monitor의 session.py, events.py, telemetry.py, observe.py 관련 구간. Team의 schema.py, api.py, collaboration.py 구조와 office.tsx 애니메이션 및 package 설정. 코드 전수 감사·전체 회귀 테스트는 수행하지 않았다.

## 3. 승계 판단

| 자산·현행 근거 | 분류 | DevThread 적용 |
| --- | --- | --- |
| cli.py uuid7 | KEEP | 생성 알고리즘을 독립 유틸리티로 분리 후보. 시계 역행·동일 ms에서도 UUID가 순번을 의미하지 않음을 명시 |
| inputs.py 제한 입력·중복 JSON 키 검사 | KEEP | 구조화 입력 안전성 재사용 후보. SDD 용어 제거 |
| records.py 변경 비교 | SIMPLIFY | 로컬 파일 갱신 아이디어 참고. Git 원격 CAS를 대체하지 않음 |
| concurrency.py 짧은 로컬 잠금 | SIMPLIFY | 런타임 갱신 격리 참고. 기존 FIFO·통합 잠금·외부 Runtime 강제 구조 제거 |
| work_items.py | REDESIGN | 단일 work-items.yaml, 개발자 프로필 UUID, Feature 강결합을 개별 Work Record·Git user.name으로 변경 |
| evidence.py 입력·환경 fingerprint | SIMPLIFY | 실제 검사 대상의 해시·명령·exit code 유지. 별도 Evidence 파일·Gate 엔진 의존 제거 |
| setup.py / version_sync.py | REDESIGN | 기존 파일 보존 방식 참고. Spec Kit 설치와 Core/Project 버전 강제 일치 제거 |
| discovery.py / baseline.py | REDESIGN | 최초 제한 분석과 정보 재사용 원칙만 승계. 6개 Baseline·전체 Source Map 제거 |
| Spec Kit, 고정 SDD, spec/plan/tasks | REMOVE | DevThread 필수 산출물·개발 단계에서 제외 |
| gates.py / governance.py / development.py | REDESIGN | 필수 검증 실패 시 완료 금지 원칙 유지. 거버넌스 실행 절차 전체 이식 제외 |
| Monitor events/session/telemetry | KEEP + REDESIGN | 이벤트 정규화·사용량 의미 구분 재사용 후보. sdd-core·.specify·Gate 연결 제거 |
| Monitor ui/app.js, details.js, style.css | KEEP + REDESIGN | 픽셀 캐릭터와 활동 표현 유지, SDD 진척을 Work/실제 활동으로 교체 |
| office-night.webp, office-characters.webp | KEEP 후보 | 권리 확인 후 원본·출처·해시 보존하여 복사 |
| Team office.tsx, office-sprites*.webp | KEEP 후보 | 캐릭터 동작·방향·외형과 Office 세계관 승계 |
| Team schema.py / api.py / migrations | REDESIGN | SQLAlchemy/Alembic·계정/중앙 발행 DB 구조를 그대로 승계하지 않음 |
| Team publication / Sync | REMOVE 또는 REDESIGN | 중앙 발행 복제 원본 대신 동일 Git Work Store 사용 |

이번에 실제 복사하거나 재사용한 코드·그래픽: **없음**. 권리 정보가 없는 자산은 허가로 간주하지 않는다. 저장소 소유자가 직접 작성한 부분과 외부 자산을 구분하고, 재사용 시 원본 commit·파일·저작권·라이선스를 THIRD_PARTY_NOTICES.md에 기록한다. 권리가 확인되지 않으면 해당 구현은 독립 작성하고 그래픽 재사용은 보류한다.

## 4. 독립 프로젝트 구조

승인 후 위치 제안: /Users/jsy/Documents/ChatGPT/개발방법론/dev-thread. 기존 spec-thread와 형제 디렉터리의 새 Git 저장소. 기존 원격·브랜치·설정·파일을 변경하지 않는다. 새 원격 생성·연결·공개와 태그·릴리즈는 포함하지 않는다.

Python >=3.11, setuptools, PyYAML, 표준 Git CLI를 우선한다. Core가 LLM을 호출하지 않는다. Monitor·Team 의존성은 Core 기본 설치에서 제외한다.

| 위치 | 책임 |
| --- | --- |
| pyproject.toml / src/devthread/cli.py | devthread 명령 진입점, 버전 0.1.0 |
| src/devthread/work.py / schema.py | Work 검증·전이·Owner·Revision |
| src/devthread/git_store.py | Git 전용 브랜치 조회·원자 갱신·복구 |
| src/devthread/project.py / context.py | 프로젝트 정보 참조·Delta 후보 조회. Phase 2 상세 구현 |
| src/devthread/quality.py | 검증 실행·대상 식별·완료 조건 |
| src/devthread/runtime.py / events.py | 세션 실행 표식·미동기화 변경·허용 이벤트 |
| src/devthread/agents/ | Codex·Claude 지침과 설치/제거 명세 |
| monitor/ / team/ | 각각 선택 배포 패키지, Phase 4·5 |
| docs/design/ | 통합 진입점·Work/Git·Agent·Context·관측·결정·검증 계획 |
| tests/ | 임시 bare remote, 독립 clone을 사용한 통합 테스트 |

초기 모듈은 책임 경계이며 각 책임을 별도 서비스로 만들지 않는다. 저장소 문서는 한 주제의 원본을 한 곳에 두고 다른 문서는 링크한다.

## 5. 데이터 계약

### 5.1 세 영역

Project: 개발 브랜치 .devthread/config.yaml, 최소 project.md와 기존 문서 참조. Features/Architecture/Rules는 정보가 없으면 Unknown·미확인 범위를 표시한다. 기존 문서로 충분하면 복제하지 않는다.

Work: 공유 refs/heads/devthread/work, works/{uuid}.yaml. 관리 전용 트리는 이 브랜치에서만 존재한다. 일반 개발 브랜치에 checkout하지 않는다.

Runtime: Git common-dir 아래 devthread/의 로컬 store·원격 확인 기록·미동기화 변경과, worktree별 실행 표식. 소스 파일 및 공유 Work 트리에는 넣지 않는다. 기존 SpecThread의 runtime 폴더를 사용하지 않는다. Clone마다 독립이며 PC 간 실행 잠금은 아니다.

schema_version은 데이터 구조 지원 범위, Core 버전은 소프트웨어 배포 버전이다. 미지원 schema는 쓰기를 중단하고 읽기도 지원 가능한 범위만 허용한다. 자동 마이그레이션·덮어쓰기 금지.

### 5.2 최소 Work Record

```yaml
schema_version: 1
id: 01900000-0000-7000-8000-000000000001
revision: 1
title: 로그인 오류 수정
created_by: 팀에서 유일한 git user.name
created_at: 2026-12-15T10:00:00Z
requirements:
  purpose: 만료 세션에서 재로그인 가능
  items: [만료 상태를 감지한다]
  acceptance: [만료 세션 테스트가 통과한다]
status: pending
```

ID는 UUIDv7. 예시는 제품 생성 결과가 아니다. 등록 시 Owner·실행·결과·가상 파일 목록을 만들지 않는다. scope(예상 경로·계약·의존 작업), ownership, execution(실제 범위), result는 확인되는 시점에 추가한다. 경로는 저장소 상대경로이며 경로 이탈·임의 URL을 실행하지 않는다. YAML은 safe loader와 중복 키·크기·타입 검사를 사용한다.

revision은 성공한 의미 변경당 +1. UUID·등록자·등록 시간은 불변. 요구사항 편집은 revision을 올리고 진행 중 Owner에게 재검토를 요구한다. 이전 완료 검증과 자동 호환된다고 간주하지 않는다. Completed·Cancelled는 종료 상태이며 후속 요구는 새 작업으로 기록한다.

### 5.3 상태와 결과

| 전이 | 조건 |
| --- | --- |
| Pending → In Progress | 최신 Sync·범위 검토·Owner claim 원격 성공 |
| In Progress → Suspended | Owner와 사유·현재 구현 위치 기록 |
| Suspended → In Progress | 동일 Owner·최신 Revision 확인·실행 표식 확보 |
| In Progress → Completed | 요구사항 확인·필수 검사 유효 성공·대상 불변 확인 |
| Pending → Cancelled | 명시적 취소와 사유 |
| In Progress/Suspended → Cancelled | Owner 확인·코드/세션 상태·중단 사유 기록 |
| In Progress/Suspended → Pending | 명시적 반환 계약 충족·Owner 해제 |

Completed는 Development Completed만 뜻한다. result의 code_published와 integrated는 별개다. Git 참조 확인과 통합 검증이 없으면 false 또는 unknown으로 기록한다. Work Record Commit은 소스코드 공유 증거가 아니다.

## 6. Git 동시성과 장애 계약

별도 bare object store를 Runtime에 두어 현재 프로젝트의 HEAD·Index·working tree를 건드리지 않는다. 필요한 Git 객체를 읽고 전용 tree를 구성한다. shell 문자열 합성 대신 인자 배열과 명시 refspec을 사용한다. 사용자 브랜치 pull/merge/rebase/stash/clean은 호출하지 않는다.

1. 설정된 원격의 devthread/work 최신 tip을 fetch한다. 최초 생성은 원격 브랜치 부재를 확인하고 빈 관리 트리를 만든다.
2. 최신 YAML의 schema·UUID·revision·Owner·요구사항 해시를 검증한다.
3. expected_revision과 현재 값을 비교하고 변경 대상 레코드를 수정한다.
4. 최신 원격 tip만을 부모로 tree/commit을 만든다. 트리 경로는 승인한 Work 데이터만 허용한다.
5. 명시 refspec의 일반 fast-forward push를 수행한다. Force push를 사용하지 않는다. 원격 갱신 경합은 push 거절로 판정한다.
6. 원격을 다시 조회하여 제안 commit 또는 후속 이력의 작업 변경을 확인한다. 확인 전 claim 성공으로 반환하지 않는다.
7. 경합 시 최신 tip을 fetch한다. 대상 레코드가 그대로면 독립 작업 변경을 새 부모에 재적용한다. 대상 revision·내용이 바뀌었으면 semantic conflict를 반환하고 자동 병합하지 않는다. 재시도는 소수의 유한 횟수로 제한한다.

원격 보호 규칙으로 Work 브랜치의 history rewrite·삭제 금지를 권장한다. Core는 예상 tip의 ancestor 관계가 깨지면 중단하고 무결성 문제를 보고한다. Git 접근 권한을 가진 악의적 변경까지 Git Username으로 방지한다고 주장하지 않는다.

Push 응답이 유실되면 operation_id·후보 commit·기대 revision을 로컬 journal에 보존한다. 원격에서 해당 변경의 수락을 확인하면 같은 결과를 반환한다. 읽을 수 없거나 후속 Owner 변경이 보이면 시작하지 않고 unresolved로 남긴다. 불명확한 결과를 실패로 단정하여 중복 claim하지 않는다.

목록·상세도 원격 Sync가 기본이다. 실패하면 시각이 표시된 cached 조회만 허용하고 최신으로 표시하지 않는다. 등록·신규 claim·반환·인계 등 원격 변경은 성공 확인 전 공유 완료로 표시하지 않는다. 작업 등록 실패 시 로컬 초안만 보존한다.

이미 claim된 기존 Owner의 개발·검사는 오프라인 지속 가능하다. 완료/결과 변경은 로컬 outbox에 보존하고 공유 상태와 구분한다. 복구 시 최신 Owner·revision·요구사항·검증 대상부터 확인하며 무조건 replay하지 않는다.

## 7. Owner·다중 세션·인계

Owner는 해당 프로젝트의 git config user.name 원문을 사용한다. 공백만 있는 값은 거부한다. 별도 사용자 UUID·프로필 DB를 만들지 않는다. 서로 다른 사람이 같은 이름을 쓰면 구분 불가능하며 팀 규칙으로 해결한다. 이름 변경은 과거 이력 자동 치환 대신 명시적 인계로 처리한다.

중요 선택 A — **실행 단위 확보 권장**: 선택된 모든 Work를 즉시 선점하지 않고 실제 실행할 그룹의 Owner만 확보한다. 대기 작업은 Pending을 유지한다. 전체 선확보는 예약이 단순하지만 다른 개발자의 기회를 막는다. 실행 단위 확보는 실행 전 재검토 비용이 있지만 불필요한 장기 선점을 줄인다. Phase 1은 단일 claim으로 시작하고 Phase 3에 적용한다.

중요 선택 B — **동일 Work의 실행 세션 1개 권장**: Git 공유 레코드에 실행 시 생성한 execution_id를 Owner와 함께 기록한다. 이것은 사용자 ID가 아니다. 같은 실행 ID를 다른 세션이 임의 재사용할 수 없도록 로컬 표식과 Agent 세션 ID를 묶는다. 정상 종료 시 실행 표식을 명시적으로 비활성화하고 Owner는 유지한다. 비정상 종료 후 새 세션·다른 PC는 명시적 resume으로 실행권을 교체한다. 기존 PC의 중단을 확인할 수 없으면 사용자 확인을 요구한다. Heartbeat·자동 만료는 없다.

오프라인 구 세션을 다른 PC에서 원격 정지할 수 없다. 실행권 교체 후 구 세션이 직접 파일을 쓰는 것까지 차단할 수 없으며, Core 재진입·결과 공유 시 execution_id 불일치로 거절한다. 따라서 분산 소스코드 Lock 수준의 보장을 하지 않는다.

중요 선택 C — **코드 공유를 전제로 반환·인계 권장**: 실제 코드가 있으면 사용자가 Commit·Push한 개발 브랜치와 commit, 남은 요구사항, 검사 상태를 기록하고 원격에서 참조 존재를 확인한다. 미커밋 구현이나 살아 있는 기존 실행 세션이 있으면 인계를 완료하지 않는다. 코드가 전혀 없는 반환은 이를 기록하고 Pending으로 전환한다. 코드를 버리는 결정은 별도의 명시적 사용자 지시가 필요하다.

인계는 현재 Owner의 제안과 수신자의 최신 Sync·원격 코드 확인·수락 후 Owner 변경으로 구성한다. 수신자 동의 전 이름만 바꾸지 않는다. Agent가 소스코드를 자동 Commit·Push하지 않는다.

## 8. Agent 연동과 Direct Development

Phase 1은 별도 Wrapper 없이 codex/claude를 그대로 실행한다. 자연어 요청을 Agent가 Work 입력으로 해석하고 Core CLI에 구조화 입력을 전달한다. Core는 문장의 의미나 실행 그룹을 생성하지 않는다.

설치 지침은 작은 공통 안내와 필요 시 읽는 등록·실행·복구 참고문서로 나눈다. 기존 AGENTS.md·CLAUDE.md·Skills·Hooks를 덮어쓰지 않는다. 관리 블록의 출처·해시·삽입 위치를 manifest에 기록하고, 변경된 사용자 블록은 제거 시 보존한다. 두 Agent 중 하나 또는 둘 다 선택할 수 있으며 사용자 전역 설정은 기본 변경하지 않는다.

일반적인 즉시 구현 요청은 Direct Development로 처리할 수 있다. Work·Owner·사전 충돌 분석·결과 기록을 필수로 만들지 않는다. 등록 요청은 등록만 수행하고 구현을 시작하지 않는다. 등록된 작업을 가져와 실행하라는 요청에서만 Managed 계약을 적용한다. 애매한 선택이나 단순 질문을 구현 허가로 간주하지 않는다.

제안 CLI: init, doctor, uninstall, work add/list/show/claim/resume/suspend/complete/cancel/return/handoff, quality run. add와 갱신은 stdin JSON을 지원하고 오류·충돌·offline·unresolved를 구분한다. Core의 claim은 Agent 실행을 직접 시작하지 않고 검증된 실행 정보를 반환한다. describe/help에 공개 입력 예시를 둔다.

현재 설치 코드의 Skill 배치와 Hook 이벤트 파서는 확인했지만 최신 Agent가 모든 Hook을 지원한다는 근거는 아니다. 구현 시 설치된 버전·공식 문서·실제 네이티브 테스트로 capability matrix를 작성한다. Hook은 관측용 선택 기능이다. 미지원·미신뢰 시 instructions+CLI로 관리 기능은 동작하고 관측은 UNKNOWN으로 남는다.

## 9. Init·Project Context·Delta Sync

Phase 1 init은 기존 파일 보존, Git/원격/user.name 확인, 최소 config와 문서 참조, Agent 안내, Work Store 연결 및 자동 공유 범위 안내까지만 수행한다. 원격이 없으면 Direct 사용과 설정 점검은 가능하지만 신규 Managed 실행은 불가하다. 원격 저장소를 자동 생성하지 않는다. 자동 관리 Commit·Push 허용 범위는 초기화 시 설명하고 기록한다.

Phase 2: Greenfield는 존재하는 목적·스택만 기록한다. Brownfield의 최초 Discovery는 init 과정에서 Agent가 제한 범위로 실행하며, Core는 파일·Git 사실과 저장만 지원한다. 긴 분석을 조용히 시작하지 않고 범위와 진행을 알린다. 기존 DevThread clone은 유효한 관리정보를 먼저 재사용하고 차이만 본다.

Context 단위는 기존 문서 참조, 관련 경로, 확인한 commit, 입력 해시, 공통 의존 경로, freshness를 가진다. 새 세션은 최소 지침→프로젝트 개요→관련 기능/관계→필요 소스 순서로 읽는다. 모든 문서를 일괄 주입하지 않는다.

Delta는 commit 차이뿐 아니라 staged/unstaged/untracked, rename/delete, 공통 lockfile·계약·설정 변경을 포함한다. 기준 commit이 현재 HEAD의 ancestor가 아니면 merge-base와 현재 입력을 비교하고 Needs Review로 둔다. 해시가 같아도 간접 영향이 없다고 단정하지 않는다. Agent가 관련 의존 범위를 검토하여 Verified/Needs Review/Unknown/Inconsistent를 갱신한다. 전수 Source Map·벡터 DB·배경 분석기를 만들지 않는다.

## 10. 병렬 개발과 품질

복수 작업의 요구·예상 파일·공통 API·의존성을 Agent가 검토한다. 공통 파일 또는 계약 변경은 순차/통합, 독립 작업은 Agent의 네이티브 병렬 기능을 선택한다. Core는 공유 작업 조회와 범위 변경 기록만 제공한다. Worktree는 선택 사항이다. Phase 1은 단일 작업으로 품질과 공유 계약을 검증하고 복수 선택은 Phase 3에 구현한다.

요구사항별 충족 근거와 프로젝트 필수 검사를 Work에 기록한다. Core가 검사를 실행할 때 command argv, cwd 상대 참조, exit code, 시각, 검사 정의 해시, HEAD와 실제 파일 fingerprint를 수집한다. 사용자 제공 성공 주장과 Core 실행 결과를 구분한다. 필수 검사 목록이 비어 있으면 무조건 완료시키지 않고 실행 가능한 검사 부재와 대체 검증 근거를 명시하게 한다.

검증 대상은 추적 파일의 실제 내용·mode·삭제와 관련 미추적 파일 및 검사 설정·공통 의존성을 포함한다. 해시 전후 변경이 있거나 파일을 읽을 수 없으면 STALE/UNKNOWN으로 완료를 차단한다. ignored 파일은 전부 수집하지 않고 검사 입력에 필요한 항목만 지정한다. 민감한 내용·환경 변수는 공유 결과에 쓰지 않는다.

동일 디렉터리에서 검사 중 내용이 바뀌었다 돌아오는 경우까지 전후 해시로 입증할 수는 없다. 동시 변경이 관측되면 재검증하거나 사용자 선택의 별도 worktree/clone에서 검증한다. 이 한계를 Snapshot 보장으로 과장하지 않는다. 테스트 실패는 In Progress에서 수정·재검증, 중단은 Suspended다. Completed 이후 입력이 달라지면 당시 성공 기록은 보존하고 현재 유효성은 재확인한다.

## 11. Local Monitor·Team 후속 설계

Monitor는 읽기 전용이며 Agent 실행·Owner 변경을 수행하지 않는다. 이벤트 adapter는 session ID, Agent, 관측 시각, 활동 종류, Work 연결, 상대경로, 실제 수치와 source/confidence를 정규화한다. 자동 세션 인식은 프로젝트 연관과 지원 이벤트가 확인될 때만 표시한다. 원문 대화·전체 터미널 출력·환경 값은 전달하지 않는다. 사용량 누락은 UNKNOWN, 캐시 토큰과 비용 절감은 별개다.

기존 night office와 캐릭터 동작을 유지하고 Direct/Managed·작업·검사·대기 상태로 표현을 바꾼다. 동일 폴더 Git diff는 프로젝트 변경으로 표시하고 특정 세션에 추측 귀속하지 않는다. 실제 이벤트와 추론은 UI에서 구분한다. Monitor 중단이 Core에 영향을 주지 않는다.

Team은 선택적 서버와 Office/Works/Project/Collaboration/Insights 화면으로 구성한다. Work 읽기/쓰기는 동일 Git store 라이브러리를 사용한다. 별도 Work DB·동기화 원본을 만들지 않는다. 실시간 이벤트는 HTTPS 전송과 제한된 메모리 보관으로 시작하고 재시작 후 활동 이력이 없으면 Unknown으로 표현한다. Monitor 없이 로컬 이벤트 exporter가 독립 동작한다.

Team 인증은 Git Username과 분리한다. 초기 후보는 기존 조직 인증 프록시 또는 배포 환경의 인증된 세션이며, 신뢰 경계 밖 클라이언트의 identity header를 믿지 않는다. Git 접근 credential은 프로젝트 범위로 제한한다. Team의 서비스 credential 쓰기는 인증 주체를 감사 정보로 남기되 user.name을 인증된 Git 계정으로 가장하지 않는다. 상세 인증 선택은 Phase 5 전 사용자와 확정한다.

Project 화면은 통합 브랜치의 문서와 해당 ref를 읽는다. 작업 브랜치 문서를 현재 통합 기능으로 제시하지 않는다. 서버는 다른 PC Agent를 실행·중단하지 않는다. 자유 텍스트 Work 내용도 민감정보가 될 수 있으므로 전송 전 미리보기/정책 검사를 제공한다. Core는 Team 장애와 독립이다.

## 12. 구현 순서와 실제 검증 계획

| 단계 | 구체 범위 | 완료 조건 |
| --- | --- | --- |
| Phase 0 현재 | 로컬 분석·자산 분류·본 설계·보호 확인 | 검토 문서 작성, 승인 대기 |
| Phase 0 승인 후 | 독립 Git init·패키지·원본 지시서 보존·설계 분리·권리 목록 | 기존 저장소 불변, 새 제품 경계 검증 |
| Phase 1-A | schema/UUID/상태·CLI·별도 Git store·오류 규격 | 로컬 bare remote + 복수 clone 통합검사 |
| Phase 1-B | init/Agent 보존·등록/조회/claim/재개·Owner/session | 기존 설정·Index 보존 및 동일 작업 경쟁 검사 |
| Phase 1-C | 필수 검증·완료/outbox·반환/인계·제거 | 실패·미실행·stale 완료 차단, 코드 인계 확인 |
| Phase 1-D | Codex·Claude 실제 자연어 등록→실행→검사→완료 | 각 Agent 실환경 종단간 통과 후 실사용 판정 |
| Phase 2–6 | Context→복수 작업/통합품질→Monitor→Team→실측 | 각 Phase의 별도 검증과 범위 결정 |

반환/인계는 Phase 1에 기본 계약을 포함한다. 복수/전체/자연어 다중 선택·UI·팀 인증은 Phase 1 완료를 위해 앞당겨 전부 구현하지 않는다. Phase 1 이후 남은 기능은 실제 Work Record로 등록한다. 이 제품 개발용 로컬 원격 테스트를 실서비스 팀 공유 검증이라고 표현하지 않는다.

| 검증 묶음 | 실제 실행할 시나리오 | 현재 결과 |
| --- | --- | --- |
| 설치 | Greenfield·Brownfield 최소 init·재연결·기존 설정·제거·동시 설치 | NOT_RUN |
| 등록·조회 | 등록만 수행·UUID·다른 clone 조회·중복키/잘못된 schema 거부 | NOT_RUN |
| Git 경쟁 | 동일 작업 동시 claim 1명만 성공·독립 작업 재적용·동일 revision 충돌 | NOT_RUN |
| 장애 | fetch/push 실패·수락 후 응답 유실·권한 거절·outbox 복구·다른 Owner 거절 | NOT_RUN |
| 개발환경 보호 | staged/unstaged/untracked·HEAD/index·브랜치·Git 설정 전후 불변 | NOT_RUN |
| Owner/session | 타 Owner 진행/보류 거부·비정상 종료·명시 재개·다른 PC 실행권·인계 | NOT_RUN |
| 품질 | exit != 0·검사 미실행·검사 후 코드 변경·미추적 파일·요구사항 변경 | NOT_RUN |
| 네이티브 Agent | Codex/Claude 각각 자연어 등록·즉시 Direct·Managed 재개·설정 보존 | NOT_RUN |
| 후속 Phase | Scoped Discovery·merge/rebase·복수 작업·통합 검사·실제 애니메이션·Team | DEFERRED |
| 비교 평가 | A 순수 Agent/B 문서+Git/C SpecThread/D DevThread의 연속 작업 실측 | DEFERRED |

동일 모델·요구·입력·검사·가능한 같은 설정으로 최초 분석+유지 비용까지 합산한다. 캐시·총 입출력·실제 비용·시간·사용자 개입·회귀·중복·통합 비용을 구분한다. 미측정 절감률은 제시하지 않는다.

## 13. 확인 요청과 다음 실행

확인할 제품 선택은 A 실행 단위 Owner 확보, B 동일 작업의 명시적 단일 실행 세션 및 비정상 종료 후 명시 재개, C 구현 코드의 Commit·Push 확인 후 반환·인계다. 권장안은 모두 위 문서에 구체화했다. 이 선택의 승인과 독립 프로젝트 구성·Phase 1 구현 시작을 함께 요청한다.

라이선스/그래픽 권리와 Python 실행기·실제 Agent capability는 기술 확인 사항이며 사용자 답변 없이도 추가 조사할 수 있다. 권리 미확정 자산의 복사는 진행하지 않는다. 네이티브 기능이 확인되지 않으면 미지원으로 표시하고 CLI/지침 경로를 검증한다.

자동 관리 Commit·Push의 권한은 DevThread로 초기화하는 대상 프로젝트에서 명확히 설정한다. 이번 설계 승인으로 기존 SpecThread 저장소 변경·소스코드 자동 Commit·원격 공개·릴리즈·태그까지 허용된다고 해석하지 않는다.

## 14. 산출물·보호·검증 기록

생성 파일: 본 Markdown 검토 문서 1개. DevThread 제품 파일, 독립 저장소, 기존 프로젝트 변경 파일은 없음. 본 파일은 검토 산출물로 저장하며 구현 승인 후 독립 저장소의 주제별 설계 원본으로 나눈다.

실행 확인: 실제 원본 경로·Git 상태/HEAD·패키지 버전·설계/소스 관련 구간·자산 경로·기본 실행기 확인. 보호 검증의 세부 결과는 최종 첨부 절에 기재한다. 제품 테스트·설치·실제 작업 공유·Agent 실행·UI 테스트는 수행하지 않았다.

### 최종 보호 확인

분석 중 기준 스냅샷과 종료 시점을 비교하여 기존 SpecThread 파일 6547개의 SHA-256 불변, Git porcelain 상태와 HEAD 불변을 확인했다. 이 해시 비교는 tests/reports/ 내용과 .git 내부를 제외했다. 보고서 파일은 읽거나 수정하지 않았으며 미추적 파일 목록은 Git 상태 비교에 포함했다. 기존 저장소에서 쓰기·설치·테스트·Commit·Push 명령을 수행하지 않았다. 문서의 필수 절·코드 펜스 구조·미실행 상태 표기도 점검했다.
