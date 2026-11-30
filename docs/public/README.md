# 백엔드·GPU 자료 전송 문서

기존 DB·API·AWS 설명은 2026-10-15 기준 기록이며 서버 상태는 접속 시 다시 조회한다. 2026-12-01 추가한 Vision 워커 현황은 아래 테스트 문서의 날짜와 검증 범위를 따른다.

| 문서 | 내용 |
|---|---|
| [코드 데이터 구축 매뉴얼 본문](CODE_DATA_MANUAL.md) · [Word](CODE_DATA_MANUAL.docx) | 보고서 4장: 환경·코드·DB 구축, 데이터 등록, GPU 전송, 운영 확인 |
| [백엔드 기능과 DB 구조](BACKEND.md) | FastAPI·SQLAlchemy·PostgreSQL 역할, 파일 저장, 구현 범위 |
| [DB 연결부터 GPU 사용까지](GPU_TRANSFER.md) | 관리자 DB·API 접속, 사용자 읽기 전용 키, ZIP 다운로드, GPU 할당·정리 |
| [PostgreSQL 초기 스키마](../../src/backend/sql/001_initial.sql) | 테이블 10개·관계·인덱스·트리거·검증 제약 |
| [일일 Vision 배포 계획](DAILY_VISION_DEPLOYMENT_PLAN.md) | 단계별 설계·검증 계획; 배포 완료 기록은 아님 |
| [Vision 워커 테스트 상태](VISION_WORKER_TEST_STATUS.md) | 격리 테스트 결과와 미검증 범위 |

## 공개 범위

서버 IP·호스트 이름·로그인 계정·AWS 계정 식별자·개인 이메일·PC 경로·Drive 파일 ID/링크·실제 키·비밀번호·토큰·파일별 체크섬을 넣지 않았다. 실제 운영 설정, 데이터, 실행 도구 ZIP은 별도로 관리한다. SQL은 실제 데이터나 접속 비밀번호 없이 구조만 포함한다.

문서의 `<AWS_HOST>` 같은 값은 입력해야 하는 자리표시자다. 실제 설정값으로 바꾸기 전에는 명령을 실행하지 않는다. 구축 매뉴얼의 DB 계정·DB 이름 자리표시자는 별도 제공되는 백엔드 코드의 db.py 설정과 맞춘다. 실행 파일과 manifest, 알려진 SSH 호스트 키는 관리자가 별도로 제공한다.

## 확인된 상태

> 아래 운영 항목은 2026-10-15 기준 기록이며 현재 상태를 보증하지 않는다.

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

공개 문서와 초기 DB SQL, Vision 워커·인입·마감 소스, 비밀값 없는 systemd 예시, 합성 테스트를 포함한다. FastAPI·SQLAlchemy 운영 API 구현, 사진, 운영 매핑·토큰, 모델 가중치는 포함하지 않는다. 워커는 비공개 API selection runtime과 승인된 모델·현장 설정이 있어야 실행 가능하며, service 예시는 설치·활성화를 뜻하지 않는다. 격리 테스트 결과와 한계는 [Vision 워커 테스트 상태](VISION_WORKER_TEST_STATUS.md)를 확인한다.
