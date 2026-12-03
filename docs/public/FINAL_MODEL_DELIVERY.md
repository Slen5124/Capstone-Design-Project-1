# 최종 모델 전달본과 운영 런타임

갱신: 2026-12-02 (Asia/Seoul).

## 2026-11-26 실증 전달 기준

팀에 전달한 기준 패키지는 `aloha_vision_server_20261126.zip`이다. 모델은 `aloha-joint-five-city-seed0-epoch4`이며 ViT-B/14 registers와 UPerNet을 사용한다.

| 패키지 항목 | 용도 |
| --- | --- |
| `weights/vision_best.pt` | 5도시 통합 학습의 seed 0, best epoch 4 체크포인트 |
| `model_cache/` 아래 `model.safetensors` | 학습 때 사용한 동결 DINOv2 인코더. 정확한 위치는 `provenance/model_manifest.json`의 `encoder_path`에 있다. |
| `config/model.json` | 1024×576 입력, 8개 의미 분할 클래스와 8개 설치 상태 클래스 설정 |
| `package_manifest.json`, `provenance/model_manifest.json` | 파일 경로와 SHA-256 확인 |

기존에 받은 ZIP을 사용한다. 압축을 푼 뒤 `START_HERE_ko.txt`의 환경에서 `python verify_package.py`로 파일을 확인한다. 모델·인코더 파일과 해시 목록은 기존 팀 전달본을 사용한다. 저장소의 일일 워커도 패키지와 체크포인트 해시를 검사한다. [일일 워커 구현](../../src/vision/project_daily_worker.py)

평가 항목은 [5도시 통합 모델 평가](VISION_MODEL_EVALUATION.md), 직접 추론과 일일·주간 결과 형식은 [Vision 파일명과 결과 계약](../api/VISION_RESULT_CONTRACTS.md)을 참조한다.

## 이전 학습·로컬 추론 소스

`final_model_delivery/final_model`은 DINOv2 + UPerNet의 학습·로컬 추론용 전달본이다. 폴더 이름만으로 AWS에서 사용하는 가중치 또는 현장 정확도 승인이 끝난 모델이라고 판단하지 않는다. 전달본에 checkpoint가 포함되지 않은 경우 승인된 가중치와 공개 인코더 캐시는 별도로 준비해야 한다.

전달본의 대상 헤드와 시공상태 헤드는 구분한다. 8상태 규격은 벽 보드 미설치/설치, 천장 패널 미설치/설치, 바닥 마감 미설치/설치, 가림, 비대상이다. 6상태 가중치는 바닥 상태를 판정하는 데 사용할 수 없다. 코드·설정의 클래스 순서와 실제 checkpoint 메타데이터를 확인해야 한다.

`backend_contract.py`는 요청 초안을 만드는 코드다. 전달본만 실행해서 운영 사진 업로드·DB 저장·간트 반영까지 완료되는 것은 아니다. 실제 연결은 별도 API·인입 워커·추론 런타임·작업 매핑이 담당한다.

## 운영 확인과 남은 검증

2026-12-02 운영 서버를 읽기 전용으로 확인했다. API·포털, Vision 런타임·표면 워커·인입 워커, 보고서 워커, 공정표 하네스가 모두 `active/enabled`였고 API 및 Vision health는 HTTP 200이었다. 따라서 과거 전달본 README의 “Vision worker 비활성” 설명은 현재 운영 상태에 적용하지 않는다.

현재 운영 추론은 별도 UPerNet 런타임과 등록된 모델·현장/장소/작업 설정을 사용한다. SAM3는 라벨 제작과 구분하며 이 전달본 설명만으로 운영 추론 호출을 주장하지 않는다. Qwen 답변 생성과 카메라 자동 전송은 이 확인 범위에 포함하지 않는다.

서비스 기동, API 계약 검사, 실제 정답 사진에 대한 현장 정확도 검증은 서로 다른 완료 조건이다. 표면 관측 비율은 전체 작업 공정률과 같지 않다. 품질 기준을 통과한 후보 중 현지 날짜별 가장 최근 사진을 선택하며, 원본 결과·유효 판정·반려 이력을 보존한다. 모델 정확도 승인과 전체 공정률 환산 기준은 별도로 검증해야 한다.

## 개발과 CI

최소 Python 3.11, 개발 의존성은 루트 `requirements-dev.txt`를 사용한다. GitHub Actions의 `Vision worker checks`는 가짜 API와 합성 배열/사진으로 워커·인입·일일 마감·ROI 계약을 검사한다. 운영 서버·DB·실사진·모델 가중치·GPU·API 토큰을 요구하지 않는다.

자세한 확인 범위는 [Vision 워커 테스트 상태](VISION_WORKER_TEST_STATUS.md)를 참고한다. 운영 접근 주소·인증정보·가중치·비공개 API 실행 패키지는 공개 문서에 포함하지 않는다.
