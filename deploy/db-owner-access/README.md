# 내 PC 전용 DB 접근

등록 완료 후 Windows `graph` 계정에서 프로젝트 폴더의 PowerShell을 연다. 아래 `sql`은 전용 SSH 터널을 자동으로 열고 SQL 파일을 트랜잭션으로 실행한 뒤 터널을 닫는다. 오류가 나면 롤백된다. 결과 행은 콘솔에 출력된다. SQL 파일은 민감한 내용을 포함하면 프로젝트에 저장하지 않는다.

```powershell
.venv-schedule/Scripts/python.exe deploy/db-owner-access/owner_access.py sql C:\path\query.sql
```

다른 DB 클라이언트를 사용하려면 다음 명령을 켜 둔다. `127.0.0.1:15432`, DB `alo_db`, 사용자 `alo_db_owner`로 접속한다. 종료는 해당 터미널에서 Ctrl+C다. 비밀번호는 현재 Windows 계정의 DPAPI로 보호된 별도 로컬 파일에 있으므로 운영자가 필요할 때만 안전하게 읽는다.

```powershell
python deploy/db-owner-access/owner_access.py tunnel
```

서버 호스트키는 `aws/connection.local.json`의 known_hosts를 엄격히 확인한다. 다른 사용자가 이미 포트를 사용하면 SSH가 실패한다. SQL 실행기는 자체 터널의 수신 성공을 확인한 후에만 DB 암호를 읽는다. 외부 PostgreSQL 포트를 열지 않는다. 신규 기기는 따로 등록해야 한다. 키와 암호는 `%LOCALAPPDATA%\AloYoga\db-owner`에 보관하며 프로젝트나 OneDrive로 복사하지 않는다. 관리자·SYSTEM 및 서버의 root 복구 경로는 별도 예외다.

2026-12-02 실제 검증 기준, 전용 역할은 `alo_db`에서 기존 업무 테이블의 조회·추가·수정·삭제를 할 수 있으며 다른 DB 접속, 일반 스키마의 테이블 생성, 역할 생성은 거부된다. PostgreSQL 기본 TEMP 권한에 의한 임시 테이블은 생성할 수 있다. 서비스의 `alo_app`과 데모의 `alo_demo_api` 연결, 서버 내부 `postgres`의 peer 복구 경로는 별도 유지한다. DB 접근을 웹 계정 권한과 혼동하지 않는다.

SSH는 서버가 실제로 관측하는 클라이언트 공인 IP를 허용해야 한다. 핫스팟 등에서는 IP 확인 사이트와 서버에 도착하는 주소가 NAT 때문에 다를 수 있다. 네트워크가 바뀌어 연결이 안 되면 서버에서 확인한 실제 출발지 주소를 기준으로 접속 허용 상태를 점검한다. 기존 공유 PEM은 운영 SSH에서 제거했으며 관리용 전용 SSH 키는 DB 터널용 키와 별도다.

최초 설치용 `init`은 자격증명을 덮어쓰지 않는다. 서버 등록은 별도 절차가 필요하며, 단순한 키 생성이 서버 등록 완료를 뜻하지 않는다. SQL 실행에는 psycopg 3가 필요하며 이 프로젝트의 `.venv-schedule`에 설치되어 있다.

`init` 중 오류로 중단되었다면 같은 명령은 기존 폴더를 덮어쓰지 않는다. 서버에 해당 공개키를 등록하지 않은 초기 실패에 한해 `%LOCALAPPDATA%\AloYoga\db-owner`의 잔여물을 확인해 정리한 뒤 다시 실행한다. 이미 서버에 등록한 키라면 삭제하거나 재생성하기 전에 서버 등록과 복구 경로를 함께 정리해야 한다.
