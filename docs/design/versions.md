# 버전·배포 계약

Core와 프로젝트 Skill은 0.2.0이다. Monitor·Team은 패키지의 별도 버전 상수 및 호환 범위를 사용한다. Work Record와 Project Context Schema는 1, Team API도 1이다. 알 수 없는 데이터 스키마의 수정 및 호환되지 않는 API를 차단하며 관리 명령은 설치 manifest의 Core 버전을 검사한다. 일반 Agent 개발은 독립이다.

배포 폴더에서 `python3 devthread install` 또는 `python3 devthread update`를 실행하고 대상 앱 폴더를 선택한다. Windows는 `python scripts/install.py install` 또는 `python scripts/install.py update`를 사용한다. Linux/WSL은 macOS와 같은 진입점이다. 실제 앱 안에는 프로젝트 Launcher와 선택한 Native Skill을 설치하고 별도 캐시의 fingerprint 기반 전용 Python 환경을 연결한다. 업데이트 이전 설정·로컬 Work·지침을 백업하고 설치 실패 시 관리 대상 파일을 복구한다. 기존 Worker 스키마는 자동 변경하지 않는다.

폐쇄망: `python3 scripts/build-offline.py --output wheelhouse`로 Core와 PyYAML pure-Python wheel을 생성하고 배포 폴더와 함께 전달한다. 대상에서는 `python3 devthread install --offline` 한 줄로 설치하며 외부 다운로드 없이 bundled wheel을 사용한다. Windows는 `python scripts/install.py install --offline`이다. Python 3.11 이상과 Git이 전제다.

Team 서버는 독립적으로 설치 가능하다. Dockerfile은 선택적 배포 경로이며 서버 데이터와 TLS 인증서를 외부 볼륨에 보존한다. 서버 설정 및 키 파일은 OS 접근 권한을 제한한다. 운영 배포 및 플랫폼 실측은 validation.md에서 확인한다.
