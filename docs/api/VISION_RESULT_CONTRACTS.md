# Vision 파일명과 결과 계약

## 사진 이름과 식별자

| 사용 위치 | 형식과 처리 |
| --- | --- |
| 전처리·라벨 검수 | `site_example.json`의 `capture_time.filename_regex`로 원본 파일명의 촬영 날짜·시각을 읽는다. 예시 `sample-20310221-140530.jpg`에서 현지 시각은 `2031-02-21T14:05:30`이다. 복제 접미사와 다운로드 시각은 별도 필드다. |
| 검수 이미지 ID | `<site_id>-<YYYYMMDDTHHMMSS 또는 notime>-<sha1 8자리>`. 해시는 ZIP basename과 내부 entry를 `/`로 연결한 UTF-8 문자열에서 계산한다. ZIP 이름이나 entry를 바꾸면 라벨 연결에 쓰는 ID가 달라진다. |
| 일일 사진 인입 워커 | [인입 프로필 예시](../../deploy/vision/ingress.example.json)에 따라 촬영 시각과 시간대를 설정한다. `.jpeg`는 업로드 시 `.jpg`로 표준화한다. |
| 파일 API 등록 | `<사진 바이트 SHA-256>.<표준 확장자>`로 업로드한다. 원본 파일명은 인입 기록에 보존한다. `file_id`와 작업 UUID는 별도 식별자다. |
| 11월 26일 서버 ZIP 직접 추론 | `POST /v1/infer`는 JPEG·PNG·WebP와 선택 `reference_id`를 받는다. 업로드 파일명은 결과의 `source.filename`에 basename 최대 240자로 보존한다. `inference_id`마다 `data/results/<inference_id>/` 아래 JSON과 근거 파일을 저장한다. |

파일명에서 읽은 촬영 시각, 사진 바이트의 해시, 백엔드에서 등록한 작업 ID를 각각 기록한다. [인입 구현](../../src/vision/project_photo_ingress.py) · [전처리 이미지 ID 구현](../../src/vision/state_pipeline/vision_preprocessing/source_adapter.py)

직접 추론 결과의 기본 파일명은 `result.json`, `preview.jpg`, `semantic_mask.png`, `state_mask.png`, `image_content_mask.png`, `{wall,ceiling,floor}_surface_mask.png`, `{wall,ceiling,floor}_installation_overlay.png`, `surfaces_overlay.png`, `installation_overlay.png`이다. 확신도 저장을 설정하면 `state_confidence.npy`가 추가된다.

## 결과 형식

| 형식 | 생성·소비 | 연결에 쓰는 값 |
| --- | --- | --- |
| `aloha-vision-service/1.0` | 11월 26일 서버 ZIP의 `POST /v1/infer`·결과 조회 및 CLI | 사진·모델 해시, 좌표 변환, 표면별 설치율, 품질과 근거 파일. 자동 표면의 `installed_fraction`은 0~1 또는 `null`이다. |
| `surface_result` | [일일 표면 워커](../../src/vision/surface_daily_worker.py)가 런타임의 자동 표면 결과를 확인해 일일 API에 제출 | `VisionJobResult.surface_result`에 원본 결과·해시, 품질과 파일 근거를 담는다. |
| `vision-result-v2` | [일일 ROI 워커](../../src/vision/project_daily_worker.py)가 등록된 개별 ROI 결과를 일일 API에 제출 | `VisionJobResult.result`의 `targets[]`에 대상별 측정값을 담는다. |
| `vision_output/1.0` | 기존 `/workflow`의 주간 전달 검증기 | `model`, `delivery`, `targets`, `views`, `daily_progress`. 대상·활동별 공정표 매핑과 사진·ROI 증거를 확인한다. |

일일 API의 요청 필드와 자료형은 [Project API OpenAPI](PROJECT_API.openapi.json)의 `VisionJobResult`, `VisionSurfaceArtifact`, `VisionResultArtifact`, `VisionTargetResult`를 참조한다. `vision-jobs/{candidate_id}/result`에 성공을 제출할 때는 작업에 맞는 `surface_result` 또는 `result`를 사용한다. 실패는 `error_code`로 제출한다. [API 경로 목록](ENDPOINTS.md)

## ROI 지표 확인

설치율은 `설치 / (설치 + 미설치)`, 관측률은 `(설치 + 미설치) / ROI`다. 설치율의 분모가 0이면 `null`이다. 6개 집계 항목의 픽셀 수를 합하면 모델 좌표의 ROI 픽셀 수와 같다. 대상 표면과 일치하는 설치·미설치 픽셀에서 평균 confidence를 계산하며, 해당 픽셀이 없으면 0으로 기록한다.

품질 검사를 통과하지 못한 결과에는 `review_required=true`가 붙는다. 계산 가능한 설치율은 원본 결과에 남으므로, 공식 관측으로 사용할 때 품질 플래그도 함께 확인한다. 사진 지표와 임계값의 계산 기준은 [ROI 어댑터](../../src/vision/project_roi_adapter.py)와 [품질 상수](../../src/vision/vision_quality_policy.py)를 따른다.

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
