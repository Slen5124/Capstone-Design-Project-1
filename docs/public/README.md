# 백엔드·GPU 자료 전송 문서

> **최신 확인 (2026-11-27):** 운영 DB 읽기 전용 조회에서 public 업무 테이블 20개, 뷰 0개를 확인했습니다. migration ledger는 확인되지 않아 개별 SQL의 실제 적용 시점까지 증명하지는 못합니다. 최신 구조는 [운영 DB 안내](../architecture/erd-workflow/README.md), Vision 연동 상태는 [Vision 연동 인계 문서](VISION_INTEGRATION_HANDOFF_20261128.md)를 참고하세요. 아래 구축 기록은 작성 당시의 기록입니다.

2026-10-15에 최신화한 Git 공개용 문서 및 DB 스키마다. 서버 상태는 2026-10-12 확인 기록을 기준으로 하며 접속 시 다시 조회한다.

| 문서 | 내용 |
|---|---|
| [코드 데이터 구축 매뉴얼 본문](CODE_DATA_MANUAL.md) | 보고서 4장: 환경·코드·DB 구축, 데이터 등록, GPU 전송, 운영 확인 |
| [백엔드 기능과 DB 구조](BACKEND.md) | FastAPI·SQLAlchemy·PostgreSQL 역할, 파일 저장, 구현 범위 |
| [DB 연결부터 GPU 사용까지](GPU_TRANSFER.md) | 관리자 DB·API 접속, 사용자 읽기 전용 키, ZIP 다운로드, GPU 할당·정리 |
| [PostgreSQL 초기 스키마](../../src/backend/sql/001_initial.sql) | 테이블 10개·관계·인덱스·트리거·검증 제약 |
| [Vision 연동 인계 문서](VISION_INTEGRATION_HANDOFF_20261128.md) | Vision·DB 자료 수신 현황, 미검증 범위, 후속 요청 초안 |
| [Vision 통합 체크리스트](VISION_INTEGRATION_CHECKLIST_20261128.md) | 연동 전 필요한 자료·결정·검증 항목과 완료 조건 |
| [일일 Vision 배포 계획](DAILY_VISION_DEPLOYMENT_PLAN.md) | 접수·결과 처리 흐름과 배포 전 검증 계획 |

## 공개 범위

서버 IP·호스트 이름·로그인 계정·AWS 계정 식별자·개인 이메일·PC 경로·Drive 파일 ID/링크·실제 키·비밀번호·토큰·파일별 체크섬을 넣지 않았다. 실제 운영 설정, 데이터, 실행 도구 ZIP은 별도로 관리한다. SQL은 실제 데이터나 접속 비밀번호 없이 구조만 포함한다.

문서의 `<AWS_HOST>` 같은 값은 입력해야 하는 자리표시자다. 실제 설정값으로 바꾸기 전에는 명령을 실행하지 않는다. 구축 매뉴얼의 DB 계정·DB 이름 자리표시자는 별도 제공되는 백엔드 코드의 db.py 설정과 맞춘다. 실행 파일과 manifest, 알려진 SSH 호스트 키는 관리자가 별도로 제공한다.

## 문서 작성 당시 확인된 상태 (2026-10-12 기록)

- PostgreSQL 초기 SQL은 운영 DB에 이미 적용됐고 테이블이 생성돼 있다.
- FastAPI·SQLAlchemy 구현과 AWS 배포를 완료했으며 DB 연결을 확인했다.
- Google Drive 서버 인증 연결 완료.
- 지정 ZIP를 AWS에 직접 저장하고 파일 크기·체크섬을 확인함.
- GPU 가져오기 도구와 절차 작성 완료.
- GPU의 읽기 전용 키 등록·실제 다운로드·사용 후 키 회수 자동화는 미완료.
- 모델 실행은 팀의 GPU 환경에서 담당함.

## SQL 적용 범위

초기 스키마는 PostgreSQL16의 **새 빈 DB**에 한 트랜잭션으로 적용한다. 기존 운영 DB에는 다시 실행하지 않는다. DB/로그인 역할 생성과 비밀번호 설정은 SQL에 포함하지 않았으며 운영자가 별도로 준비한다.

```bash
psql -h <DB_HOST> -U <DB_USER> -d <DB_NAME> -W -v ON_ERROR_STOP=1 --single-transaction -f src/backend/sql/001_initial.sql
```

비밀번호는 프롬프트에서 입력한다. SQL의 테이블 제약만으로 ZIP 내부 라벨 검수나 파일 바이트 검증, 에이전트 연동이 구현되는 것은 아니다. 운영 DB 적용은 이미 완료됐다. 이번 Git 공개 준비에서는 기존 DB에 다시 적용하거나 별도 새 DB를 만들어 실행하지 않았다.

## 이 브랜치의 범위

공개 문서와 초기 DB SQL을 공유하는 브랜치다. FastAPI·SQLAlchemy 구현 코드는 로컬과 운영 서버에 있지만 이 공개 브랜치에는 포함하지 않았다. 이 브랜치만 받아서는 API 서비스를 실행할 수 없다.

## 2026-11-02 통합 변경

현재 비전 모델은 DINOv2 + UPerNet이다. 신규 DB의 `001_initial.sql`은 모델 종류를 특정 후보 목록으로 제한하지 않으며, 백본과 전처리 도구는 호출자가 명시한다. 등록 예시는 `model_type=dinov2-upernet`, `backbone=dinov2-vit-b14-reg4`다. 전처리 도구는 실제 라벨 제작 출처를 기록하며 모델 교체를 이유로 과거 출처를 바꾸지 않는다.

기존 DB에는 초기 SQL을 재실행하지 않는다. [002_model_metadata.sql](../../src/backend/sql/002_model_metadata.sql)은 초기 스키마를 사용한 DB의 모델 제약·기본값만 변경하는 별도 변경안이다. 운영 스키마와 API의 모델명 검증·필수 필드를 먼저 확인하고 운영자가 적용한다. 이번 저장소 통합에서 DB 접속·마이그레이션·API 연동은 실행하지 않았다.

공개 매뉴얼은 Markdown 한 벌로 관리한다. Word 사본과 실제 자료는 로컬에 보관한다.
