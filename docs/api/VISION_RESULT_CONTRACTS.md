# Vision 파일명과 결과 계약

## 사진 이름과 식별자

| 사용 위치 | 형식과 처리 |
| --- | --- |
| 전처리·라벨 검수 | `site_example.json`의 `capture_time.filename_regex`로 원본 파일명의 촬영 날짜·시각을 읽는다. 예시 `sample-20310221-140530.jpg`에서 현지 시각은 `2031-02-21T14:05:30`이다. 복제 접미사와 다운로드 시각은 별도 필드다. |
| 검수 이미지 ID | `<site_id>-<YYYYMMDDTHHMMSS 또는 notime>-<sha1 8자리>`. 해시는 ZIP basename과 내부 entry를 `/`로 연결한 UTF-8 문자열에서 계산한다. ZIP 이름이나 entry를 바꾸면 라벨 연결에 쓰는 ID가 달라진다. |
| 일일 사진 인입 워커 | 현장 프로필의 `capture_pattern`에 `captured_at` 그룹을 두고 `capture_format`과 `timezone`을 설정한다. 시간대와 구도를 확인한 프로필을 활성화한다. `.jpeg`는 업로드 시 `.jpg`로 표준화한다. |
| 파일 API 등록 | `<사진 바이트 SHA-256>.<표준 확장자>`로 업로드한다. 원본 파일명은 인입 기록에 보존한다. `file_id`와 작업 UUID는 별도 식별자다. |
| 11월 26일 서버 ZIP 직접 추론 | `POST /v1/infer`는 JPEG·PNG·WebP와 선택 `reference_id`를 받는다. 업로드 파일명은 결과의 `source.filename`에 basename 최대 240자로 보존한다. `inference_id`마다 `data/results/<inference_id>/` 아래 JSON과 근거 파일을 저장한다. |

인입 워커 테스트의 합성 예시는 `sample-20310221T140530+0900.jpg`, `capture_pattern=(?P<captured_at>\d{8}T\d{6}[+-]\d{4})`, `capture_format=%Y%m%dT%H%M%S%z`, `timezone=Asia/Seoul`이다. 실제 현장에 맞는 패턴과 시간대는 현장 프로필에서 관리한다. [인입 구현](../../src/vision/project_photo_ingress.py) · [전처리 이미지 ID 구현](../../src/vision/state_pipeline/vision_preprocessing/source_adapter.py)

직접 추론 결과의 기본 파일명은 `result.json`, `preview.jpg`, `semantic_mask.png`, `state_mask.png`, `image_content_mask.png`, `{wall,ceiling,floor}_surface_mask.png`, `{wall,ceiling,floor}_installation_overlay.png`, `surfaces_overlay.png`, `installation_overlay.png`이다. 확신도 저장을 설정하면 `state_confidence.npy`가 추가된다.

## 결과를 소비하는 세 가지 경로

| 스키마 | 생성·소비 | 주요 필드와 단위 |
| --- | --- | --- |
| `aloha-vision-service/1.0` | 11월 26일 서버 ZIP의 `POST /v1/infer`·결과 조회 및 CLI | `source.sha256`, `model`, `transform`, `surfaces.{wall,ceiling,floor}`, 품질·근거 파일. 자동 표면 집계의 `installed_fraction`은 0~1 또는 `null`이다. `task_mapping=null`, `db_observation_ready=false`로 반환한다. |
| `vision-result-v2` | 일일 ROI 워커가 일일 API에 제출 | 후보 ID, 사진·모델·ROI fingerprint, 정책 버전, `targets[]`의 개별 ROI 측정과 품질 필드. |
| `vision_output/1.0` | 기존 `/workflow`의 주간 전달 검증기 | `model`, `delivery`, `targets`, `views`, `daily_progress`. 대상·활동별 공정표 매핑과 사진·ROI 증거를 확인한다. |

직접 추론 결과에서 작업별 데이터를 얻으려면 승인된 구도·ROI·작업 매핑이 필요하다. 일일 결과와 주간 전달을 연결하는 단계는 백엔드에서 저장 경로와 현장·주차·작업·미디어 ID를 대조해 검증한다.

## 일일 ROI 결과 `vision-result-v2`

워커는 `POST /api/v1/sites/{site}/vision-jobs/{candidate_id}/result`에 `claim_id`, `input_fingerprint`, `status`를 보낸다. `succeeded`에는 아래 결과가 `result`로 들어가고 `failed`에는 `error_code`가 들어간다. [일일 워커 구현](../../src/vision/project_daily_worker.py)

| 결과 필드 | 의미 |
| --- | --- |
| `schema_version`, `candidate_id` | `vision-result-v2`와 claim된 후보 ID |
| `source_sha256`, `model_fingerprint`, `roi_fingerprint`, `quality_policy_version` | 사진, 검증한 모델, 등록 ROI, 품질 정책 식별값 |
| `targets[].target_key`, `roi_px` | 등록 대상 키, 모델 좌표의 ROI 픽셀 수 |
| `installed_px`, `not_installed_px`, `occluded_px`, `not_target_px`, `other_surface_px`, `invalid_px` | 서로 겹치지 않는 6개 픽셀 수. 합계가 `roi_px`다. |
| `installed_ratio`, `observed_fraction` | 각각 `설치 / (설치 + 미설치)`와 `(설치 + 미설치) / ROI`. 설치율의 분모가 0이면 `null`이다. |
| `mean_confidence` | 의미 분할이 해당 표면과 일치하고 상태가 설치 또는 미설치인 픽셀의 평균 max-softmax. 해당 픽셀이 없으면 0이다. |
| `mean_luma`, `extreme_luma_fraction`, `sharpness_score` | EXIF 보정한 사진의 ROI에서 밝기 평균, 16 이하 또는 245 이상 픽셀의 비율, 4방향 Laplacian의 분산 |
| `review_required` | 품질 검사 하나라도 미달이면 `true`. 이 플래그가 붙어도 분모가 있는 설치율은 원본 결과에 보존된다. |

초기 기준은 ROI ≥500 모델 픽셀, 관측 ≥70%, 가림 ≤20%, 다른 표면+무효 ≤10%, confidence ≥0.70, 선명도 ≥100, 평균 밝기 40~220, 극단 밝기 ≤20%다. 다른 표면+무효의 분자에는 `not_target_px`가 들어가지 않는다. 현장 정답으로 보정한 값은 별도 평가가 필요하다. [ROI 어댑터](../../src/vision/project_roi_adapter.py) · [품질 상수](../../src/vision/vision_quality_policy.py)

## 기존 주간 전달 `vision_output/1.0`

[JSON Schema](vision_output.schema.json)는 저장소의 주간 입력 계약을 작성할 때 사용하는 필드와 자료형을 정의한다. `delivery.status=completed`는 월~금 보고기간 자료 제출의 완료를 나타낸다. `daily_progress[].installed_ratio`는 0~1이며 측정값이 없으면 `null`이다. `box`는 정규화 사진 좌표 `[x0, y0, x1, y1]`다. 검증기는 채택된 관측을 작업별로 묶고 비율을 0~100으로 변환한다.

서버의 체크리스트와 공정표 버전·주차·작업 일치 여부, 대상 및 view 참조, 최신 revision 충돌, box 좌표 순서, 등록 미디어 UUID는 별도로 확인한다. 필드 형식 서술과 운영 데이터의 참조 검증을 함께 적용한다. [주간 전달 검증기](../../src/llm_agent_module/vision_delivery/vision_contract.py) · [계약 테스트](../../tests/test_vision_contract.py)

아래는 필드를 보여주기 위한 합성 예시다. `is_example` 표시가 있으면 운영 계약 검증기가 제출을 거절한다.

```json
{
  "schema_version": "vision_output/1.0",
  "site_id": "SAMPLE-SITE",
  "is_example": true,
  "model": {"source": "model", "model_version": "sample-model"},
  "delivery": {
    "site_code": "sample-site",
    "schedule_version": "v001",
    "week": 7,
    "revision": 1,
    "batch_id": "44444444-4444-4444-8444-444444444444",
    "status": "completed",
    "period_start": "2031-02-17",
    "period_end": "2031-02-21"
  },
  "targets": [{
    "target_id": "W01",
    "surface_type": "wall",
    "name": "샘플 벽",
    "schedule_link": {"wall_board_installation": {"source_task_id": "45"}}
  }],
  "views": [{"view_id": "V01"}],
  "daily_progress": [{
    "date": "2031-02-21",
    "site_id": "SAMPLE-SITE",
    "target_id": "W01",
    "activity_id": "wall_board_installation",
    "source": "model",
    "revision": 1,
    "status": "ok",
    "provisional": false,
    "installed_ratio": 0.42,
    "observed_fraction": 0.85,
    "view_ids": ["V01"],
    "photo_file_id": "22222222-2222-4222-8222-222222222222",
    "box": [0.1, 0.2, 0.8, 0.9]
  }]
}
```
