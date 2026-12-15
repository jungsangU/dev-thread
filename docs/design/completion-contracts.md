# 이관, 통합 검사, 활동 전달 계약

## 작업 저장소 전환과 이력

프로젝트에 원격을 추가해도 기존 로컬 작업은 로컬에 남는다. 사용자 요청 시 `work migrate --remote origin`이 원격 Work 브랜치에서 UUID를 비교한다. 미존재 UUID만 한 커밋에 넣고, 완전히 일치하는 레코드는 건너뛰며, 내용이 다른 동일 UUID는 적용을 거부한다. `--apply`는 사용자가 공유 전환을 승인한 경우에 사용한다. UUID, Revision, 상태, Owner, 실행 식별자와 결과를 유지한다.

전용 Git Object Store와 Index로 Work 브랜치만 갱신한다. 원격 Push 전 기록한 이관 저널은 응답이 불명확할 때 로컬 갱신을 멈춘다. 같은 원격으로 다시 조회하면 수락 여부를 확인한다. 모든 레코드의 원격 내용이 일치해야 설정을 Git으로 바꾼다. 기존 YAML과 로컬 Revision 이력은 보관하며 하나의 공식 저장소를 사용한다. `work history UUID`는 현재 원본의 Revision을 읽고, 이관 전 이력은 같은 PC의 로컬 보관본에서 확인한다. 이력 저장이 도입되기 전 이미 덮어쓴 버전은 복원할 수 없다.

## 개발 완료와 Git 통합

개발 완료는 요구사항 충족 기록과 해당 코드 지문에 대한 검사 성공을 뜻한다. 검사 전후가 동일한 깨끗한 Git 체크아웃일 때 검사한 소스 커밋을 함께 기록한다. `work publish UUID --revision N --branch refs/heads/BRANCH`는 그 커밋이 지정 원격 브랜치에 포함되었는지 확인한다.

`work integrate UUID --revision N --branch refs/heads/BRANCH`는 프로젝트의 `integration_branch` 설정과 일치하는 원격 대상 브랜치에 소스 커밋이 들어 있고, 현재 체크아웃이 동일한 깨끗한 원격 tip일 때 `integration_checks` 또는 기본 `checks`를 실행한다. 검사 전후 코드 지문 및 기록 직전 원격 tip이 모두 일치해야 통합을 기록한다. Git merge, rebase, 커밋 및 소스 Push는 사용자가 수행한다. 이전 검증에 소스 커밋이 확인되지 않은 작업은 자동으로 공개·통합 처리할 수 없다.

## Monitor와 Team

`./devthread monitor --web`은 프로젝트가 일치하는 로컬 Codex·Claude Code 로그에서 허용 활동과 토큰 수치만 읽는다. `./devthread team --web`은 프로젝트 작업 원본을 사용하며 Monitor 실행과 무관하다. 두 기능은 기본 루프백 서버와 매번 생성되는 웹 접근 토큰을 사용한다. Agent가 없는 관측·협업 서버는 `python3 devthread install --agent none`으로 대상 프로젝트에 설치할 수 있다. 프로젝트 실행기와 Work Store만 준비하고 네이티브 스킬이나 Agent 설정 없이 각각 호출한다. 픽셀 오피스의 캐릭터는 관측 세션이 있을 때만 나타난다. 이동, 타이핑, 오류 표현은 확인된 이벤트에 연결한다. 모션은 표현이며 실시간 연결·파일 귀속·비용이 확인되지 않으면 Unknown으로 남긴다. 기존 SpecThread 그래픽의 사용권을 확인할 수 없어 이번 캔버스와 원본 픽셀 도형을 별도로 작성했다.

여러 PC의 활동을 모으려면 Team 실행 환경에 `DEVTHREAD_TEAM_PUBLISHERS`로 개발자 이름과 각각의 충분히 긴 고유 토큰을 JSON 객체로 지정한다. 참여 PC에는 자신의 토큰만 `DEVTHREAD_TEAM_PUBLISH_TOKEN`으로 제공하고 `./devthread activity-publish HTTPS_URL --watch`를 실행한다. HTTPS 프록시는 `POST /api/activity`만 Team의 루프백 포트로 전달하고 업스트림 Host 헤더를 `127.0.0.1:<Team 포트>`로 전달한다. 브라우저 Work API는 루프백에서 운영한다. 발행용 토큰은 작업 열람·등록·수정 권한을 부여하지 않는다. 발행자 표시는 토큰의 이름으로 결정하며 작업 Owner는 기존 Work Record 기준이다.

활동 API에는 제한된 이벤트 이름, 해시한 세션 식별자, 관측 시각, Work UUID와 숫자 사용량만 전달한다. 원본 로그, 명령 출력, 프로젝트 절대 경로 및 인증 정보를 활동 데이터에 포함하지 않는다. Team 활동은 메모리에만 두며 마지막 수신 시점부터 90초 뒤 삭제한다. 다른 PC의 Agent를 실행하는 기능은 없다. 협업 Work는 Git 공유 환경에서 기존 작업 브랜치를 사용한다. Git 원격이 없는 프로젝트에서 작업 등록과 편집은 Team이 열린 프로젝트의 기존 로컬 파일에 기록한다. 여러 PC에서 동일 로컬 스토어를 쓰는 별도 운영 구성은 배포 검증이 필요하다.
