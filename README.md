# DevThread v0.2.0

Manage Work. Develop Freely.

Codex·Claude Code의 자연어 개발 방식을 유지하면서 작업 등록·공유·소유권·검증 결과를 관리하는 독립 CLI입니다. Core는 Agent나 LLM을 실행하지 않습니다.

현재 제품은 프로젝트 Native Skill, Local/Git/Team Work Store, 독립 Monitor 및 다중 프로젝트 Team을 제공한다. [구현·검증 대응표](docs/design/coverage.md)에서 지원 범위와 검증 결과를 확인할 수 있다.

## 설치 한 줄, 실행 한 줄

**1. 내려받은 DevThread 배포 폴더에서 설치합니다.**

```sh
python3 devthread install
```

화면에서 **적용할 앱 프로젝트 폴더**, 사용할 Agent, Work 자동 공유 여부를 선택합니다. 설치기는 실제 대상·배치 파일·전용 실행 환경 위치를 표시한 뒤 확인을 받습니다. 신규 프로젝트라면 빈 앱 폴더를 선택하면 됩니다.

**2. 선택한 앱 프로젝트에서 Agent를 열고 한 줄을 입력합니다.**

| Agent | 채팅 입력 |
| --- | --- |
| Codex | `$dev-thread init` |
| Claude Code | `/dev-thread init` |

초기화 후 “로그인 오류를 작업으로 등록해줘”, “진행 중인 작업 보여줘”, “이 작업 진행해줘”처럼 말하면 됩니다. 스킬이 작업 내역 저장과 검증에 필요한 명령을 호출합니다. 가상환경 활성화나 PATH 설정은 필요 없습니다.

### 어디에 설치되나요?

| 위치 | 설치되는 내용 |
| --- | --- |
| 내려받은 `dev-thread` 배포 폴더 | 설치·업데이트에 사용할 제품 원본. 앱 프로젝트와 별도 유지 |
| **사용자가 선택한 앱 프로젝트 폴더** | `devthread` 실행 파일, `.devthread/` 설정·안내, 선택한 Agent의 프로젝트 지침·`dev-thread` 스킬 |
| `~/.cache/devthread/core-…/venv` | 설치기가 준비하는 전용 Python 실행 환경. 앱 코드와 분리 |
| 앱의 `.devthread/local/works/` | Git 미연결 또는 로컬 전용 작업 내역 자동 저장 |
| Git 내부 `devthread/` 또는 `.devthread/local/runtime/` | 검사·세션·복구 Runtime |

예를 들어 배포본이 `/tools/dev-thread`, 앱이 `/work/my-app`이면 설치 중 `/work/my-app`을 지정합니다. 이후 `/work/my-app`에서 Codex를 열고 `$dev-thread init`을 입력합니다. 배포 폴더에 앱을 설치하거나 사용자 전역 명령으로 고정하지 않습니다.

업데이트는 새 배포 폴더에서 다음 한 줄입니다. 이전에 선택한 앱 경로를 확인하고 재사용합니다.

```sh
python3 devthread update
```

Python 3.11 이상과 Git이 필요합니다. 기본 `python3`가 구버전이면 지원되는 설치 Python을 자동 탐색합니다. 의존 패키지 설치는 내부에서 처리하며 전역 Python·셸 설정·PATH는 수정하지 않습니다. 기존 앱 코드와 Agent 규칙, 사용자가 수정한 실행 파일을 보존합니다. Windows는 배포 폴더에서 `python scripts/install.py install`을 실행합니다. Linux·WSL은 위 명령을 사용합니다. 실제 플랫폼 검증은 설계서에 기록합니다.

Git 원격이 없으면 **작업 내역을 `.devthread/local/works/`에 자동 저장**합니다. Git 저장소 자체가 없는 폴더에서도 등록·수정·진행·검증·완료를 사용할 수 있으며 재실행 후 내역이 유지됩니다. 별도 저장 옵션은 필요하지 않습니다.

원격이 있고 공유를 허용한 프로젝트는 작업 내역만 자동 Commit·Push합니다. 소스코드는 사용자 주도로 공유합니다. 기존 공유 프로젝트의 네트워크 장애는 공유 실패로 표시하고 신규 실행을 막습니다. 나중에 원격을 추가해도 기존 로컬 내역은 유지하며 자동 업로드하지 않습니다. 설치 완료는 프로젝트 분석·앱 품질 검증 완료를 뜻하지 않습니다.

“Monitor 보여줘”로 이 프로젝트의 작업 기록을 보고, “Team 작업 보여줘”로 작업과 담당자, 선언된 파일 범위의 겹침을 조회할 수 있습니다. Git 원격이 없으면 Team도 현재 프로젝트의 로컬 작업을 사용합니다. Monitor는 확인한 로컬 Agent 로그에서 활동과 토큰을 읽습니다. `monitor --web` 및 `team --web`은 로컬 웹 화면을 기본 브라우저로 엽니다(열지 않으려면 `--no-open`). 다른 브라우저에서 보려면 출력된 주소를 `#` 뒤까지 복사합니다. Team에서 등록·수정하면 Agent와 같은 저장소에 반영됩니다. 로컬 작업은 화면에 이 프로젝트에 저장된 작업으로 표시됩니다. 웹 오피스는 관측한 이벤트로 픽셀 캐릭터를 움직입니다. 여러 PC의 활동을 전송할 때는 개발자별 토큰을 설정합니다. [활동 릴레이와 전환 방법](docs/design/completion-contracts.md). [전체 지시서 대응표](docs/design/coverage.md)를 확인하세요.

아래 명령 예시는 자동화나 진단을 위한 Core 참고용입니다.

## 작업 등록과 관리 개발

“로그인 오류를 고치는 작업을 등록해줘”는 등록만 수행합니다. “등록된 작업을 가져와 실행해줘”는 최신 작업 조회·범위 검토·Owner 확보 후 구현합니다. “지금 바로 수정해줘”와 같은 직접 개발에는 Work 생성을 강제하지 않습니다.

자연어 해석은 Agent가 담당합니다. Core의 직접 등록 예시:

```sh
./devthread work add --stdin <<'JSON'
{"title":"로그인 오류 수정","requirements":{"purpose":"만료 세션 재로그인","items":["만료 상태를 감지한다"],"acceptance":["만료 세션 검사가 통과한다"]}}
JSON
./devthread work list
./devthread work show WORK_UUID
```

작업을 claim하기 전에 다른 Owner의 진행 작업·변경 범위·의존성을 Agent가 검토합니다. Git 공유 저장에서는 `claim` 성공이 원격 Owner 반영 확인이고, 로컬 저장에서는 로컬 저장 완료를 뜻합니다. 로컬 응답은 `storage: local`, `shared: false`로 구분합니다. 이후 작업의 최신 Revision과 동일한 session 값을 사용합니다.

```sh
./devthread work claim WORK_UUID --revision 1 --stdin <<'JSON'
{"session":"unique-native-session-id"}
JSON
```

`.devthread/config.yaml`의 `checks`에 프로젝트가 요구하는 실제 명령을 argv 배열로 지정합니다. 비어 있으면 완료를 허용하지 않습니다.

```yaml
checks:
  - [python3.11, -m, unittest, discover, -s, tests]
```

```sh
./devthread quality run WORK_UUID --session unique-native-session-id
./devthread work complete WORK_UUID --revision 2 --stdin <<'JSON'
{"session":"unique-native-session-id","summary":"오류 수정 및 검사 완료","acceptance_evidence":["만료 세션 검사 통과"]}
JSON
```

검증 실패·미실행·검사 이후 파일 변경·요구사항 변경 시 완료를 차단합니다. 실제 명령 결과와 Agent의 충족 근거를 구분합니다. stdout/stderr는 로컬 Git Runtime에만 저장합니다.

## 재개·반환·인계·장애 복구

- `work suspend`: session과 reason을 기록하고 Owner를 유지합니다.
- `work resume`: 새 session과 실제 이전 세션 정지 확인인 `previous_stopped: true`를 제출합니다. 자동 만료는 없습니다.
- `work return`: 이전 실행을 정지하고 공유 코드 commit/ref/remaining을 제공합니다. 코드가 없는 반환은 `no_code: true`와 claim 이후 동일한 파일 fingerprint를 요구합니다.
- `work handoff`: 반환과 같은 코드 공유 확인에 수신자의 Git Username인 `to`를 추가합니다.
- `work accept`: 수신자가 공유 commit을 clean checkout한 뒤 자기 session으로 인계를 수락합니다.
- `work edit`: title/requirements/scope를 수정합니다. Revision이 올라가며 진행 중 작업은 Owner만 수정할 수 있습니다. 완료 작업은 수정하지 않습니다.
- `work cancel`: reason이 필요하고, 진행 중이면 Owner와 이전 실행 정지를 확인합니다.
- `work list --cached`: 오프라인 캐시 조회이며 최신 조회와 구분합니다.
- `work resolve`: 응답 유실로 결과가 불명확한 Push를 원격 이력에서 확인합니다.
- `work flush`: 오프라인 완료 outbox를 최신 Owner·Revision·검증 대상 확인 후 반영합니다.

모든 Work 변경 명령은 최신 Revision을 요구합니다. 상세 JSON 계약은 [Work/Git 계약](docs/design/contracts.md)에 있습니다.

```sh
./devthread doctor
./devthread uninstall
```

제거 시 사용자 수정 지침은 보존합니다. 공유 Work 이력·config·미동기화 Runtime은 유실 방지를 위해 남겨 둡니다.

## 개발·검증

```sh
.venv/bin/python -m unittest discover -s tests -v
# 설정된 네이티브 CLI/인증으로 실제 등록만 확인하는 선택 검증
.venv/bin/python tests/native_smoke.py
```

[설계 목차](docs/design/README.md) · [기능별 상태](docs/design/validation.md) · [라이선스/출처](THIRD_PARTY_NOTICES.md)


## 독립 Team 서버와 오프라인 설치

팀 운영자가 설치한 제품에서 `./devthread team-admin --data TEAM_DATA serve`를 실행하면 다중 프로젝트 Team 서버가 시작됩니다. 원격 운영은 HTTPS 인증서와 키 및 origin을 지정합니다. 프로젝트 등록, 관리자·개발자 발급, 접근 설정 방법은 [Team 연결 계약](docs/design/team.md)을 따릅니다. 개발자 앱에서는 관리자가 제공한 프로젝트 UUID와 개인 웹 키로 명시적으로 연결합니다. Git이 없는 팀 프로젝트도 Team Store를 선택할 수 있습니다.

폐쇄망 배포본은 wheelhouse가 포함된 폴더에서 `python3 devthread install --offline` 한 줄로 설치하고 Codex 또는 Claude Code에서 동일한 Native Skill로 시작합니다. 배포본 빌드 및 Windows·Docker 안내는 [버전·배포 계약](docs/design/versions.md)을 확인하세요.

Team 초기 운영은 관리용 앱 폴더에 Agent 없이 설치한 후 최초 관리자만 한 번 발급합니다. 아래 `TEAM_DATA`는 관리자가 선택한 서버 데이터 디렉터리입니다.

```sh
printf '%s\n' '{"name":"Administrator","username":"admin","role":"admin"}' | ./devthread team-admin --data TEAM_DATA member --stdin
./devthread team-admin --data TEAM_DATA serve
```

발급된 웹 키는 `TEAM_DATA/issued/`에서 확인합니다. 브라우저에 개인 웹 키로 접속해 프로젝트와 개발자를 등록합니다. 운영 서버는 `serve`에 `--host 0.0.0.0 --cert CERT --key KEY --origin https://TEAM_HOST:8765`를 추가합니다. Docker 사용 시 아래와 같이 실행하고 관리 키를 같은 데이터 볼륨에서 관리합니다.

```sh
docker build -t devthread:0.2.0 .
docker run --rm -p 8765:8765 -v TEAM_DATA:/data devthread:0.2.0
```

개발자는 개인 웹 키로 `team-connect`를 실행하고, 관리자가 부여한 별도 발행 키로 `activity-publish --watch`를 실행합니다. 일반 개발과 작업 관리는 기존 Native Skill에서 계속 수행합니다.
