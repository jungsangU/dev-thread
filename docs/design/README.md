# DevThread 설계 원본

2026-12-15 사용자가 권장 설계와 독립 프로젝트·Phase 1 구현 시작을 승인했다. 제품 버전은 0.2.0이며 별도 태그·릴리즈는 생성하지 않았다.

| 문서 | 책임 |
| --- | --- |
| [product-requirements.md](product-requirements.md) | 2026-12-21 확정 전체 제품 요구사항, DT-D01~D09 |
| [team.md](team.md) | Team 다중 프로젝트, 인증, 저장, 연결 장애 및 UI |
| [versions.md](versions.md) | 버전, 업데이트 및 배포 |
| [architecture.md](architecture.md) | 제품 구성·현재 책임·Phase 경계 |
| [contracts.md](contracts.md) | 현재 Work/Git/Owner/검증·CLI 계약 |
| [completion-contracts.md](completion-contracts.md) | 작업 이관·이력·통합 검사·활동 릴레이 |
| [coverage.md](coverage.md) | 전체 지시서 1–29절과 후속 변경 추적 |
| [validation.md](validation.md) | 실제 실행 결과·제약·미검증·다음 범위 |
| [foundation-review.md](foundation-review.md) | 승인 전 실제 자산 분석과 전체 제품 설계안의 역사적 원본 |
| [../../README.md](../../README.md) | 설치·사용 안내 |

최신 확정 제품 요구사항은 product-requirements.md를 따른다. 원래 요구는 사용자 첨부 「붙여넣은 텍스트(1)(2).txt」, Library ID libfile_04a899ca32e48191b8fe85719bc0c446이다. foundation-review의 “승인 전/구현 없음” 문구는 당시의 기록이다. 현재 구현 범위는 이 목차의 현재 계약과 validation을 따른다. 전체 요구의 품질 기준을 구현 편의상 완화하지 않는다.
