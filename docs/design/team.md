# Team 연결·저장·인증 계약

## 프로젝트와 데이터 원본

Team은 독립 실행되는 HTTP 서비스다. 관리 디렉터리의 `registry.json`에는 프로젝트 UUID, 이름, 활성 상태, Git 원격, 기준 브랜치, `devthread/work` 브랜치와 멤버 매핑을 저장한다. 프로젝트마다 `projects/<UUID>/` 아래에 독립 런타임을 둔다. Git 인증은 서버의 Git 설정 및 자격증명 도우미를 사용한다. Git 프로젝트는 bare Git 저장소와 필요한 참조를 가져오며 소스 체크아웃을 요구하지 않는다. Team Store는 `data/works/<UUID>.yaml`, `data/history/<UUID>/<revision>.yaml`에 저장한다. 로컬 저장은 앱 폴더의 기존 `.devthread/local/` 계약을 사용한다.

Project UUID는 Team 서버가 발급한다. 각 PC와 Worktree는 명시적으로 그 UUID에 연결한다. Git 프로젝트는 실제 원격 주소와 Git 사용자 이름도 대조한다. 연결 해제는 등록을 비활성화하고 데이터는 보존한다. Project Context는 Git 기준 브랜치의 `.devthread/context.yaml` 또는 Team Store의 `context.json`을 사용한다. Team 파일 저장소를 사용하는 개발자가 `context publish`로 요약과 근거 상대 경로를 등록한다.

## 인증 및 접근

관리자는 모든 프로젝트의 조회, 등록, 연결 해제와 개인 키 발급·갱신·폐기 및 멤버 매핑을 관리한다. 개발자는 참여 프로젝트에서 작업 조회, 등록, Pending 수정과 활동 조회를 수행한다. 웹/API는 개인 웹 키, 활동 API는 별도 발행 키를 사용한다. 키는 해시로 비교하고 최초 발행 결과는 서버의 `issued/<member UUID>.json` 파일로 전달한다. 관리자가 해당 키를 안전하게 전달한 뒤 발행 파일을 정리한다. 동일 프로젝트에서 중복 Git Username은 거부한다. Git 관리 작업의 저장 원본은 기존 Git 저장소의 인증 및 Revision 계약을 따른다.

원격 서버는 인증서, 키, 정확한 HTTPS origin을 명시한다. 루프백 HTTP만 TLS 없이 가능하다. API는 Bearer 키, 프로젝트 권한, API 버전 1을 검사한다. 개발자 PC의 Core에는 `DEVTHREAD_TEAM_KEY`, 활동 발행에는 `DEVTHREAD_TEAM_PUBLISH_TOKEN`을 설정한다. 프로젝트 URL과 UUID는 프로젝트 설정에 저장하되 키는 저장하지 않는다.

## 저장·동기화

Team Store API는 `/api/v1/projects/<UUID>/{identity,works,history/<work UUID>,mutate,context,import}`를 제공한다. 변경 요청은 Work UUID, 예상 Revision, 변경 후보 레코드, 작업 요청 UUID를 전달한다. 서버는 파일 잠금 안에서 스키마, Owner, 상태 전이, Revision 및 관계 그래프를 검사하고 원자적 파일 교체와 이전 Revision 보존을 수행한다. 브라우저 `/api/work`는 등록 및 Pending 수정만 허용한다. 활동은 `/api/activity?project=<UUID>`와 별도 토큰을 사용하며 현재 상태를 대체하는 스냅샷 방식이다.

클라이언트는 조회 캐시, 작업별 요청 저널, 완료 결과 outbox를 로컬 런타임에 둔다. 접속 장애는 직접 개발을 허용하고 공식 공유 작업 신규 등록·획득을 제한한다. 기존 Owner는 캐시와 로컬 품질 검사 결과로 완료를 보류할 수 있다. `work resolve`는 원본 및 이력을 조회해 요청 결과를 확인하고 `work flush`는 공식 완료를 재시도한다. 충돌은 자동 병합하지 않는다. Monitor는 캐시 또는 미확인 상태를 제공한다.

Local→Git은 `work migrate [--remote NAME]`으로 미리 확인하고 `--apply`로 이관한다. Local→Team은 `team-connect URL UUID`로 확인 후 `--apply`를 사용한다. 데이터 일치 확인 후 공식 저장소를 전환하고 기존 로컬 파일을 보존한다. Git↔Team은 관리자 `team-admin --data DIR switch --stdin`에 `id`, `storage`, Git 대상이면 `repository`, 실제 적용 시 `apply: true`를 제공한다. 관리 브랜치 `authority.yaml`로 Git 이전 원본의 쓰기를 차단하고 Team 프로젝트 변경은 프로젝트 잠금 안에서 수행한다. Core 0.2 이상을 사용하고 이전 버전 관리 실행기를 종료한 뒤 이관한다. Git→Local은 `work migrate-local` 미리보기 후 `--apply`로 공유 관리 브랜치를 읽기 전용으로 전환한다. Team→Local은 관리자가 `team-admin --data DIR detach --stdin`으로 프로젝트를 연결 해제하고 백업을 전달한 다음 선택한 PC에서 `work migrate-local --backup FILE --apply`를 실행한다. 소유권·Revision·기존 기록을 보존하며 충돌하는 내용은 자동 덮어쓰기하지 않는다. 공유 원본을 종료하는 이관이므로 모든 팀원이 합의한 단일 대상에서 수행한다. Team 파일 백업은 `team-admin --data DIR backup --stdin`의 `{ "id": "PROJECT", "path": "BACKUP_FILE" }`이고 복구는 `restore`에 같은 입력과 `apply: true`를 제공한다. 복구 미리보기에서 충돌을 확인하며 같은 UUID의 다른 레코드를 덮어쓰지 않는다.

## 화면

Local Monitor는 SpecThread 원본 야간 사무실, 캐릭터, 보라색 계열과 로컬 세션 활동을 사용한다. Team은 원본 주간 Office, 캐릭터와 녹색 계열을 사용하며 프로젝트 선택, 전체 요약, Living Team Office, Work Board, Project, Collaboration, Insights 및 관리자 설정을 제공한다. 양쪽 모두 관측 불가 수치를 미확인으로 표시한다. 원본 리소스의 바이트 해시와 출처는 THIRD_PARTY_NOTICES.md에 기록한다.

Context는 `features/<이름>`별 근거 파일과 요약, 선택적 `related_features`를 저장한다. 기존의 다른 기능 영역을 연결 대상으로 검사하며, 사용자나 Agent가 관련 공통 컴포넌트와 파일 경로를 근거 목록에 포함한다. Team API와 Project 화면에서도 기능 연결 정보를 조회할 수 있다.
