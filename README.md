# DevThread v0.1.0

Manage Work. Develop Freely.

Codex·Claude Code의 자연어 개발 방식을 유지하면서 작업 등록·공유·소유권·검증 결과를 관리하는 독립 CLI입니다. Core는 Agent나 LLM을 실행하지 않습니다.

현재 상태: Phase 1 Core 구현 및 31개 결정적 테스트 통과. 네이티브 Agent 등록 검증은 실행 환경 접근 제한(Codex)과 인증 부재(Claude)로 미확인입니다. 전체 Phase 1 실사용 판정은 **NOT_APPLICABLE**입니다. [실제 검증 결과](docs/design/validation.md)를 확인하세요.

## 설치

Python 3.11 이상과 Git이 필요합니다. 현재 검증 플랫폼은 macOS/POSIX입니다. Windows 잠금 지원은 아직 구현하지 않았습니다.

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/devthread --version
```

이 작업 환경에는 `.venv/bin/devthread` 설치를 완료했습니다. 전역 Python·Agent 설정은 변경하지 않았습니다.

## 대상 프로젝트 초기화

기존 또는 비어 있는 Git 프로젝트에서 실행합니다. 원격 저장소 생성과 소스코드 Commit·Push는 사용자가 수행합니다.

```sh
/path/to/dev-thread/.venv/bin/devthread --project /path/to/project init --agent both --share-work
```

`--share-work`는 Work Record만 자동 Commit·Push하도록 허용합니다. 소스코드와 프로젝트 문서는 자동 공유하지 않습니다. 이를 생략하면 Direct Development용 지침만 구성하고 공유 Work 쓰기를 차단합니다. 기존 AGENTS.md·CLAUDE.md에 명확히 구분한 관리 블록을 추가하며 사용자 규칙을 보존합니다. 재초기화는 기존 정보를 재사용합니다.

Agent 터미널의 PATH에 설치 실행 파일 디렉터리를 추가하거나 해당 가상환경을 활성화하세요. 이후 평소대로 `codex` 또는 `claude`를 실행합니다. Wrapper·MCP·추가 LLM API Key가 필요하지 않습니다.

## 작업 등록과 관리 개발

“로그인 오류를 고치는 작업을 등록해줘”는 등록만 수행합니다. “등록된 작업을 가져와 실행해줘”는 최신 작업 조회·범위 검토·Owner 확보 후 구현합니다. “지금 바로 수정해줘”와 같은 직접 개발에는 Work 생성을 강제하지 않습니다.

자연어 해석은 Agent가 담당합니다. Core의 직접 등록 예시:

```sh
devthread work add --stdin <<'JSON'
{"title":"로그인 오류 수정","requirements":{"purpose":"만료 세션 재로그인","items":["만료 상태를 감지한다"],"acceptance":["만료 세션 검사가 통과한다"]}}
JSON
devthread work list
devthread work show WORK_UUID
```

작업을 claim하기 전에 다른 Owner의 진행 작업·변경 범위·의존성을 Agent가 검토합니다. `claim` 성공 응답이 원격 Owner 반영 확인입니다. 이후 작업의 최신 Revision과 동일한 session 값을 사용합니다.

```sh
devthread work claim WORK_UUID --revision 1 --stdin <<'JSON'
{"session":"unique-native-session-id"}
JSON
```

`.devthread/config.yaml`의 `checks`에 프로젝트가 요구하는 실제 명령을 argv 배열로 지정합니다. 비어 있으면 완료를 허용하지 않습니다.

```yaml
checks:
  - [python3.11, -m, unittest, discover, -s, tests]
```

```sh
devthread quality run WORK_UUID --session unique-native-session-id
devthread work complete WORK_UUID --revision 2 --stdin <<'JSON'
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
devthread doctor
devthread uninstall
```

제거 시 사용자 수정 지침은 보존합니다. 공유 Work 이력·config·미동기화 Runtime은 유실 방지를 위해 남겨 둡니다.

## 개발·검증

```sh
.venv/bin/python -m unittest discover -s tests -v
# 설정된 네이티브 CLI/인증으로 실제 등록만 확인하는 선택 검증
.venv/bin/python tests/native_smoke.py
```

[설계 목차](docs/design/README.md) · [기능별 상태](docs/design/validation.md) · [라이선스/출처](THIRD_PARTY_NOTICES.md)
