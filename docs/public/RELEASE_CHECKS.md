# 공개 검증 기록

기준: 2026-12-03 14:03 KST. 이 문서는 공개 소스의 오프라인 검증이며 운영 전체의 안전 또는 모델 정확도를 보장하는 인증서가 아니다.

| 구분 | 결과 | 범위 |
| --- | --- | --- |
| 기존 main API | 284통과·5skip·93subtests | Copilot, 보고서, 권한·파일 계약. opt-in 라우트 시험에서만 해당 기능 flag를 켬 |
| 운영 API·워커 사본 | 635통과·7skip | 현장·일일 사진·권한·반려·재제출, 보고서, Vision, 보존 및 배포 도구 |
| 현재 native FE | 36/36시험 파일 통과 | 지도, 사진 캐시/취소/사전 읽기, 현장/주차, 요청/검토, 종료 매장, 세션 |
| 공개 대상 보안 검사 | 통과 | 개인키, AWS/GitHub credential 패턴, 설치 암호/개인정보, 운영 주소·설정 파일, 금지 확장자·경로 |
| Python 구문 | 3.11 문법 검사 통과 | 공개 대상 신규 Python 파일. CI에서도 전체 모듈 compile |

Python 합계919통과·12skip이며 subtests93은 별도다. skip에는 플랫폼·환경 조건이 있으므로 미실행 항목을 통과로 세지 않는다. FastAPI/Starlette의 httpx 호환성 deprecation 경고1개가 있었고 요청 계약 검증은 통과했다. CI의 Linux 실행 결과는 Actions를 기준으로 확인한다.

## 버전과 테스트 경계

기존 main과 AWS가 서로 다른 API 개발 분기를 가진 사실을 숨기지 않기 위해 `src/backend`를 보존하고 현재 운영 사본을 `src/runtime_api`에 분리했다. 두 API를 하나의 Python 프로세스에 섞지 않는다. `tests/runtime`는 독립 프로세스에서 실행한다. 기존 코드의 전체 교체나 두 API 분기의 통합 완료를 주장하지 않는다.

새 테스트의 경로는 공개 디렉터리로 옮겼고, 운영 필드인 surface_type/roi_box를 임시 SQLite fixture에 추가했다. 부분 진척을 설명 없이 등록할 수 있는 현재 계약을 반영했다. 원본 동작을 통과시키기 위해 운영 서버의 코드를 변경하지 않았다. legacy DB load_tables helper와 공정표 prompt는 과거 import 유틸리티의 의존성으로 같이 포함했다.

현재 화면에서 쓰지 않는 예전 데모/분석 패널 테스트10파일은 보존하되 `frontend/tests/run.cjs`에 명시해 현재 native 검증에서 제외했다: daily-surface-review, daily-vision-render, delivery, preferences, readability, requests, scenario, site-time, store, tags. 이들의 통과를 주장하지 않는다. 이전 데모의 전체 브라우저 검증은 별도다.

## 보안 한계와 제외 자료

암호·토큰·개인키·P12·계정/registry/접속 설정·DB 덤프·고객 원본 사진/도면/일정·빌드 로그는 Git 대상이 아니다. 부정 입력 시험의 user:pass@example 형식은 실제 자격증명이 아닌 명시적인 거부 fixture다. 검토된 기존 공개 demo의 합성 fixture만 재사용했다. 폰트 파일은 동봉하지 않으며 시스템 글꼴 fallback을 제공한다.

신규 하드웨어 기기 등록과 이를 붙이는 로컬 관리 웹은 다른 작업에서 수정 중이므로 이 stable 묶음에 포함하지 않는다. 실제 Android 인증, GPU 추론, 외부 카메라 전송, PostgreSQL migration 적용·성능, 24시간 시험, 침투시험과 취약점 부재를 이 결과로 보장하지 않는다. 공개 코드에서 후속 취약점이 발견되면 수정·배포와 필요한 credential 회수를 별도로 진행해야 한다.

이 작업은 AWS 코드를 읽어 대조했으며 서버 파일·서비스·DB·방화벽은 변경하지 않았다. Git push가 자동 AWS 배포를 수행하는 workflow도 추가하지 않았다.
