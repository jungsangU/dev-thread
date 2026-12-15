# 아키텍처·설계 결정

## 독립 제품

새 dev-thread Git 저장소에 독립 작성한 Python Core와 Agent 지침을 둔다. 기존 spec-thread 코드·그래픽은 복사하지 않았다. 이유는 기존 SDD 강결합과 전체 자산 권리 미확정이다. 기존 프로젝트의 소스·설계·Git 설정은 변경하지 않는다.

Core는 UUID·스키마·상태·Owner·Git 공유·Revision·검증 대상 식별을 담당한다. Agent는 요구사항·의미 영향·실제 구현·병렬 실행 판단을 담당한다. 일반 자연어 Direct 요청은 기존 Agent와 동일하게 처리하며 Work를 강제하지 않는다. 별도 LLM·Wrapper·오케스트레이터·중앙 DB는 없다.

## 현재 모듈

- core.py: Work 계약, 전용 Git Object Store, 원격 CAS와 결과 확인, Owner/session, 검사 실행과 outbox.
- install.py: 프로젝트 로컬 Agent 지침의 보존·추가·제거. 전역 Skills/Hooks/MCP 설정을 변경하지 않는다.
- cli.py: JSON stdin/stdout·명령 help·오류. CLI가 Agent를 실행하지 않는다.

Core를 서비스별로 분리하지 않았다. Monitor·Team은 Phase 4·5의 별도 선택 구성으로 남는다. 미설치 상태가 Core에 영향을 주지 않는다.

## 승인한 제품 선택

| 결정 | 현재 적용 |
| --- | --- |
| 실행할 작업만 Owner 확보 | Phase 1 단일 claim. 전체 예약·일괄 선점 없음 |
| 동일 작업은 실행 세션 하나 | Work execution UUID와 session을 기록. 새 세션은 명시적 resume 필요 |
| 실제 코드 전달 후 인계 | 원격 branch tip과 local clean HEAD가 일치해야 handoff. 수신자가 같은 commit checkout 후 accept |
| 소스 Git은 사용자 책임 | 자동 Commit/Push는 Work 전용 브랜치에서만 발생 |

Git Username은 인증된 사용자 계정이 아니다. 동일 이름을 서로 다른 사람이 쓰면 구분할 수 없다. 실행권 교체가 오프라인 구 Agent의 직접 파일 쓰기를 원격 중단시키지는 않는다. 이는 분산 Lock 보장이 아니다.

## 저장 영역

Project는 일반 개발 브랜치의 .devthread/config.yaml·기존 AGENTS/CLAUDE 지침·최소 guide다. Work는 원격 devthread/work의 works/{uuid}.yaml이다. Runtime은 Git common-dir/devthread이며 전용 bare store·Index·journal·검사 로그·outbox를 보관한다. 사용자 source Index와 별개다.

Git common-dir 내 Runtime은 별도 Clone에 자동 복사되지 않는다. 기존 프로젝트 Clone은 관리 파일을 소스코드와 함께 사용자 Commit/Push해야 재사용할 수 있다. Work 브랜치는 별도로 fetch한다.

## 후속 범위

Phase 2: 실제 Agent Brownfield Discovery, 최소 문서 참조·기능별 Context, commit/미커밋/공통 의존 변경 기반 Delta Sync.
Phase 3: 복수/전체 선택, 사전 범위 분석 결과의 기록·재검토, 통합 검증과 코드 공유 상태 확인.
Phase 4: 권리 확인 후 실제 관측 adapter와 기존 픽셀 Monitor 그래픽 승계.
Phase 5: Git Work Store를 재사용하는 Team, 인증과 최소 이벤트, Office 화면. DB·발행 복제 원본 필수화 금지.
Phase 6: 순수 Agent·문서/Git·기존 SpecThread 대비 같은 조건의 연속 작업 실측. 절감률 미측정.
