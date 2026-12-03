# 웹 기기 인증 운영 안내

기준: 2026-12-03. 공개용 코드와 절차이며 실제 인증서, 기기 목록, 주소, 접속 설정, 암호는 포함하지 않는다.

## 접속 흐름

등록 기기 → HTTPS client 인증 → nginx → 계정 로그인 → 현장별 권한 검사 → API.

- 웹은 유효한 등록 인증서와 대응 개인키 소유 증명을 모두 요구한다. 공인 IP가 바뀌어도 이 조건은 같다. IP 허용만으로 우회하지 않는다.
- 인증서 통과는 계정 로그인을 대신하지 않는다. 역할·현장 권한·CSRF 검사를 유지한다.
- 인터넷 웹 서버에서는 휴대폰의 MAC 주소를 확인할 수 없다. MAC 허용 목록을 사용하지 않는다.
- SSH·VPN 접속 권한은 웹 기기 인증과 별개다. 인증서를 설치한다고 VPN 앱을 설치하거나 VPN에 연결하는 것은 아니다.

## 공개된 구성요소

| 파일 | 역할 |
| --- | --- |
| `device_auth_config.py` | 공개 client 인증서 검증, 등록 지문과 TLS 검증 결과를 모두 요구하는 nginx map 생성 |
| `manage_device.py` | root 관리자 승인 등록·회수, 잠금, 원자적 파일 교체, 백업, nginx 검사 실패 시 복원 |
| `local_admin.py` | 소유자 관리 도구의 공개 메타데이터 조회·회수. 일반 사용자 API가 아님 |

운영 서버에서는 `/opt/alo-device-auth`의 코드를 root 소유로 관리한다. 공개 인증서 목록과 trust bundle은 `/etc/alo-device-auth`, gate는 `/etc/nginx/snippets/alo-device-gate.conf`에 둔다. 코드만 복사해서 초기화하거나 기존 registry를 덮어쓰지 않는다. 기존 nginx vhost의 client TLS 검증 설정도 필요하므로 이 폴더는 단독 설치 프로그램이 아니다.

## 기존 갤럭시 설치

기존 승인 기기에 전달한 암호화 P12에만 해당한다. 새 기기 등록 방식으로 재사용하지 않는다.

1. 신뢰하는 전송 경로로 본인 휴대폰에 P12 한 개를 전달한다. 설치 암호는 별도 경로에서 확인한다.
2. 갤럭시 설정의 **인증서 설치 → VPN 및 앱 사용자 인증서**에서 설치한다. **Wi-Fi 인증서**가 아니다. 화면 잠금과 P12 설치 암호를 요구할 수 있다.
3. Chrome에서 관리자가 제공한 HTTPS 주소를 열고 해당 사용자 인증서를 선택한 뒤 기존 계정으로 로그인한다. 메뉴 명칭은 Android/One UI 버전에 따라 다를 수 있다.
4. Wi-Fi를 끈 이동통신 환경에서 확인한다. 인증서 선택창이 없으면 Chrome을 완전히 종료하고 새 연결로 재시도한다.
5. 설치와 접속을 확인한 뒤 Download의 P12 전송 사본을 삭제한다. 분실·유출 시 관리자가 즉시 회수한다.

P12는 암호화되어도 복사할 수 있는 개인키 묶음이다. 기존 휴대폰 방식은 TPM 또는 Android 하드웨어에 고정된 비내보내기 키를 증명하지 않는다. Quick Share 전송 성공도 휴대폰 설치·인증서 선택·5G 접속 성공을 뜻하지 않는다. 실제 기기 접속은 별도 확인이 필요하다.

## 신규 기기 정책과 미구현 범위

- 기존 승인 PC·휴대폰 키와 인증서는 유지한다.
- 신규 기기는 하드웨어 내부 비내보내기 키와 서버측 기기 증명을 사용하는 방향이다. 미지원 기기를 소프트웨어 키로 자동 대체하지 않는다.
- Android 등록 앱, KeyChain 브라우저 연동, 서버측 원격 증명 검증, VPN 기기 고정은 아직 구현되지 않았다.
- 아래 관리 CLI는 **관리자가 이미 승인한 공개 인증서**를 등록하는 도구다. 원격 증명이나 등록 승인 자체를 자동으로 제공하지 않는다.

## 승인 등록·회수

공개 인증서의 출처와 SHA-256을 별도 확인한 관리자만 실행한다. 개인키를 서버에 보내지 않는다.

```sh
sudo python3 /opt/alo-device-auth/manage_device.py register \
  --certificate /root/approved-device.cer --label approved-device

sudo python3 /opt/alo-device-auth/manage_device.py disable \
  --sha256 <COMPLETE_64_HEX_SHA256>
```

`<COMPLETE_64_HEX_SHA256>`는 실제 승인 목록의 값으로 바꾼다. 비활성화된 인증서를 묵시적으로 재활성화하지 않는다. nginx graceful reload 이전 연결은 남을 수 있으므로 회수 검사는 반드시 새 TLS 연결로 한다. 회수 전에 다른 관리자 인증서와 독립적인 SSH 복구 경로를 확보한다.

## 검증과 배포

```sh
python -m pip install -r deploy/device-auth/requirements-checks.txt
python -m unittest discover -s tests -p test_device_auth_config.py
python -m unittest discover -s tests -p test_local_certificate_admin.py
```

CI는 인증서 용도·만료·입력 검증, 비활성 지문 차단, IP 우회 부재, 메타데이터 제한, 회수 대상 확인을 검사한다. 실제 nginx/TLS 연결, TPM·휴대폰 설치, 네트워크 이동, 원격 증명 검증을 대신하지 않는다.

운영 반영 전 현재 파일·SHA와 기기 목록을 대조하고 root 전용 백업을 만든다. 필요한 코드만 교체하고 `nginx -t` 후 필요한 경우에만 reload한다. 변경 후 등록 기기 HTTPS 200, 무인증서 차단, 무로그인 API 401, 기존 사용자 권한 유지와 서비스 상태를 확인한다. 실패하면 해당 변경 파일을 복원하고 다시 검사한다.

P12/PFX, 개인키, 설치 암호, 실제 registry/trust bundle, SSH 접속 설정, 개인 기기 식별정보와 운영 로그는 Git에 올리지 않는다. 개인키는 AWS에도 업로드하지 않는다.
