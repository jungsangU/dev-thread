# 아키텍처·설계 결정

## 독립 제품

새 dev-thread Git 저장소에 독립 작성한 Python Core와 Agent 지침을 둔다. Core는 SDD 강결합을 피하기 위해 기존 spec-thread 코드를 복사하지 않았다. Monitor와 Team은 2026-12-21 사용자 지시에 따라 SpecThread의 원본 사무실과 캐릭터 및 색감을 승계하며, 기능과 화면 구성은 DevThread 계약을 따른다. 출처는 THIRD_PARTY_NOTICES.md에 기록한다. 기존 프로젝트의 소스·설계·Git 설정은 변경하지 않는다.

Core는 UUID·스키마·상태·Owner·Git 공유 또는 로컬 자동 저장·Revision·검증 대상 식별을 담당한다. Agent는 요구사항·의미 영향·실제 구현·병렬 실행 판단을 담당한다. 일반 자연어 Direct 요청은 기존 Agent와 동일하게 처리하며 Work를 강제하지 않는다. 별도 LLM·Wrapper·오케스트레이터·중앙 DB는 없다.

## 현재 모듈

- core.py: Work 계약, 전용 Git Object Store, 원격 CAS와 결과 확인, Owner/session, 검사 실행과 outbox.
- install.py: 프로젝트 로컬 Agent 지침의 보존·추가·제거. 전역 Skills/Hooks/MCP 설정을 변경하지 않는다.
- steps.py: 세션 로그를 프로젝트 경로와 명령 이름 수준의 활동 단계로 줄인다. 로컬 Monitor에만 사용한다.
- team_registry.py, team_server.py, team_store.py, team_connection.py, team_migration.py: 독립 Team 서비스와 프로젝트·인증·원격 Work·전환.
- relations.py: UUID 관계 및 실행 의존성 그래프.
- dashboard.py와 web/: Monitor·Team의 루프백 서버와 화면. 패키지에 포함된 파일만 제공하고 별도 빌드 도구가 필요하지 않다.
- cli.py: JSON stdin/stdout·명령 help·오류·대화형 init. CLI가 Agent를 실행하지 않는다.
- 배포본 devthread / scripts/install.py: SpecThread와 같은 대상 앱 선택·배치 위치 확인·전용 캐시 환경·앱 내부 실행기 설치. 전역 명령이나 셸 PATH를 수정하지 않는다. install.sh는 같은 설치기의 호환 진입점이다.

Core는 네이티브 스킬의 명령 호출을 받는다. Monitor와 Team은 프로젝트의 Local, Git, Team Work Store를 조회한다. Team의 등록·수정도 같은 저장소와 검증 경로를 사용한다. 원격이 없는 경우 Team 화면은 로컬 작업으로 표시한다. 실시간 수집기와 웹 오피스는 구현되어 있으며 독립 Team 서비스의 계약은 [team.md](team.md)를 따른다.

## 승인한 제품 선택

| 결정 | 현재 적용 |
| --- | --- |
| 실행할 작업만 Owner 확보 | Phase 1 단일 claim. 전체 예약·일괄 선점 없음 |
| 동일 작업은 실행 세션 하나 | Work execution UUID와 session을 기록. 새 세션은 명시적 resume 필요 |
| 실제 코드 전달 후 인계 | 원격 branch tip과 local clean HEAD가 일치해야 handoff. 수신자가 같은 commit checkout 후 accept |
| 소스 Git은 사용자 책임 | 자동 Commit/Push는 Work 전용 브랜치에서만 발생 |

Git Username은 인증된 사용자 계정이 아니다. 동일 이름을 서로 다른 사람이 쓰면 구분할 수 없다. 실행권 교체가 오프라인 구 Agent의 직접 파일 쓰기를 원격 중단시키지는 않는다. 이는 분산 Lock 보장이 아니다.

## 저장 영역

Project는 일반 개발 브랜치의 .devthread/config.yaml·기존 AGENTS/CLAUDE 지침·최소 guide다. Work는 공유 환경에서 원격 devthread/work의 works/{uuid}.yaml, 로컬 환경에서 .devthread/local/works/{uuid}.yaml이다. Runtime은 Git common-dir/devthread 또는 비Git 폴더의 .devthread/local/runtime이며 전용 bare store·Index·journal·검사 로그·outbox를 보관한다. 사용자 source Index와 별개다.

Git common-dir 내 Runtime은 별도 Clone에 자동 복사되지 않는다. 기존 프로젝트 Clone은 관리 파일을 소스코드와 함께 사용자 Commit/Push해야 재사용할 수 있다. Work 브랜치는 별도로 fetch한다.

## 후속 범위

Phase 2: 실제 Agent Brownfield Discovery, 최소 문서 참조·기능별 Context, commit/미커밋/공통 의존 변경 기반 Delta Sync.
Phase 3: 복수/전체 선택, 사전 범위 분석 결과의 기록·재검토, 통합 검증과 코드 공유 상태 확인.
Phase 4: 권리 확인 후 실제 관측 adapter와 기존 픽셀 Monitor 그래픽 승계.
Phase 5: 프로젝트의 로컬 또는 Git Work Store를 재사용하는 Team, 인증과 최소 이벤트, Office 화면. DB·발행 복제 원본 필수화 금지.
Phase 6: 순수 Agent·문서/Git·기존 SpecThread 대비 같은 조건의 연속 작업 실측. 절감률 미측정.

2026-12-15 사용자 후속 변경: Git 원격이 없는 환경에도 Work 관리와 로컬 자동 저장을 허용한다. 최초 지시서의 공유 Git 단일 원본 조건에 대한 변경이며 기존 공유 환경의 장애 계약은 유지한다. 원격을 나중에 연결해도 로컬 내역을 자동 업로드하거나 숨기지 않는다.
