# Vision 결과 연동 현황 및 요청 초안

기준일: 2026-11-28 (KST)

이 문서는 2026-11-26 Vision 전달 패키지, 2026-11-27 DB 담당자 회신, 저장소 내 일일 Vision API·통합 설계 문서를 구분해 요약한다. 문서에 적힌 계획이나 로컬 작업본은 운영 배포·운영 DB 적용 완료를 뜻하지 않는다.

## 요약

- Vision 추론 패키지는 전달됐다. DINOv2 ViT-B/14 registers + UPerNet 8상태 구성으로 사진을 처리하고 결과 JSON·마스크·오버레이를 저장한다. SAM3는 추론 때 불러오지 않으며 라벨 제작 도구다.
- 전달 패키지의 출력은 표면별 집계이며 `task_mapping=null`, `db_observation_ready=false`다. 실제 작업 ID와 사진 속 개별 대상의 연결은 아직 제공된 결과만으로 완료되지 않는다.
- 별도 `final_model_delivery`는 ROI·대상 단위 처리 코드 소스다. Vision ZIP의 체크포인트·인코더 캐시와 동일 환경에서 로드하고 결과 계약까지 연결하는 검증은 별도다.
- 저장소의 일일 접수 계약은 업로드 → 대기 일일 기록·후보 → 추론 큐 → 후보 결과 → 품질 기반 대표 선정 → 공식 작업 관측으로 이어지는 설계다. 해당 API·마이그레이션·worker가 운영 AWS에 배포됐다는 근거는 없다.
- Vision 전달 자료와 별개로, DB 담당자는 2026-11-27 운영 DB를 읽기 전용으로 확인해 회신했다. 기존 8000 workflow JSON과 8002 `daily_records + task_observations` 사이에 자동 변환 연결은 확인되지 않았다.

## 받은 자료와 확인된 범위

| 자료 | 확인된 내용 | 아직 보장하지 않는 것 |
|---|---|---|
| `aloha_vision_server_20261126.zip` 및 README/START_HERE | 추론 서버 코드·설정·체크포인트·DINOv2 캐시·API 명세·테스트가 포함됨. `POST /v1/infer`는 사진과 선택적 추적 문자열을 받음. 기본 1개 동시 추론이며 처리 중 추가 요청은 `429`와 `Retry-After`를 반환함. | DB에 존재하는 site/location/task ID 확인, ROI 지정, 공식 작업 관측 생성, 보고서 연동, AWS/Linux 성능은 패키지 자체가 보장하지 않음. |
| 별도 `final_model_delivery` 소스 | 승인된 ROI·target 단위 추론과 설치 상태 집계를 위한 소스가 있음. | 이 폴더에 운영용 체크포인트·인코더 캐시가 함께 있는 것은 아님. ZIP과 같은 모델 실행 계약인지 loader smoke 및 동일 입력 결과 비교가 필요함. |
| DB 담당자 회신 (2026-11-27) | public 업무 테이블 20개, 뷰 0개라는 운영 읽기 전용 확인. 8000의 workflow JSON 저장 방식과 8002의 canonical observation API를 구분함. | 회신은 Vision 패키지 또는 AWS 추론 성능 검증이 아님. 별도의 자동 변환 bridge도 확인되지 않음. |
| 저장소 일일 Vision API 작업본 | 업로드, 후보·job claim/result/finalize 및 결과 파일 참조의 계약·로컬 작업 내역이 문서화됨. | PostgreSQL 적용, AWS 배포, 실제 모델 worker 운영 및 전체 E2E 완료를 뜻하지 않음. |

Vision ZIP은 표면별 벽·천장·바닥 집계 결과를 만든다. 이 결과를 개별 벽/바닥 ROI와 실제 작업으로 연결하려면, per-target 결과 계약 또는 검증된 adapter와 승인된 매핑이 필요하다.

## 통합 흐름 초안

1. 인증된 백엔드가 사진 바이트를 파일 API에 업로드하고 파일 ID·크기·SHA-256을 확인한다.
2. 촬영 위치·현지 촬영시각·승인된 구도와 연결해 pending 일일 기록 및 후보를 생성한다. 클라이언트가 임의 ROI나 작업 UUID를 만들지 않는다.
3. DB에 기록된 후보를 worker가 claim하고 인증된 파일 API에서 사진을 받는다. worker는 모델·입력·ROI의 fingerprint를 고정해 재시도 결과를 대조한다.
4. Vision이 결과 JSON 및 마스크·오버레이를 만든다. 같은 장소·날짜·구도·모델·ROI 기준에서 가림·관측 가능 영역·품질 기준을 사용해 대표 후보를 선정한다. 설치율이 높다는 이유만으로 대표를 고르지 않는다.
5. 대표 결과 파일과 provenance를 보존하고, 승인된 대상별 수치만 `daily_records`와 `task_observations`로 투영한다. held/NULL은 0%나 작업 완료로 바꾸지 않는다.
6. 기존 보고서 worker가 저장된 공식 관측을 조회해 주간 PDF를 만든다. JSON 숫자와 보고서 숫자가 서로 다른 계산 경로를 갖지 않게 한다.

초기 처리량 요구는 5개 매장 × 매장당 1장/시간으로 최대 5장/시간, 24시간 기준 최대 120장/일이다. Vision 서버는 기본 단일 추론 처리이므로 백엔드 큐·재시도와 지속 처리량을 함께 검증해야 한다.

## 비전팀에 추가로 요청할 항목 초안

아래는 현재 자료의 공백을 바탕으로 작성한 후속 요청 목록이다. 별도 발신·회신 증거가 확인되지 않은 항목은 이미 요청했거나 받았다고 표시하지 않는다.

### 1. 촬영 위치·구도·대상 매핑

- 현장별 안정적인 site/location 식별자와 표시 이름
- 승인된 촬영 위치와 고정 view/camera key, 촬영 기준·허용 변화 범위
- 사진 내 target별 ROI/key, 공종(wall/floor/ceiling), 측정하는 설치 활동
- 각 target을 해당 일정 주차의 실제 task UUID에 연결한 승인 대응표
- 복수 작업 후보, ROI 중첩, 가림·촬영 불량·해당 작업 없음의 처리 규칙

장소 이름과 공종 분류는 같은 현장·일정에서 후보를 좁히는 데 쓸 수 있다. 최종 저장에는 승인된 UUID 대응이 필요하며, `wall`이라는 이유만으로 벽체 설치와 벽 도장처럼 서로 다른 작업에 같은 비율을 중복 연결하지 않는다.

### 2. 결과 JSON 계약과 예시

- 실제 API 정상 응답 1건과 결과 조회 응답 1건 (합성 또는 비식별 값)
- target 단위 `target_key`, 관측 ROI 픽셀, installed/not-installed/occluded/non-target 수치와 계산 단위
- `observed`/`held`/실패 상태, 품질 플래그·보류 사유·confidence 의미
- 입력 사진 SHA, 모델/체크포인트 식별자, ROI·정책 버전, 결과 파일 ID/SHA 간 연결
- 오류 코드, 재시도/중복 요청 규칙과 기존 ZIP의 surface 집계를 target 단위 계약으로 바꾸는 책임자

### 3. 모델·성능·검증 근거

- 전달 체크포인트와 소스/설정/인코더 캐시의 정확한 버전 및 검증된 SHA 목록
- 환경 설치 절차와 Linux CPU에서의 모델 load/inference smoke 결과
- 설치/미설치 정답이 있는 검증 표본, 공종별 정확도·오차·보류율과 승인 기준
- 모델 코드·가중치·전이 의존성의 라이선스 및 출처 확인 담당자
- CPU/GPU별 peak RAM·VRAM, 1장 지연, 연속 5장/시간 처리 및 동시 요청 한계

Windows CPU에서 측정된 패키지 프로세스 메모리는 AWS 실측이 아니다. 현재 2 GiB급 Lightsail과 API·DB를 함께 둘 경우 cold load·동시 PDF 병행을 별도로 시험해야 한다.

## DB·API 측 현재 확인과 남은 연결

- DB 회신 시 `schedule_task_locations`는 0행이었다. 촬영 장소와 일정 작업의 실제 연결 목록이 필요하다.
- 기존 8000 workflow JSON과 8002 `daily_records + task_observations` 사이에 자동 bridge가 확인되지 않았다.
- 기존 파일 저장소에 result JSON이 일부 등록돼 있지만, 8002 일반 파일 API의 JSON 업로드와 Vision 역할의 JSON 다운로드는 제한돼 있어 전용 계약·권한을 검토해야 한다.
- 오래된 workflow 전용 테이블/migration을 다시 만들라는 근거로 사용하지 않는다. 공식 관측 원본과 저장 경로는 최신 DB 회신 및 현재 API 계약으로 검토한다.

## 상태 판정

| 항목 | 상태 |
|---|---|
| Vision 추론 패키지와 사용 설명 | 받음 |
| 별도 target/ROI 모델 소스 | 받음 |
| 실제 site/location/view/ROI/task UUID 대응표 | 확인 필요 |
| Vision→DB 결과 필드와 파일 권한 연결 | 설계/구현 검토 필요 |
| 운영 PostgreSQL migration 및 AWS API 배포 | 완료 근거 없음 |
| 실제 모델 worker와 2 GiB 서버 적합성 | 미검증 |
| 사진 업로드→추론→대표 선정→공식 관측→주간 PDF E2E | 미검증 |
| AI 관측과 사람의 작업 완료 승인 분리 | 유지해야 하는 기준 |

## 근거 문서

- `DAILY_VISION_DEPLOYMENT_PLAN.md` — 일일 결과·보관·배포 검증 계획
- `../api/daily-vision-intake.md` — 접수·후보·worker 결과 API 초안과 배포되지 않은 범위
- `../planning/2026-11-27-daily-vision-spec.md` — 일일 후보 선택 및 API 설계
- Vision 전달물의 `README_ko.txt`, `START_HERE_ko.txt`, `api_contract.openapi.json`
- DB 담당자 회신 및 2026-11-28 연결 현황 요약 — 저장소 밖 자료이므로 이 저장소에는 운영 DDL·실제 ID를 복사하지 않음
