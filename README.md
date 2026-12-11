# Development of an AI-Powered Construction Management Support System for Global Retail Stores

**종합설계프로젝트 1 · Team Aloha (알로하)**

경북대학교 SW중심대학 학부생중심 산학협력프로젝트 · 2026학년도 2학기

## 공개 소스 업데이트 (2026-12-11)

최근 프런트엔드 JavaScript·CSS·빌드 연결과 합성 회귀 검사를 동기화했습니다. 현장 AI 작업의 최신 유효 사진·분석값 표시와 주차 경계 및 반려·재제출 보호를 포함합니다. 현장 알림·제출·대화 번역 모듈을 분리하고 대화의 수신자 선택·필수 본사 포함·알림과 열람 구분·일시 연결 실패 복구를 정리했습니다.

**공개 범위는 검토된 화면 코드·합성 테스트·안내 문서입니다.** 새 운영 API·인증/발급·관리자 도구의 원본과 운영 템플릿은 이번 공개분에 포함하지 않습니다. 공개 저장소의 기존 서버 코드는 이전에 검토된 스냅샷이며 운영 전체의 최신 백업으로 간주하지 않습니다. 실제 사진·보고서·모델 가중치·운영 주소·계정·비밀 설정도 공개하지 않습니다.

현재 모듈과 검사 방법은 [프런트엔드 안내](src/frontend/README.md)와 [이번 공개 범위](docs/public/PUBLIC_UPDATE_20261211.md)를 참고하세요. Git 반영은 AWS 배포가 아닙니다.

## 이전 구현·검증 기록 (2026-12-03)

- AWS의 API·포털, Vision 런타임·표면 워커·사진 인입 워커, 보고서 워커와 공정표 하네스의 기동·자동시작을 확인했다. API와 Vision health는 HTTP 200이었다. 서비스 기동과 모델 정확도 검증은 구분한다.
- 현장 입력 폴더의 사진을 등록된 장소·촬영 시각·공정표 작업에 연결하고 결과 JSON과 일일 대표 사진을 관리한다. 품질 기준을 통과한 후보 중 현지 날짜별 가장 최근 사진을 선택하며, 원본 결과·반려·재제출 이력을 보존한다.
- HTTPS·로그인·현장별 권한을 적용한 제한 공개 환경을 운영한다. 접속 허용과 담당자 승인 절차가 적용되며, 비공개 접속 주소·계정·토큰은 저장소에 포함하지 않는다.
- 등록된 두 현장의 화면과 사진 미리보기의 사전 다운로드·캐시 재사용을 시험했다. 시연용 합성 사진/진행률은 실제 시공 증거와 구분한다.
- Qwen 답변 생성, 실제 카메라 자동 전송, 현장 정답 정확도와 표면 관측값의 전체 공정률 환산 기준은 별도 검증 범위다. 24시간 안정성 시험 완료를 이 문서에서 주장하지 않는다.
- 로컬 학습 전달본과 AWS 운영 가중치는 별개다. [최종 모델 전달본 안내](docs/public/FINAL_MODEL_DELIVERY.md)와 [워커 계약 시험 범위](docs/public/VISION_WORKER_TEST_STATUS.md)를 참고한다.

등록 기기의 HTTPS 인증 코드·회수 절차와 기존 갤럭시 설치 안내는 [웹 기기 인증 운영 안내](deploy/device-auth/OPERATIONS.md)를 따른다. 이전 공개 인증 코드와 운영의 최신 기기 등록 도구는 구분하며 새 하드웨어 키 등록 구현은 이번 공개 범위에 포함하지 않는다.

## API 기준과 전체 코드

업무 API의 구현 경로는 `src/backend` 한 곳으로 정리했습니다. 공개본의 서버 코드는 해당 공개 시점의 검토된 스냅샷이며 이후 운영 전용 변경은 별도 관리합니다. 이번 업데이트는 공개 프런트엔드와 합성 계약 검사에 한정합니다.

## 전체 코드와 개발 실행

API·DB, 현재 FE·로그인, Vision·보고서 워커와 배포 도구를 포함한 [전체 프로젝트 안내](docs/public/PROJECT_GUIDE.md)를 참고하세요. 자동 검증 범위와 미확인 항목은 [공개 검증 기록](docs/public/RELEASE_CHECKS.md)에 정리했습니다. 운영 비밀 설정·모델 가중치·고객 원본 자료는 별도로 관리합니다. Git push만으로 AWS에 배포되지는 않습니다.

## 프로젝트 소개

글로벌 리테일 매장의 현장 사진으로 시공 상태를 분석하고, 서버에 저장한 분석 결과와 공정표를 바탕으로 Agent가 근거 있는 보고서·질의응답을 제공하는 시스템을 개발합니다. 벽·천장 상태와 관측 가능한 ROI의 설치 비율을 분석하며, 전체 공정률 환산은 별도 기준이 필요합니다.

기존 과제는 알로요가 매장의 고객 동선·존 분석이었습니다. A안(현장 사진 기반 공사 진행 모니터링)과 B안(개략 공사비·공급업체 견적)을 검토한 뒤, 2026년 9월 19일 팀 내부 회의에서 A안을 우선 선택했습니다. 당시에는 필요한 자료를 알로요가 측에서 제공하기 어려우면 B안으로 전환하는 조건도 검토했습니다. 현재는 A안으로 확정되어 진행 중입니다. [9월 19일 팀 회의록](https://github.com/Slen5124/Capstone-Design-Project-1/blob/main/docs/meetings/2026-09-19-weekly.md)과 [과제 변경 경위·기획 자료 요약](docs/planning/project-background.md)에 배경을 정리했습니다.

현재 기본 모델은 **DINOv2 + UPerNet**입니다. 세부 흐름은 [현재 비전 파이프라인](docs/planning/current-vision-pipeline.md)에 정리했습니다.

벽·천장 설치 상태와 가림을 구분합니다. 관측 설치율을 실제 공정률로 환산하는 기준은 공정표 작업과 함께 별도로 합의해야 합니다.

| 항목 | 내용 |
| --- | --- |
| 참여기업 | Alo Yoga |
| 기업 멘토 | Andy Choe |
| 팀명 | Team Aloha (알로하) |
| 공식 과제명 | Development of an AI-Powered Construction Management Support System for Global Retail Stores |
| 교내 지도교수 | 정설영 |
| 산학 지도교수 | 김일경 |
| 팀 | 경북대학교 2조 |
| 수행 기간 | 2026학년도 2학기 |

## 시스템 설계와 구현 계획

**기준: 2026년 11월 2일 · 현장 4곳 라벨 완료, 현장 단위 교차검증(LOSO) 40회 완료, 기본 모델 DINOv2 + UPerNet 확정**

사람이 검수한 라벨로 **"관측 가능한 영역 안에서 얼마나 설치됐는지"** 를 학습합니다. 코드는 전부 `src/vision/state_pipeline/`에 있습니다.

```
현장 사진 ZIP ─▶ 자동 분할 초안 (사진마다 LabelMe 형식 폴리곤 JSON)
             ─▶ [1차] qa_v3        폴리곤 정리 · 중복 제거 · 대표 기준으로 벽/천장 보정
             ─▶ [2차] vp auto      구도(view) 묶기 · ROI 초안 · 카메라 위치/흔들림 검사 · 표본 · 상태 라벨 초안
             ─▶ [검수] vp review   브라우저 검수 화면(할 일 목록 + 편집 화면): 구도 · 대상 · ROI · 설치 상태 라벨 승인
             ─▶ [export]           이미지 + semantic / target / visibility / state 마스크 + train/val/test 분할
             ─▶ [학습] train       동결 DINOv2 ViT-B/14 + UPerNet,
                                   헤드 2개(물체 8클래스 / 설치 상태 6클래스: 벽·천장 미설치·설치, 가림, 대상 아님)
             ─▶ [추론]             사진 → 상태 맵 → ROI별 설치율 + 확신도 → 일별 값
                                   → 확신도 높은 항목은 자동 보고, 낮은 항목은 사람 검수 → vision_output.json ─▶ 백엔드 · 에이전트
```

| 항목 | 상태 |
| --- | --- |
| 전처리 · 검수 · export · 학습 · 추론 코드 | 구현 완료, 단위 테스트 통과 (vision_preprocessing 104 · qa_v3 83 · qa_v2 42) |
| 데이터 (현장 4곳, 익명 SITE_A~D) | 사람 검수 라벨 A 397장(+ 전파 라벨 490장) · B 74장 · C 88장 · D 30장. 벽 2~6면, B·C·D는 천장 포함 |
| 실험 설계 | 현장 하나씩을 시험용으로 비우는 현장 단위 교차검증: 4 fold × 시드 3개 × 디코더 3종 + Linear 하한선 = 40회. 분할 · 지표 · 통계 방법은 실행 전에 고정 |
| 결과 (11/1) | 새 현장 벽 설치율 오차(MAE) 평균 **UPerNet 5.44%p** · Linear 5.86 · DPT 6.04 · MLP 6.52. UPerNet이 MLP·DPT보다 유의하게 낮음(Linear와는 차이 없음). ±10%p 이내 80%, 완료 판정 F1 0.92 |
| 서비스 추론 결정 | 추론 기법(TTA·작은 ROI 확대)과 시간축 보정(VCC)은 평균 오차를 줄이지 못해 기본값에서 끔. 대신 확신도 상위 50%만 자동 보고하면 오차 4.32%p → 나머지는 사람 검수 |
| 진행 중 | 논문 제출(UCWIT 2026, 11/5) · 큰 인코더(DINOv2 ViT-L) 실험(SITE_A 4.53 → 3.28%p, 나머지 현장 진행 중) · 백엔드 · 에이전트 연동 |
| 다음 계획 | 추가 현장 · 철거 구간 라벨 보강, 천장 · 바닥 대상 추가 학습, 라벨링 보조 도구를 Apache-2.0 구성으로 교체 후 재학습 |

### 주요 결과 (현장 단위 교차검증, 2026-11-01)

학습에 쓰지 않은 현장의 날짜×벽 설치율 MAE(%p, 낮을수록 좋음). 동결 DINOv2 ViT-B/14 위에서 디코더만 바꿨고, 시드 3개 평균 ± 표준편차(Linear는 시드 1개)입니다. 굵은 글씨는 열별 최저 오차(또는 최고값)입니다.

| 디코더 | 파라미터 | SITE_A | SITE_B | SITE_C | 평균 A·B·C | SITE_D (철거·재시공) | 벽 mIoU | ±10%p 이내 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **UPerNet** | 4.10M | **4.45 ± 0.17** | **4.10 ± 0.49** | 7.76 ± 0.35 | **5.44 ± 0.32** | **9.33** | **63.6%** | 80.4% |
| Linear (하한선) | 0.05M | 5.45 | 5.12 | 7.02 | 5.86 | 15.08 | 58.1% | **80.9%** |
| DPT | 4.50M | 6.23 ± 0.50 | 4.55 ± 0.34 | 7.33 ± 0.42 | 6.04 ± 0.29 | 15.29 | 61.7% | 78.8% |
| MLP | 1.05M | 7.68 ± 0.55 | 5.17 ± 0.12 | **6.70 ± 0.49** | 6.52 ± 0.28 | 10.55 | 57.8% | 75.8% |

- UPerNet 대비 평균 차이(짝지은 부트스트랩 B=10,000, 95% 신뢰구간): MLP +1.08 [0.64, 1.57], DPT +0.60 [0.19, 1.01]로 유의, Linear +0.12 [−0.46, 0.72](공통 시드 0)로 차이 없음.
- 추론 기법과 시간축 보정(UPerNet 평균): 기본 5.44 → 반전·다중 배율 5.45 → 작은 ROI 확대 5.67 → 단순 인과 보정 6.38 → VCC 5.76. 확신도 상위 50%만 자동 보고하면 4.32.
- SITE_D는 철거로 설치율이 실제로 줄어드는 특수 현장이라 평균에서 빼고 따로 보고합니다. 예외 목록(사람도 판정하기 어려운 행)을 빼도 순위는 같습니다(UPerNet 5.17 · Linear 5.55 · DPT 5.77 · MLP 6.23).

결과 요약과 다음 계획은 [현재 비전 파이프라인](docs/planning/current-vision-pipeline.md)에 정리했습니다. 사진 · 라벨 · 가중치 · 실험 결과 원본은 공개하지 않습니다.

실험 규격은 [`PROTOCOL.md`](src/vision/state_pipeline/vision_preprocessing/train/loso/PROTOCOL.md), 실행 방법(데이터 준비 · 명령어 · 결과 저장)은
[`DATA_SETUP.md`](src/vision/state_pipeline/vision_preprocessing/train/loso/DATA_SETUP.md)에 있습니다.

사용 방법은 [`src/vision/state_pipeline/README.md`](src/vision/state_pipeline/README.md), 새 현장 추가는
[`NEW_SITE_GUIDE_ko.md`](src/vision/state_pipeline/vision_preprocessing/docs/NEW_SITE_GUIDE_ko.md), 설계 결정과 데이터 계약은
[`AI_HANDOFF.md`](src/vision/state_pipeline/vision_preprocessing/docs/AI_HANDOFF.md)를 참고합니다.

기획 문서:

- [현재 비전 파이프라인](docs/planning/current-vision-pipeline.md)
- [과제 변경 경위·기획 자료 요약](docs/planning/project-background.md)
- [시스템 구조도·팀별 일정 분석](docs/planning/02-03-analysis.md)
- [Git 산출물·이슈 초안·PR 순서](docs/planning/git-deliverables-plan.md)

## 최신 운영 DB 전체 명세

[최신 운영 DB 전체 명세](docs/architecture/operating-db/README.md)는 2026년 12월 11일 운영 DB를 읽기 전용으로 조회한 **3개 업무 스키마, 43개 테이블, 451개 필드**를 다룹니다. 전체 필드와 관계, 제약조건, 인덱스, 트리거 및 함수 시그니처를 [구조 JSON](docs/architecture/operating-db/schema.json)과 함께 제공합니다. 실제 업무 데이터와 접속 정보, 비밀 설정, 함수 본문은 포함하지 않습니다. 이 명세는 조회 시점의 구조 기록이며 복구용 전체 백업이나 설치 SQL이 아닙니다.

[005 단계 ERD와 업무 흐름](docs/architecture/erd-workflow/README.md), [11월 한국어 상세 트리](docs/architecture/DB_한국어_상세_트리.md), [설계 결정](docs/planning/2026-11-09-db-design-decisions.md)은 과거 설계 기록입니다. 과거 20개 테이블 및 12개 호환 뷰 자료를 최신 명세와 구분해 사용합니다.

[업무 API 코드와 연결 안내](docs/api/README.md)에는 인증·현장 제출·검토·변경 요청·보고서 API와 OpenAPI 명세가 있습니다. 로컬 구현이며 PostgreSQL 통합 검증과 운영 배포는 별도 작업입니다.

## Vision 결과 연동 현황 (2026-12-02 기준)

| 영역 | 확인 범위 |
| --- | --- |
| 추론 모델 | 운영 UPerNet 런타임과 로컬 DINOv2/UPerNet 학습 전달본을 구분한다. SAM3 라벨 제작과 운영 추론을 혼동하지 않는다. |
| DB·작업 연결 | 등록된 현장/장소/촬영시각과 공정표 작업 매핑을 이용한다. 원본 결과와 품질 판정·반려 이력을 분리한다. |
| API·워커 | 운영 API, Vision 런타임/표면 워커/사진 인입과 보고서 워커의 기동을 확인했다. 공개 소스만으로 운영 배포가 완성되지는 않는다. |
| 검증 | 합성 입력·가짜 API를 사용하는 계약 CI와 실제 모델 추론·현장 정확도 시험은 별개다. |

자세한 범위와 미검증 사항은 [최종 모델 전달본 안내](docs/public/FINAL_MODEL_DELIVERY.md) 및 [워커 테스트 상태](docs/public/VISION_WORKER_TEST_STATUS.md)를 참고한다.

## Python 개발 환경

프로젝트 워커의 최소 지원 버전은 Python 3.11이며 `.python-version`에 선언한다. 개발·CI 의존성의 단일 원본은 `requirements-dev.txt`다. `tests/requirements.txt`는 이 파일을 참조한다.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q tests/test_project_daily_worker.py tests/test_project_photo_ingress.py tests/test_project_daily_closer.py tests/test_project_roi_adapter.py
```

GitHub Actions의 `Vision worker checks`는 Ubuntu/Python 3.11에서 같은 검사를 실행한다. 운영 DB·서비스 토큰·GPU·모델 가중치 없이 동작한다. CPU 모델 추론용 의존성은 별도 `deploy/vision/requirements-runtime.lock.txt`로 관리하며 CI에서 설치하지 않는다.

## 협업 공간

팀의 일정·회의·자료는 협업 공간에서 관리한다. 공개 저장소에는 공개 가능한 코드와 문서만 반영하며 비공개 협업 링크·운영 접근 정보는 포함하지 않는다.

## 저장소 구성

| 경로 | 내용 |
| --- | --- |
| [`src/vision/state_pipeline/`](src/vision/state_pipeline/) | **비전 파이프라인.** 1차 전처리(`qa_v3`, `qa_v2`), 2차 전처리 · 검수 앱 · export · 학습 · 추론(`vision_preprocessing`) |
| [`docs/planning/`](docs/planning/) | 현재 시공 분석 과제의 구조·일정 분석 및 구현 기획 |
| [`docs/meetings/`](docs/meetings/) | 공개 가능 여부를 검토한 회의 요약 |
| [`docs/proposal/`](docs/proposal/) | 최초 배정 과제(고객 동선·Zone 분석) 제안서 요약. 방향 전환 이전의 배경 자료 |
| [`docs/references/`](docs/references/) | 논문·기술문서 레퍼런스 및 리뷰 |
| [`docs/public/`](docs/public/) | 백엔드 공개 문서와 SQL 안내 |
| [`prototype/public-demo/`](prototype/public-demo/) | 가상 자료 기반 웹 시연 (실제 AI·서버 연동 전) |
| `data/` | 로컬 데이터 작업 공간 (Git 추적 제외) |

프로젝트 방향 전환의 배경은 [9월 17일 킥오프 회의록](docs/meetings/2026-09-17-client-kickoff.md)에 정리되어 있습니다.

협업 및 커밋 규칙은 [기여 가이드](CONTRIBUTING.md)를 참고합니다. 기업 내부 자료(현장 사진, 분할 결과, 검수 저장소, 학습 가중치)는 공개 저장소에 올리지 않으며,
저장소 안의 문서는 현장 이름을 `SITE_A` 처럼 익명화해 적습니다. 원본 데이터는 Git 추적에서 제외된 로컬 작업 폴더에서만 다룹니다.

## 팀원

| 이름 | 역할 |
| --- | --- |
| 이윤한 | 비전 팀 리드: 모델 학습·추론·학습 테스트 |
| 강태웅 | 비전 데이터 전처리 |
| 강원준 | Agent·RAG |
| 김병조 | DB·백엔드 |

세부 기술 선택과 업무 일정은 [파이프라인](docs/planning/current-vision-pipeline.md)과 [팀별 일정 분석](docs/planning/02-03-analysis.md)을 참고합니다.
