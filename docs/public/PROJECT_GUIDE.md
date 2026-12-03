# 전체 프로젝트 코드 안내

기준일: 2026-12-03. 프로젝트 소스를 네 묶음으로 공개했다. 운영 서버의 API·포털·FE·워커 코드를 읽기로 비교했고, 기존 로컬 코드와 다른 경우 현재 운영 모듈을 공개 기준으로 삼았다. 설치 경로·기본 현장과 공개 주소는 설정으로 분리했다. 기존 작업 폴더와 Git index는 보존했다.

| 위치 | 역할 |
| --- | --- |
| `src/backend` | 기존 main의 Copilot·주간 보고서 API. 운영 사본으로 덮어쓰지 않고 보존 |
| `src/runtime_api` | FastAPI, 현장·장소·작업·권한, 파일, Vision 기록, 승인/반려, 보고서, Copilot, SQL migration001–015 |
| `src/portal` | 로그인·계정 승인·세션·현장별 gateway·CSRF·공개 origin 검증 |
| `frontend` | 본사/현장 UI, 간트, 지도, 사진 캐시·사전 읽기, 승인/반려·재제출, 종료 매장, 보고서 |
| `src/vision` | 폴더 입력, 날짜·장소·작업 연결, 시간별 표본, 추론 API 연결, 품질/대표사진 선택, 보존 작업 |
| `src/reporting` | 보고서 job 소비, 근거 검증·사진/PDF 생성·등록 |
| `deploy` | systemd/credential 예시, 인증서·소유자 관리/VPN 도구 |
| `tests`, `frontend/tests` | 합성 데이터와 임시 DB/파일을 사용하는 자동 검증 |

## 개발 실행

Python3.11와 Node.js가 필요하다. Python은 가상환경에서 `python -m pip install -r requirements-dev.txt`; 프런트엔드는 `cd frontend` 후 `npm run build`와 `npm test`를 사용한다. `npm start`는 loopback 정적 미리보기이며 인증된 서비스가 아니다. Python 검증은 저장소 root에서 `python -m pytest -q tests --ignore=tests/runtime`와 별도 프로세스의 `python -m pytest -q tests/runtime`를 실행한다.

애플리케이션은 환경변수·보호된 private config에서 실제 DB URL, 계정/서비스 토큰, 스토리지 경로, 허용 origin, 현장·모델 매핑을 제공해야 한다. `project_app:create_app`은 스키마를 만들지 않는다. 실제 운영 환경을 이 저장소에서 자동으로 복제하거나 공개하지 않는다. 포털의 `ALO_PROJECT_HOME`, `ALO_FRONTEND_ROOT`, 기본 현장 설정과 DB 경로를 대상 환경에 맞춘다.

## 전체 흐름

사진 입력 폴더 → 입력 워커 → 장소·시각·공정표 작업 매핑 → 추론 서비스 → 원본 JSON/산출물 저장 → 하루 품질 통과 후보 중 최신 대표사진 → API/DB → 본사·현장 화면. 승인/반려와 재제출 이력을 보존하며 보고서 워커는 별도 report job을 소비한다. Qwen/GPU·카메라 자동 수집은 별도 설정·서비스가 필요한 연결이다.

## 공개에서 제외한 것

키·토큰·암호·계정 파일, 실제 운영 설정/주소/기기 식별정보, 원본 고객 사진/도면/일정/PDF·DB 덤프, 모델 가중치, SSH 접속 자료, 로컬 시험 산출물·스크린샷·압축파일, 캐시·빌드 산출물은 공개하지 않는다. 기존 공개 검토를 통과한 demo 자료는 예시이며 실제 진행 현황이 아니다.

신규 Android/Apple/Windows 하드웨어 등록은 다른 작업에서 구현 중인 파일이 있어 이번 검증된 묶음에 섞지 않았다. 기존 인증서 전용 접속 도구는 포함했다. 신규 기기 원격 증명 또는 실제 휴대폰 접속 완료를 뜻하지 않는다.

## 배포와 검증 한계

Git push는 AWS 배포가 아니다. 이번 공개는 AWS 설정·서비스·DB·방화벽·계정을 변경하지 않는다. systemd 예시는 자동 enable하지 않으며, 실제 비밀 설정·매핑·모델 파일과 검증된 migration 절차가 필요하다. Linux 권한, 실제 사진 추론 정확도, 외부 GPU/카메라, 24시간 부하, 모바일 인증은 자동 단위시험으로 보장하지 않는다. 현재 공개 검증 결과는 `RELEASE_CHECKS.md`에 별도로 기록한다.

## 서로 다른 API 버전

기존 main은 Copilot/주간 보고서 개발이 더 진행된 부분이 있고, AWS는 Vision/현장 흐름이 별도로 반영된 상태다. 공통 모듈명이 같아 한 Python 프로세스에서 섞지 않는다. 기존 `src/backend`와 현재 운영 `src/runtime_api`를 별도 경로로 보존했다. 통합 완료를 주장하지 않으며 둘을 같은 PYTHONPATH에 넣지 않는다. 포털 운영 entrypoint는 `runtime_api`를 선택한다. 두 API 계열의 후속 통합은 별도 검토 작업이다.

Windows 브라우저 인증서 자동 선택 도구의 `-Origin`에는 본인 서비스의 실제 HTTPS origin을 명시한다. 예제 기본 주소는 접근 권한을 주지 않는 `.invalid` 주소다. 전체 권한은 기기 인증 뒤에도 계정/현장 범위로 검사한다. 운영 사본의 빈 `COPILOT_TASK_ALIASES.json`은 개인정보 없는 초기값이며 현장별 별칭은 별도 검토해 채운다.
