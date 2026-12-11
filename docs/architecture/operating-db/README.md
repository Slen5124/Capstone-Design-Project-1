# 최신 운영 DB 전체 명세

2026년 12월 11일 운영 PostgreSQL의 시스템 카탈로그를 읽기 전용으로 조회한 **애플리케이션 구조 메타데이터 전체 명세**다. 조회 범위는 시스템 스키마를 제외한 `public`, `collaboration`, `copilot_search` 3개 스키마이며, **저장 테이블 43개·필드 451개**를 포함한다. 아래 정의와 같은 원본 구조는 [기계 판독용 schema.json](schema.json)에 있다.

이 문서의 최신 기준은 아래 조회 시각이다. 운영 변경 이후에는 새 조회와 대조해야 한다. 실제 업무 행, 사진·보고서, 접속 주소·DB 이름·비밀번호·토큰, 함수 본문과 실행 시점 시퀀스 값은 포함하지 않는다. 이 자료는 DB를 재구축할 수 있는 전체 DDL·백업·설치 SQL·마이그레이션 또는 보안 감사 결과가 아니며, 업무 API의 전체 동작을 검증했다는 뜻도 아니다.

## 조회 기준과 범위

| 항목 | 확인값 |
| --- | --- |
| 조회 시각 (UTC) | `2026-12-11T14:11:02.041289+00:00` |
| 조회 시각 (한국 표준시, UTC+09:00) | `2026-12-11T23:11:02.041289+09:00` |
| PostgreSQL | `16.16 (Ubuntu 16.16-0ubuntu0.24.04.1)` |
| 트랜잭션 읽기 전용 | `on` |
| 출처 | 운영 애플리케이션 PostgreSQL 카탈로그 |
| 포함 스키마 | `collaboration`, `copilot_search`, `public` |
| 명세 형식 버전 | 1 |
| 제외 범위 | 시스템 카탈로그 자체, 업무 행 값, 인증 정보·접속 상세, 함수 본문·루틴 ACL, 기본 ACL(default privileges), rewrite rules, 스토리지 세부 설정, 확장 구현 내부·vector 연산자 내부, 실행 시점 시퀀스 값 |

카탈로그에 등록된 확장 이름·버전·타입과 루틴 서명은 아래에 기록한다. 확장의 구현 소스·바이너리·함수 본문은 포함하지 않는다. 스키마·테이블 ACL은 카탈로그 원문을 보존하며 역할의 비밀번호나 접속 정보는 포함하지 않는다.

## 전체 수량

| 스키마 | 저장 테이블 | 필드 | 제약 | 인덱스 | 트리거 | 루틴 서명 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `collaboration` | 14 | 110 | 93 | 35 | 0 | 1 |
| `copilot_search` | 2 | 22 | 3 | 3 | 0 | 0 |
| `public` | 27 | 319 | 293 | 99 | 5 | 42 |
| **합계** | **43** | **451** | **389** | **137** | **5** | **43** |

| 그 밖의 구조 | 수량·상태 |
| --- | --- |
| 일반 뷰 / 구체화 뷰 / 외부 테이블 | 0 / 0 / 0 |
| 시퀀스 | 0 |
| 사용자 스키마의 독립 타입 / 확장 | 1 / 2 |
| RLS 사용 테이블 / 강제 RLS 테이블 / 정책 | 0 / 0 / 0 |
| 파티션 테이블 / 파티션 / 상속 관계 | 0 / 0 / 0 |

RLS와 정책 수량은 DB 카탈로그의 상태다. 애플리케이션 계정·현장별 접근 제어의 구현이나 실제 권한 시험을 대신하지 않는다. 43개 루틴 중 프로젝트 루틴은 6개, `vector` 확장 소속은 37개이며 아래에서 구분한다.

## 스키마와 ACL

ACL의 원문 표기는 `권한을 받은 역할=권한/부여한 역할`이다. 빈 수신자는 `PUBLIC`을 뜻한다. NULL인 ACL은 카탈로그에 명시된 별도 ACL이 없다는 의미이며, 모든 권한이 없다는 뜻으로 해석하지 않는다.

| 스키마 | DB 설명 | ACL 원문 |
| --- | --- | --- |
| `collaboration` | — | `{postgres=UC/postgres,alo_app=U/postgres}` |
| `copilot_search` | — | `{postgres=UC/postgres,alo_app=U/postgres,alo_db_owner=U/postgres}` |
| `public` | standard public schema | `{pg_database_owner=UC/pg_database_owner,=U/pg_database_owner,alo_db_owner=U/pg_database_owner}` |

## 테이블 찾기

| 테이블 | 필드 | 제약 | 인덱스 | 트리거 |
| --- | ---: | ---: | ---: | ---: |
| [`collaboration.discipline_settings_changes`](#table-collaboration-discipline_settings_changes) | 8 | 3 | 1 | 0 |
| [`collaboration.membership_changes`](#table-collaboration-membership_changes) | 9 | 5 | 1 | 0 |
| [`collaboration.membership_discipline_changes`](#table-collaboration-membership_discipline_changes) | 8 | 4 | 1 | 0 |
| [`collaboration.membership_disciplines`](#table-collaboration-membership_disciplines) | 3 | 4 | 1 | 0 |
| [`collaboration.punch_event_files`](#table-collaboration-punch_event_files) | 4 | 5 | 3 | 0 |
| [`collaboration.punch_events`](#table-collaboration-punch_events) | 13 | 12 | 5 | 0 |
| [`collaboration.punch_items`](#table-collaboration-punch_items) | 19 | 18 | 4 | 0 |
| [`collaboration.site_chat_attachments`](#table-collaboration-site_chat_attachments) | 4 | 5 | 3 | 0 |
| [`collaboration.site_chat_messages`](#table-collaboration-site_chat_messages) | 12 | 11 | 5 | 0 |
| [`collaboration.site_chat_reads`](#table-collaboration-site_chat_reads) | 4 | 3 | 1 | 0 |
| [`collaboration.site_chat_recipients`](#table-collaboration-site_chat_recipients) | 4 | 3 | 2 | 0 |
| [`collaboration.site_device_link_events`](#table-collaboration-site_device_link_events) | 9 | 7 | 2 | 0 |
| [`collaboration.site_device_links`](#table-collaboration-site_device_links) | 9 | 9 | 5 | 0 |
| [`collaboration.site_disciplines`](#table-collaboration-site_disciplines) | 4 | 4 | 1 | 0 |
| [`copilot_search.turn_embeddings`](#table-copilot_search-turn_embeddings) | 7 | 1 | 1 | 0 |
| [`copilot_search.turn_lexical`](#table-copilot_search-turn_lexical) | 15 | 2 | 2 | 0 |
| [`public.agent_reports`](#table-public-agent_reports) | 12 | 11 | 2 | 0 |
| [`public.change_requests`](#table-public-change_requests) | 14 | 13 | 3 | 0 |
| [`public.daily_records`](#table-public-daily_records) | 26 | 24 | 8 | 0 |
| [`public.files`](#table-public-files) | 10 | 12 | 3 | 0 |
| [`public.gt_datasets`](#table-public-gt_datasets) | 10 | 8 | 2 | 0 |
| [`public.locations`](#table-public-locations) | 9 | 6 | 3 | 0 |
| [`public.model_versions`](#table-public-model_versions) | 14 | 10 | 3 | 0 |
| [`public.organizations`](#table-public-organizations) | 3 | 2 | 1 | 0 |
| [`public.portal_access_tokens`](#table-public-portal_access_tokens) | 4 | 2 | 2 | 0 |
| [`public.portal_accounts`](#table-public-portal_accounts) | 21 | 12 | 4 | 0 |
| [`public.question_archives`](#table-public-question_archives) | 7 | 5 | 3 | 0 |
| [`public.schedule_sources`](#table-public-schedule_sources) | 5 | 6 | 4 | 0 |
| [`public.schedule_task_locations`](#table-public-schedule_task_locations) | 4 | 4 | 2 | 0 |
| [`public.schedule_tasks`](#table-public-schedule_tasks) | 21 | 25 | 8 | 3 |
| [`public.schedules`](#table-public-schedules) | 7 | 6 | 3 | 0 |
| [`public.site_deletions`](#table-public-site_deletions) | 8 | 7 | 3 | 0 |
| [`public.site_lifecycle_requests`](#table-public-site_lifecycle_requests) | 15 | 16 | 4 | 0 |
| [`public.site_memberships`](#table-public-site_memberships) | 5 | 5 | 2 | 0 |
| [`public.site_purge_jobs`](#table-public-site_purge_jobs) | 6 | 5 | 2 | 0 |
| [`public.sites`](#table-public-sites) | 13 | 8 | 3 | 1 |
| [`public.task_event_files`](#table-public-task_event_files) | 4 | 4 | 1 | 0 |
| [`public.task_events`](#table-public-task_events) | 12 | 18 | 11 | 1 |
| [`public.task_observations`](#table-public-task_observations) | 13 | 14 | 3 | 0 |
| [`public.users`](#table-public-users) | 5 | 5 | 2 | 0 |
| [`public.vision_location_mappings`](#table-public-vision_location_mappings) | 23 | 20 | 4 | 0 |
| [`public.vision_photo_candidates`](#table-public-vision_photo_candidates) | 38 | 34 | 8 | 0 |
| [`public.weekly_reports`](#table-public-weekly_reports) | 10 | 11 | 5 | 0 |

## 전체 테이블·필드·제약·인덱스

필드의 `NULL 허용=false`는 NOT NULL이다. `—`는 해당 메타데이터가 미설정 또는 빈 값이라는 뜻이다. 기본식의 `—`는 기본값 없음이며 SQL 리터럴 `NULL`과 구분한다. identity·generated는 카탈로그 원문 코드로 표시한다(빈 값=설정 없음, identity `a`=ALWAYS·`d`=BY DEFAULT, generated `s`=저장 생성열). 이번 조회에는 identity·generated 설정이 없다. 설명은 DB에 등록된 코멘트 원문이며, 별도 추정 설명을 추가하지 않았다.

제약 종류는 `p`=기본키, `u`=고유, `f`=외래 키, `c`=CHECK, `t`=제약 트리거, `x`=배제다. 이번 조회의 389개 제약은 기본키 43개·고유 52개·외래 키 119개·CHECK 174개·제약 트리거 1개다. SQL 정의의 비한정 참조명은 카탈로그 원문이며, 외래 키의 참조 스키마·필드는 별도로 함께 표시한다. 인덱스는 제약을 지원하는 기본키·고유 인덱스까지 포함하므로 제약 수량과 합산하지 않는다.

<a id="table-collaboration-discipline_settings_changes"></a>

### `collaboration.discipline_settings_changes`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=ar/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | — | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `code` | `character varying(48)` | false | — | — | — | — | — |
| 4 | `actor_id` | `uuid` | false | — | — | — | — | — |
| 5 | `before_settings` | `jsonb` | true | — | — | — | — | — |
| 6 | `after_settings` | `jsonb` | false | — | — | — | — | — |
| 7 | `reason` | `text` | false | — | — | — | — | — |
| 8 | `created_at` | `timestamp with time zone` | false | — | — | — | — | — |

#### 제약 (3개)

- `discipline_settings_changes_actor_id_fkey`: 종류 `f`, 필드 `["actor_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (actor_id) REFERENCES users(id)
```

- `discipline_settings_changes_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `discipline_settings_changes_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE
```

#### 인덱스 (1개)

- `discipline_settings_changes_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX discipline_settings_changes_pkey ON collaboration.discipline_settings_changes USING btree (id)
```

#### 트리거 (0개)

없음.

<a id="table-collaboration-membership_changes"></a>

### `collaboration.membership_changes`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=ar/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | — | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `user_id` | `uuid` | false | — | — | — | — | — |
| 4 | `actor_id` | `uuid` | false | — | — | — | — | — |
| 5 | `operation` | `character varying(16)` | false | — | — | — | — | — |
| 6 | `before_state` | `jsonb` | true | — | — | — | — | — |
| 7 | `after_state` | `jsonb` | false | — | — | — | — | — |
| 8 | `reason` | `text` | false | — | — | — | — | — |
| 9 | `created_at` | `timestamp with time zone` | false | — | — | — | — | — |

#### 제약 (5개)

- `membership_changes_actor_id_fkey`: 종류 `f`, 필드 `["actor_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (actor_id) REFERENCES users(id)
```

- `membership_changes_operation_check`: 종류 `c`, 필드 `["operation"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (operation::text = ANY (ARRAY['add'::character varying, 'remove'::character varying, 'set_default'::character varying]::text[]))
```

- `membership_changes_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `membership_changes_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE
```

- `membership_changes_user_id_fkey`: 종류 `f`, 필드 `["user_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (user_id) REFERENCES users(id)
```

#### 인덱스 (1개)

- `membership_changes_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX membership_changes_pkey ON collaboration.membership_changes USING btree (id)
```

#### 트리거 (0개)

없음.

<a id="table-collaboration-membership_discipline_changes"></a>

### `collaboration.membership_discipline_changes`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=ar/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | — | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `user_id` | `uuid` | false | — | — | — | — | — |
| 4 | `actor_id` | `uuid` | false | — | — | — | — | — |
| 5 | `before_codes` | `jsonb` | false | — | — | — | — | — |
| 6 | `after_codes` | `jsonb` | false | — | — | — | — | — |
| 7 | `reason` | `text` | false | — | — | — | — | — |
| 8 | `created_at` | `timestamp with time zone` | false | — | — | — | — | — |

#### 제약 (4개)

- `membership_discipline_changes_actor_id_fkey`: 종류 `f`, 필드 `["actor_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (actor_id) REFERENCES users(id)
```

- `membership_discipline_changes_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `membership_discipline_changes_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE
```

- `membership_discipline_changes_user_id_fkey`: 종류 `f`, 필드 `["user_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (user_id) REFERENCES users(id)
```

#### 인덱스 (1개)

- `membership_discipline_changes_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX membership_discipline_changes_pkey ON collaboration.membership_discipline_changes USING btree (id)
```

#### 트리거 (0개)

없음.

<a id="table-collaboration-membership_disciplines"></a>

### `collaboration.membership_disciplines`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `site_id` | `uuid` | false | — | — | — | — | — |
| 2 | `user_id` | `uuid` | false | — | — | — | — | — |
| 3 | `discipline_code` | `character varying(48)` | false | — | — | — | — | — |

#### 제약 (4개)

- `membership_disciplines_pkey`: 종류 `p`, 필드 `["site_id", "user_id", "discipline_code"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (site_id, user_id, discipline_code)
```

- `membership_disciplines_site_id_discipline_code_fkey`: 종류 `f`, 필드 `["site_id", "discipline_code"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `collaboration.site_disciplines` `["site_id", "code"]`.

```sql
FOREIGN KEY (site_id, discipline_code) REFERENCES collaboration.site_disciplines(site_id, code)
```

- `membership_disciplines_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE
```

- `membership_disciplines_user_id_fkey`: 종류 `f`, 필드 `["user_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (user_id) REFERENCES users(id)
```

#### 인덱스 (1개)

- `membership_disciplines_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX membership_disciplines_pkey ON collaboration.membership_disciplines USING btree (site_id, user_id, discipline_code)
```

#### 트리거 (0개)

없음.

<a id="table-collaboration-punch_event_files"></a>

### `collaboration.punch_event_files`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=ar/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `site_id` | `uuid` | false | — | — | — | — | — |
| 2 | `event_id` | `uuid` | false | — | — | — | — | — |
| 3 | `file_id` | `uuid` | false | — | — | — | — | — |
| 4 | `sort_order` | `integer` | false | — | — | — | — | — |

#### 제약 (5개)

- `punch_event_files_event_id_sort_order_key`: 종류 `u`, 필드 `["event_id", "sort_order"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (event_id, sort_order)
```

- `punch_event_files_pkey`: 종류 `p`, 필드 `["event_id", "file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (event_id, file_id)
```

- `punch_event_files_site_id_event_id_fkey`: 종류 `f`, 필드 `["site_id", "event_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `collaboration.punch_events` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, event_id) REFERENCES collaboration.punch_events(site_id, id) ON DELETE CASCADE
```

- `punch_event_files_site_id_file_id_fkey`: 종류 `f`, 필드 `["site_id", "file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, file_id) REFERENCES files(site_id, id)
```

- `punch_event_files_sort_order_check`: 종류 `c`, 필드 `["sort_order"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (sort_order >= 0 AND sort_order <= 5)
```

#### 인덱스 (3개)

- `punch_event_file_lookup`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX punch_event_file_lookup ON collaboration.punch_event_files USING btree (file_id)
```

- `punch_event_files_event_id_sort_order_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX punch_event_files_event_id_sort_order_key ON collaboration.punch_event_files USING btree (event_id, sort_order)
```

- `punch_event_files_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX punch_event_files_pkey ON collaboration.punch_event_files USING btree (event_id, file_id)
```

#### 트리거 (0개)

없음.

<a id="table-collaboration-punch_events"></a>

### `collaboration.punch_events`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=ar/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | — | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `item_id` | `uuid` | false | — | — | — | — | — |
| 4 | `version` | `integer` | false | — | — | — | — | — |
| 5 | `actor_id` | `uuid` | false | — | — | — | — | — |
| 6 | `actor_name` | `character varying(200)` | false | — | — | — | — | — |
| 7 | `request_id` | `uuid` | false | — | — | — | — | — |
| 8 | `request_digest` | `character varying(64)` | false | — | — | — | — | — |
| 9 | `event_type` | `character varying(20)` | false | — | — | — | — | — |
| 10 | `round` | `integer` | false | — | — | — | — | — |
| 11 | `body` | `text` | false | — | — | — | — | — |
| 12 | `details` | `json` | false | — | — | — | — | — |
| 13 | `created_at` | `timestamp with time zone` | false | — | — | — | — | — |

#### 제약 (12개)

- `punch_events_actor_id_fkey`: 종류 `f`, 필드 `["actor_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (actor_id) REFERENCES users(id)
```

- `punch_events_body_check`: 종류 `c`, 필드 `["body"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(body) <= 4000)
```

- `punch_events_event_type_check`: 종류 `c`, 필드 `["event_type"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (event_type::text = ANY (ARRAY['created'::character varying, 'edited'::character varying, 'submitted'::character varying, 'passed'::character varying, 'failed'::character varying, 'start'::character varying, 'reopen'::character varying, 'cancel'::character varying]::text[]))
```

- `punch_events_item_id_version_key`: 종류 `u`, 필드 `["item_id", "version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (item_id, version)
```

- `punch_events_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `punch_events_request_digest_check`: 종류 `c`, 필드 `["request_digest"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (request_digest::text ~ '^[0-9a-f]{64}$'::text)
```

- `punch_events_round_check`: 종류 `c`, 필드 `["round"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (round > 0)
```

- `punch_events_site_id_actor_id_request_id_key`: 종류 `u`, 필드 `["site_id", "actor_id", "request_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, actor_id, request_id)
```

- `punch_events_site_id_id_key`: 종류 `u`, 필드 `["site_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, id)
```

- `punch_events_site_id_item_id_fkey`: 종류 `f`, 필드 `["site_id", "item_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `collaboration.punch_items` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, item_id) REFERENCES collaboration.punch_items(site_id, id) ON DELETE CASCADE
```

- `punch_events_site_id_item_id_id_key`: 종류 `u`, 필드 `["site_id", "item_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, item_id, id)
```

- `punch_events_version_check`: 종류 `c`, 필드 `["version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (version > 0)
```

#### 인덱스 (5개)

- `punch_events_item_id_version_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX punch_events_item_id_version_key ON collaboration.punch_events USING btree (item_id, version)
```

- `punch_events_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX punch_events_pkey ON collaboration.punch_events USING btree (id)
```

- `punch_events_site_id_actor_id_request_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX punch_events_site_id_actor_id_request_id_key ON collaboration.punch_events USING btree (site_id, actor_id, request_id)
```

- `punch_events_site_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX punch_events_site_id_id_key ON collaboration.punch_events USING btree (site_id, id)
```

- `punch_events_site_id_item_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX punch_events_site_id_item_id_id_key ON collaboration.punch_events USING btree (site_id, item_id, id)
```

#### 트리거 (0개)

없음.

<a id="table-collaboration-punch_items"></a>

### `collaboration.punch_items`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arw/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | — | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `number` | `integer` | false | — | — | — | — | — |
| 4 | `title` | `character varying(200)` | false | — | — | — | — | — |
| 5 | `location_text` | `character varying(200)` | false | — | — | — | — | — |
| 6 | `element` | `character varying(80)` | false | — | — | — | — | — |
| 7 | `schedule_id` | `uuid` | true | — | — | — | — | — |
| 8 | `task_id` | `uuid` | true | — | — | — | — | — |
| 9 | `assignee_id` | `uuid` | false | — | — | — | — | — |
| 10 | `due_date` | `date` | true | — | — | — | — | — |
| 11 | `priority` | `character varying(12)` | false | — | — | — | — | — |
| 12 | `body` | `text` | false | — | — | — | — | — |
| 13 | `status` | `character varying(24)` | false | — | — | — | — | — |
| 14 | `version` | `integer` | false | — | — | — | — | — |
| 15 | `round` | `integer` | false | — | — | — | — | — |
| 16 | `latest_submission_id` | `uuid` | true | — | — | — | — | — |
| 17 | `created_by` | `uuid` | false | — | — | — | — | — |
| 18 | `created_at` | `timestamp with time zone` | false | — | — | — | — | — |
| 19 | `updated_at` | `timestamp with time zone` | false | — | — | — | — | — |

#### 제약 (18개)

- `punch_items_assignee_id_fkey`: 종류 `f`, 필드 `["assignee_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (assignee_id) REFERENCES users(id)
```

- `punch_items_body_check`: 종류 `c`, 필드 `["body"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(body) <= 4000)
```

- `punch_items_check`: 종류 `c`, 필드 `["task_id", "schedule_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (task_id IS NULL OR schedule_id IS NOT NULL)
```

- `punch_items_created_by_fkey`: 종류 `f`, 필드 `["created_by"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (created_by) REFERENCES users(id)
```

- `punch_items_location_text_check`: 종류 `c`, 필드 `["location_text"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(location_text::text)) >= 1 AND length(btrim(location_text::text)) <= 200)
```

- `punch_items_number_check`: 종류 `c`, 필드 `["number"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (number > 0)
```

- `punch_items_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `punch_items_priority_check`: 종류 `c`, 필드 `["priority"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (priority::text = ANY (ARRAY['normal'::character varying, 'high'::character varying]::text[]))
```

- `punch_items_round_check`: 종류 `c`, 필드 `["round"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (round > 0)
```

- `punch_items_schedule_id_task_id_fkey`: 종류 `f`, 필드 `["schedule_id", "task_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.schedule_tasks` `["schedule_id", "id"]`.

```sql
FOREIGN KEY (schedule_id, task_id) REFERENCES schedule_tasks(schedule_id, id)
```

- `punch_items_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE
```

- `punch_items_site_id_id_key`: 종류 `u`, 필드 `["site_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, id)
```

- `punch_items_site_id_number_key`: 종류 `u`, 필드 `["site_id", "number"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, number)
```

- `punch_items_site_id_schedule_id_fkey`: 종류 `f`, 필드 `["site_id", "schedule_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.schedules` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, schedule_id) REFERENCES schedules(site_id, id)
```

- `punch_items_status_check`: 종류 `c`, 필드 `["status"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status::text = ANY (ARRAY['correction_required'::character varying, 'in_progress'::character varying, 'review_pending'::character varying, 'closed'::character varying, 'cancelled'::character varying]::text[]))
```

- `punch_items_title_check`: 종류 `c`, 필드 `["title"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(title::text)) >= 1 AND length(btrim(title::text)) <= 200)
```

- `punch_items_version_check`: 종류 `c`, 필드 `["version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (version > 0)
```

- `punch_latest_submission_same_item`: 종류 `f`, 필드 `["site_id", "id", "latest_submission_id"]`; validated=`true`, deferrable=`true`, initially_deferred=`true`.

  참조: `collaboration.punch_events` `["site_id", "item_id", "id"]`.

```sql
FOREIGN KEY (site_id, id, latest_submission_id) REFERENCES collaboration.punch_events(site_id, item_id, id) DEFERRABLE INITIALLY DEFERRED
```

#### 인덱스 (4개)

- `punch_assignee_status`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX punch_assignee_status ON collaboration.punch_items USING btree (site_id, assignee_id, status)
```

- `punch_items_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX punch_items_pkey ON collaboration.punch_items USING btree (id)
```

- `punch_items_site_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX punch_items_site_id_id_key ON collaboration.punch_items USING btree (site_id, id)
```

- `punch_items_site_id_number_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX punch_items_site_id_number_key ON collaboration.punch_items USING btree (site_id, number)
```

#### 트리거 (0개)

없음.

<a id="table-collaboration-site_chat_attachments"></a>

### `collaboration.site_chat_attachments`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=ar/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `site_id` | `uuid` | false | — | — | — | — | — |
| 2 | `message_id` | `uuid` | false | — | — | — | — | — |
| 3 | `file_id` | `uuid` | false | — | — | — | — | — |
| 4 | `sort_order` | `integer` | false | — | — | — | — | — |

#### 제약 (5개)

- `site_chat_attachments_file_id_fkey`: 종류 `f`, 필드 `["file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (file_id) REFERENCES files(id) ON DELETE CASCADE
```

- `site_chat_attachments_message_id_sort_order_key`: 종류 `u`, 필드 `["message_id", "sort_order"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (message_id, sort_order)
```

- `site_chat_attachments_pkey`: 종류 `p`, 필드 `["message_id", "file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (message_id, file_id)
```

- `site_chat_attachments_site_id_message_id_fkey`: 종류 `f`, 필드 `["site_id", "message_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `collaboration.site_chat_messages` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, message_id) REFERENCES collaboration.site_chat_messages(site_id, id) ON DELETE CASCADE
```

- `site_chat_attachments_sort_order_check`: 종류 `c`, 필드 `["sort_order"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (sort_order >= 0 AND sort_order <= 2)
```

#### 인덱스 (3개)

- `site_chat_attachment_file_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX site_chat_attachment_file_idx ON collaboration.site_chat_attachments USING btree (file_id)
```

- `site_chat_attachments_message_id_sort_order_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_chat_attachments_message_id_sort_order_key ON collaboration.site_chat_attachments USING btree (message_id, sort_order)
```

- `site_chat_attachments_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_chat_attachments_pkey ON collaboration.site_chat_attachments USING btree (message_id, file_id)
```

#### 트리거 (0개)

없음.

<a id="table-collaboration-site_chat_messages"></a>

### `collaboration.site_chat_messages`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=ar/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | — | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `sequence` | `bigint` | false | — | — | — | — | — |
| 4 | `sender_id` | `uuid` | false | — | — | — | — | — |
| 5 | `client_message_id` | `uuid` | false | — | — | — | — | — |
| 6 | `request_digest` | `character varying(64)` | false | — | — | — | — | — |
| 7 | `text` | `text` | false | — | — | — | — | — |
| 8 | `sender_snapshot` | `json` | false | — | — | — | — | — |
| 9 | `audience` | `json` | false | — | — | — | — | — |
| 10 | `visibility` | `character varying(32)` | false | — | — | — | — | — |
| 11 | `reply_to` | `uuid` | true | — | — | — | — | — |
| 12 | `created_at` | `timestamp with time zone` | false | — | — | — | — | — |

#### 제약 (11개)

- `site_chat_messages_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `site_chat_messages_request_digest_check`: 종류 `c`, 필드 `["request_digest"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(request_digest::text) = 64)
```

- `site_chat_messages_sender_id_fkey`: 종류 `f`, 필드 `["sender_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (sender_id) REFERENCES users(id)
```

- `site_chat_messages_sequence_check`: 종류 `c`, 필드 `["sequence"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (sequence > 0)
```

- `site_chat_messages_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE
```

- `site_chat_messages_site_id_id_key`: 종류 `u`, 필드 `["site_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, id)
```

- `site_chat_messages_site_id_reply_to_fkey`: 종류 `f`, 필드 `["site_id", "reply_to"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `collaboration.site_chat_messages` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, reply_to) REFERENCES collaboration.site_chat_messages(site_id, id)
```

- `site_chat_messages_site_id_sender_id_client_message_id_key`: 종류 `u`, 필드 `["site_id", "sender_id", "client_message_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, sender_id, client_message_id)
```

- `site_chat_messages_site_id_sequence_key`: 종류 `u`, 필드 `["site_id", "sequence"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, sequence)
```

- `site_chat_messages_text_check`: 종류 `c`, 필드 `["text"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(text)) >= 1 AND length(btrim(text)) <= 4000)
```

- `site_chat_messages_visibility_check`: 종류 `c`, 필드 `["visibility"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (visibility::text = ANY (ARRAY['site'::character varying, 'recipients_and_hq'::character varying]::text[]))
```

#### 인덱스 (5개)

- `site_chat_messages_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_chat_messages_pkey ON collaboration.site_chat_messages USING btree (id)
```

- `site_chat_messages_site_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_chat_messages_site_id_id_key ON collaboration.site_chat_messages USING btree (site_id, id)
```

- `site_chat_messages_site_id_sender_id_client_message_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_chat_messages_site_id_sender_id_client_message_id_key ON collaboration.site_chat_messages USING btree (site_id, sender_id, client_message_id)
```

- `site_chat_messages_site_id_sequence_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_chat_messages_site_id_sequence_key ON collaboration.site_chat_messages USING btree (site_id, sequence)
```

- `site_chat_sender_time`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX site_chat_sender_time ON collaboration.site_chat_messages USING btree (sender_id, created_at)
```

#### 트리거 (0개)

없음.

<a id="table-collaboration-site_chat_reads"></a>

### `collaboration.site_chat_reads`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=ar/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `site_id` | `uuid` | false | — | — | — | — | — |
| 2 | `message_id` | `uuid` | false | — | — | — | — | — |
| 3 | `user_id` | `uuid` | false | — | — | — | — | — |
| 4 | `read_at` | `timestamp with time zone` | false | — | — | — | — | — |

#### 제약 (3개)

- `site_chat_reads_pkey`: 종류 `p`, 필드 `["message_id", "user_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (message_id, user_id)
```

- `site_chat_reads_site_id_message_id_fkey`: 종류 `f`, 필드 `["site_id", "message_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `collaboration.site_chat_messages` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, message_id) REFERENCES collaboration.site_chat_messages(site_id, id) ON DELETE CASCADE
```

- `site_chat_reads_user_id_fkey`: 종류 `f`, 필드 `["user_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
```

#### 인덱스 (1개)

- `site_chat_reads_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_chat_reads_pkey ON collaboration.site_chat_reads USING btree (message_id, user_id)
```

#### 트리거 (0개)

없음.

<a id="table-collaboration-site_chat_recipients"></a>

### `collaboration.site_chat_recipients`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=ar/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `site_id` | `uuid` | false | — | — | — | — | — |
| 2 | `message_id` | `uuid` | false | — | — | — | — | — |
| 3 | `user_id` | `uuid` | false | — | — | — | — | — |
| 4 | `snapshot` | `json` | false | — | — | — | — | — |

#### 제약 (3개)

- `site_chat_recipients_pkey`: 종류 `p`, 필드 `["message_id", "user_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (message_id, user_id)
```

- `site_chat_recipients_site_id_message_id_fkey`: 종류 `f`, 필드 `["site_id", "message_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `collaboration.site_chat_messages` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, message_id) REFERENCES collaboration.site_chat_messages(site_id, id) ON DELETE CASCADE
```

- `site_chat_recipients_user_id_fkey`: 종류 `f`, 필드 `["user_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
```

#### 인덱스 (2개)

- `site_chat_recipient_user`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX site_chat_recipient_user ON collaboration.site_chat_recipients USING btree (user_id, message_id)
```

- `site_chat_recipients_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_chat_recipients_pkey ON collaboration.site_chat_recipients USING btree (message_id, user_id)
```

#### 트리거 (0개)

없음.

<a id="table-collaboration-site_device_link_events"></a>

### `collaboration.site_device_link_events`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=ar/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | — | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `link_id` | `uuid` | false | — | — | — | — | — |
| 4 | `actor_id` | `uuid` | false | — | — | — | — | — |
| 5 | `sequence` | `integer` | false | — | — | — | — | — |
| 6 | `action` | `character varying(16)` | false | — | — | — | — | — |
| 7 | `reason` | `text` | false | — | — | — | — | — |
| 8 | `created_at` | `timestamp with time zone` | false | — | — | — | — | — |
| 9 | `snapshot` | `json` | false | — | — | — | — | — |

#### 제약 (7개)

- `site_device_link_events_action_check`: 종류 `c`, 필드 `["action"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (action::text = ANY (ARRAY['linked'::character varying, 'unlinked'::character varying, 'relinked'::character varying, 'verified'::character varying]::text[]))
```

- `site_device_link_events_actor_id_fkey`: 종류 `f`, 필드 `["actor_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (actor_id) REFERENCES users(id)
```

- `site_device_link_events_link_id_sequence_key`: 종류 `u`, 필드 `["link_id", "sequence"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (link_id, sequence)
```

- `site_device_link_events_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `site_device_link_events_reason_check`: 종류 `c`, 필드 `["reason"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(reason)) >= 1 AND length(btrim(reason)) <= 1000)
```

- `site_device_link_events_sequence_check`: 종류 `c`, 필드 `["sequence"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (sequence > 0)
```

- `site_device_link_events_site_id_link_id_fkey`: 종류 `f`, 필드 `["site_id", "link_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `collaboration.site_device_links` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, link_id) REFERENCES collaboration.site_device_links(site_id, id) ON DELETE CASCADE
```

#### 인덱스 (2개)

- `site_device_link_events_link_id_sequence_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_device_link_events_link_id_sequence_key ON collaboration.site_device_link_events USING btree (link_id, sequence)
```

- `site_device_link_events_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_device_link_events_pkey ON collaboration.site_device_link_events USING btree (id)
```

#### 트리거 (0개)

없음.

<a id="table-collaboration-site_device_links"></a>

### `collaboration.site_device_links`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arw/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | — | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `user_id` | `uuid` | false | — | — | — | — | — |
| 4 | `certificate_sha256` | `character varying(64)` | false | — | — | — | — | — |
| 5 | `linked_by` | `uuid` | false | — | — | — | — | — |
| 6 | `linked_at` | `timestamp with time zone` | false | — | — | — | — | — |
| 7 | `certificate_verified_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 8 | `unlinked_by` | `uuid` | true | — | — | — | — | — |
| 9 | `unlinked_at` | `timestamp with time zone` | true | — | — | — | — | — |

#### 제약 (9개)

- `site_device_links_certificate_sha256_check`: 종류 `c`, 필드 `["certificate_sha256"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (certificate_sha256::text ~ '^[a-f0-9]{64}$'::text)
```

- `site_device_links_check`: 종류 `c`, 필드 `["unlinked_at", "unlinked_by"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK ((unlinked_at IS NULL) = (unlinked_by IS NULL))
```

- `site_device_links_linked_by_fkey`: 종류 `f`, 필드 `["linked_by"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (linked_by) REFERENCES users(id)
```

- `site_device_links_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `site_device_links_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE
```

- `site_device_links_site_id_id_key`: 종류 `u`, 필드 `["site_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, id)
```

- `site_device_links_site_id_user_id_certificate_sha256_key`: 종류 `u`, 필드 `["site_id", "user_id", "certificate_sha256"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, user_id, certificate_sha256)
```

- `site_device_links_unlinked_by_fkey`: 종류 `f`, 필드 `["unlinked_by"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (unlinked_by) REFERENCES users(id)
```

- `site_device_links_user_id_fkey`: 종류 `f`, 필드 `["user_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (user_id) REFERENCES users(id)
```

#### 인덱스 (5개)

- `site_device_links_member`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX site_device_links_member ON collaboration.site_device_links USING btree (site_id, user_id)
```

- `site_device_links_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_device_links_pkey ON collaboration.site_device_links USING btree (id)
```

- `site_device_links_site_created`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX site_device_links_site_created ON collaboration.site_device_links USING btree (site_id, linked_at, id)
```

- `site_device_links_site_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_device_links_site_id_id_key ON collaboration.site_device_links USING btree (site_id, id)
```

- `site_device_links_site_id_user_id_certificate_sha256_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_device_links_site_id_user_id_certificate_sha256_key ON collaboration.site_device_links USING btree (site_id, user_id, certificate_sha256)
```

#### 트리거 (0개)

없음.

<a id="table-collaboration-site_disciplines"></a>

### `collaboration.site_disciplines`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `site_id` | `uuid` | false | — | — | — | — | — |
| 2 | `code` | `character varying(48)` | false | — | — | — | — | — |
| 3 | `name` | `character varying(100)` | false | — | — | — | — | — |
| 4 | `is_active` | `boolean` | false | `true` | — | — | — | — |

#### 제약 (4개)

- `site_disciplines_code_check`: 종류 `c`, 필드 `["code"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (code::text ~ '^[a-z][a-z0-9_]{0,47}$'::text)
```

- `site_disciplines_name_check`: 종류 `c`, 필드 `["name"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(TRIM(BOTH FROM name)) > 0)
```

- `site_disciplines_pkey`: 종류 `p`, 필드 `["site_id", "code"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (site_id, code)
```

- `site_disciplines_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE
```

#### 인덱스 (1개)

- `site_disciplines_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_disciplines_pkey ON collaboration.site_disciplines USING btree (site_id, code)
```

#### 트리거 (0개)

없음.

<a id="table-copilot_search-turn_embeddings"></a>

### `copilot_search.turn_embeddings`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arw/postgres,alo_db_owner=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `scope` | `character varying(32)` | false | — | — | — | — | — |
| 2 | `turn_id` | `uuid` | false | — | — | — | — | — |
| 3 | `file_id` | `uuid` | false | — | — | — | — | — |
| 4 | `week_start` | `date` | true | — | — | — | — | — |
| 5 | `embedding_version` | `character varying(128)` | false | — | — | — | — | — |
| 6 | `embedding` | `vector(1024)` | false | — | — | — | — | — |
| 7 | `indexed_at` | `timestamp with time zone` | false | `CURRENT_TIMESTAMP` | — | — | — | — |

#### 제약 (1개)

- `turn_embeddings_pkey`: 종류 `p`, 필드 `["scope", "turn_id", "embedding_version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (scope, turn_id, embedding_version)
```

#### 인덱스 (1개)

- `turn_embeddings_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX turn_embeddings_pkey ON copilot_search.turn_embeddings USING btree (scope, turn_id, embedding_version)
```

#### 트리거 (0개)

없음.

<a id="table-copilot_search-turn_lexical"></a>

### `copilot_search.turn_lexical`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arwd/postgres,alo_db_owner=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `scope` | `character varying(32)` | false | — | — | — | — | — |
| 2 | `turn_id` | `uuid` | false | — | — | — | — | — |
| 3 | `file_id` | `uuid` | false | — | — | — | — | — |
| 4 | `week_start` | `date` | true | — | — | — | — | — |
| 5 | `user_id` | `uuid` | false | — | — | — | — | — |
| 6 | `organization_id` | `uuid` | false | — | — | — | — | — |
| 7 | `site_id` | `uuid` | false | — | — | — | — | — |
| 8 | `schedule_id` | `uuid` | true | — | — | — | — | — |
| 9 | `asked_at` | `timestamp with time zone` | false | — | — | — | — | — |
| 10 | `index_version` | `character varying(64)` | false | — | — | — | — | — |
| 11 | `question_tf` | `jsonb` | false | — | — | — | — | — |
| 12 | `answer_tf` | `jsonb` | false | — | — | — | — | — |
| 13 | `terms` | `text[]` | false | — | — | — | — | — |
| 14 | `doc_length` | `integer` | false | — | — | — | — | — |
| 15 | `indexed_at` | `timestamp with time zone` | false | `CURRENT_TIMESTAMP` | — | — | — | — |

#### 제약 (2개)

- `turn_lexical_doc_length_check`: 종류 `c`, 필드 `["doc_length"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (doc_length > 0)
```

- `turn_lexical_pkey`: 종류 `p`, 필드 `["scope", "turn_id", "index_version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (scope, turn_id, index_version)
```

#### 인덱스 (2개)

- `turn_lexical_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX turn_lexical_pkey ON copilot_search.turn_lexical USING btree (scope, turn_id, index_version)
```

- `turn_lexical_terms_gin`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX turn_lexical_terms_gin ON copilot_search.turn_lexical USING gin (terms)
```

#### 트리거 (0개)

없음.

<a id="table-public-agent_reports"></a>

### `public.agent_reports`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arwd/postgres,alo_db_owner=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `schedule_id` | `uuid` | false | — | — | — | — | — |
| 4 | `period_start` | `date` | false | — | — | — | — | — |
| 5 | `period_finish` | `date` | false | — | — | — | — | — |
| 6 | `revision` | `integer` | false | `1` | — | — | — | — |
| 7 | `status` | `text` | false | `'pending'::text` | — | — | — | — |
| 8 | `report_file_id` | `uuid` | true | — | — | — | — | — |
| 9 | `generated_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |
| 10 | `approved_by` | `uuid` | true | — | — | — | — | — |
| 11 | `approved_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 12 | `provenance` | `jsonb` | false | `'{}'::jsonb` | — | — | — | — |

#### 제약 (11개)

- `agent_reports_approved_by_fkey`: 종류 `f`, 필드 `["approved_by"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (approved_by) REFERENCES users(id)
```

- `agent_reports_check`: 종류 `c`, 필드 `["period_start", "period_finish"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (period_start <= period_finish)
```

- `agent_reports_check1`: 종류 `c`, 필드 `["status", "approved_by", "approved_at"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK ((status = 'approved'::text) = (approved_by IS NOT NULL AND approved_at IS NOT NULL))
```

- `agent_reports_check2`: 종류 `c`, 필드 `["approved_by", "approved_at"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK ((approved_by IS NULL) = (approved_at IS NULL))
```

- `agent_reports_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `agent_reports_provenance_check`: 종류 `c`, 필드 `["provenance"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (jsonb_typeof(provenance) = 'object'::text)
```

- `agent_reports_revision_check`: 종류 `c`, 필드 `["revision"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (revision > 0)
```

- `agent_reports_site_id_report_file_id_fkey`: 종류 `f`, 필드 `["site_id", "report_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, report_file_id) REFERENCES files(site_id, id)
```

- `agent_reports_site_id_schedule_id_fkey`: 종류 `f`, 필드 `["site_id", "schedule_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.schedules` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, schedule_id) REFERENCES schedules(site_id, id)
```

- `agent_reports_site_id_schedule_id_period_start_period_finis_key`: 종류 `u`, 필드 `["site_id", "schedule_id", "period_start", "period_finish", "revision"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, schedule_id, period_start, period_finish, revision)
```

- `agent_reports_status_check`: 종류 `c`, 필드 `["status"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status = ANY (ARRAY['pending'::text, 'failed'::text, 'validated'::text, 'approved'::text]))
```

#### 인덱스 (2개)

- `agent_reports_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX agent_reports_pkey ON public.agent_reports USING btree (id)
```

- `agent_reports_site_id_schedule_id_period_start_period_finis_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX agent_reports_site_id_schedule_id_period_start_period_finis_key ON public.agent_reports USING btree (site_id, schedule_id, period_start, period_finish, revision)
```

#### 트리거 (0개)

없음.

<a id="table-public-change_requests"></a>

### `public.change_requests`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arwd/postgres,alo_db_owner=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `schedule_id` | `uuid` | false | — | — | — | — | — |
| 4 | `task_id` | `uuid` | false | — | — | — | — | — |
| 5 | `requester_id` | `uuid` | false | — | — | — | — | — |
| 6 | `from_organization_id` | `uuid` | false | — | — | — | — | — |
| 7 | `to_organization_id` | `uuid` | false | — | — | — | — | — |
| 8 | `request_type` | `text` | false | — | — | — | — | — |
| 9 | `proposed_start` | `date` | true | — | — | — | — | — |
| 10 | `proposed_finish` | `date` | true | — | — | — | — | — |
| 11 | `proposed_work` | `text` | true | — | — | — | — | — |
| 12 | `reason` | `text` | false | — | — | — | — | — |
| 13 | `status` | `text` | false | `'pending'::text` | — | — | — | — |
| 14 | `created_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |

#### 제약 (13개)

- `change_requests_check`: 종류 `c`, 필드 `["from_organization_id", "to_organization_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (from_organization_id <> to_organization_id)
```

- `change_requests_check1`: 종류 `c`, 필드 `["proposed_start", "proposed_finish"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (proposed_start IS NULL OR proposed_finish IS NULL OR proposed_start <= proposed_finish)
```

- `change_requests_check2`: 종류 `c`, 필드 `["request_type", "proposed_work", "proposed_start", "proposed_finish"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (request_type = 'work'::text AND proposed_work IS NOT NULL AND btrim(proposed_work) <> ''::text OR (request_type = ANY (ARRAY['schedule'::text, 'extension'::text])) AND (proposed_start IS NOT NULL OR proposed_finish IS NOT NULL))
```

- `change_requests_check3`: 종류 `c`, 필드 `["request_type", "proposed_finish"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (request_type <> 'extension'::text OR proposed_finish IS NOT NULL)
```

- `change_requests_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `change_requests_reason_check`: 종류 `c`, 필드 `["reason"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (btrim(reason) <> ''::text)
```

- `change_requests_request_type_check`: 종류 `c`, 필드 `["request_type"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (request_type = ANY (ARRAY['schedule'::text, 'extension'::text, 'work'::text]))
```

- `change_requests_schedule_id_task_id_fkey`: 종류 `f`, 필드 `["schedule_id", "task_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.schedule_tasks` `["schedule_id", "id"]`.

```sql
FOREIGN KEY (schedule_id, task_id) REFERENCES schedule_tasks(schedule_id, id)
```

- `change_requests_site_id_requester_id_from_organization_id_fkey`: 종류 `f`, 필드 `["site_id", "requester_id", "from_organization_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.site_memberships` `["site_id", "user_id", "organization_id"]`.

```sql
FOREIGN KEY (site_id, requester_id, from_organization_id) REFERENCES site_memberships(site_id, user_id, organization_id)
```

- `change_requests_site_id_schedule_id_fkey`: 종류 `f`, 필드 `["site_id", "schedule_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.schedules` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, schedule_id) REFERENCES schedules(site_id, id)
```

- `change_requests_site_id_schedule_id_task_id_id_key`: 종류 `u`, 필드 `["site_id", "schedule_id", "task_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, schedule_id, task_id, id)
```

- `change_requests_status_check`: 종류 `c`, 필드 `["status"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status = ANY (ARRAY['pending'::text, 'accepted'::text, 'rejected'::text, 'applied'::text]))
```

- `change_requests_to_organization_id_fkey`: 종류 `f`, 필드 `["to_organization_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.organizations` `["id"]`.

```sql
FOREIGN KEY (to_organization_id) REFERENCES organizations(id)
```

#### 인덱스 (3개)

- `change_requests_pending_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX change_requests_pending_idx ON public.change_requests USING btree (site_id, status, created_at DESC)
```

- `change_requests_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX change_requests_pkey ON public.change_requests USING btree (id)
```

- `change_requests_site_id_schedule_id_task_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX change_requests_site_id_schedule_id_task_id_id_key ON public.change_requests USING btree (site_id, schedule_id, task_id, id)
```

#### 트리거 (0개)

없음.

<a id="table-public-daily_records"></a>

### `public.daily_records`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{alo_app=arwdDxt/alo_app,alo_db_owner=arwd/alo_app}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `location_id` | `uuid` | false | — | — | — | — | — |
| 4 | `observation_date` | `date` | false | — | — | — | — | — |
| 5 | `captured_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 6 | `photo_file_id` | `uuid` | true | — | — | — | — | — |
| 7 | `model_version_id` | `uuid` | true | — | — | — | — | — |
| 8 | `result_file_id` | `uuid` | true | — | — | — | — | — |
| 9 | `changes_file_id` | `uuid` | true | — | — | — | — | — |
| 10 | `report_file_id` | `uuid` | true | — | — | — | — | — |
| 11 | `previous_record_id` | `uuid` | true | — | — | — | — | — |
| 12 | `schedule_id` | `uuid` | true | — | — | — | — | — |
| 13 | `comparison_rule_version` | `text` | true | — | — | — | — | — |
| 14 | `status` | `text` | false | `'pending'::text` | — | — | — | — |
| 15 | `description` | `text` | true | — | — | — | — | — |
| 16 | `error_message` | `text` | true | — | — | — | — | — |
| 17 | `created_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |
| 18 | `updated_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |
| 19 | `selection_state` | `text` | false | `'legacy'::text` | — | — | — | legacy rows preserve their prior workflow; new rows collect until one candidate is finalized or held. |
| 20 | `selection_version` | `integer` | false | `0` | — | — | — | — |
| 21 | `selected_candidate_id` | `uuid` | true | — | — | — | — | — |
| 22 | `selection_file_id` | `uuid` | true | — | — | — | — | — |
| 23 | `selection_policy_version` | `text` | true | — | — | — | — | — |
| 24 | `finalize_request_id` | `uuid` | true | — | — | — | — | — |
| 25 | `selection_digest` | `text` | true | — | — | — | — | — |
| 26 | `finalized_at` | `timestamp with time zone` | true | — | — | — | — | — |

#### 제약 (24개)

- `daily_records_changes_file_id_fkey`: 종류 `f`, 필드 `["changes_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (changes_file_id) REFERENCES files(id)
```

- `daily_records_check`: 종류 `c`, 필드 `["previous_record_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (previous_record_id IS NULL OR previous_record_id <> id)
```

- `daily_records_check2`: 종류 `c`, 필드 `["changes_file_id", "previous_record_id", "comparison_rule_version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (changes_file_id IS NULL OR previous_record_id IS NOT NULL AND comparison_rule_version IS NOT NULL)
```

- `daily_records_completed_requires_analysis`: 종류 `c`, 필드 `["status", "selection_state", "selection_file_id", "finalize_request_id", "selection_digest", "finalized_at", "selection_version", "model_version_id", "result_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status <> 'completed'::text OR (selection_state = ANY (ARRAY['finalized'::text, 'held'::text])) AND selection_file_id IS NOT NULL AND finalize_request_id IS NOT NULL AND selection_digest IS NOT NULL AND finalized_at IS NOT NULL AND selection_version > 0 OR model_version_id IS NOT NULL AND result_file_id IS NOT NULL)
```

- `daily_records_finalized_selection_complete`: 종류 `c`, 필드 `["selection_state", "selected_candidate_id", "selection_file_id", "finalized_at", "selection_version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (selection_state <> 'finalized'::text OR selected_candidate_id IS NOT NULL AND selection_file_id IS NOT NULL AND finalized_at IS NOT NULL AND selection_version > 0)
```

- `daily_records_held_selection_complete`: 종류 `c`, 필드 `["selection_state", "selection_file_id", "finalize_request_id", "selection_digest", "finalized_at", "selection_version", "selected_candidate_id", "result_file_id", "model_version_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (selection_state <> 'held'::text OR selection_file_id IS NOT NULL AND finalize_request_id IS NOT NULL AND selection_digest IS NOT NULL AND finalized_at IS NOT NULL AND selection_version > 0 AND (selected_candidate_id IS NOT NULL OR result_file_id IS NULL AND model_version_id IS NULL))
```

- `daily_records_location_id_id_key`: 종류 `u`, 필드 `["location_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (location_id, id)
```

- `daily_records_location_id_observation_date_key`: 종류 `u`, 필드 `["location_id", "observation_date"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (location_id, observation_date)
```

- `daily_records_location_id_previous_record_id_fkey`: 종류 `f`, 필드 `["location_id", "previous_record_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.daily_records` `["location_id", "id"]`.

```sql
FOREIGN KEY (location_id, previous_record_id) REFERENCES daily_records(location_id, id)
```

- `daily_records_model_version_id_fkey`: 종류 `f`, 필드 `["model_version_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.model_versions` `["id"]`.

```sql
FOREIGN KEY (model_version_id) REFERENCES model_versions(id)
```

- `daily_records_photo_file_id_fkey`: 종류 `f`, 필드 `["photo_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (photo_file_id) REFERENCES files(id)
```

- `daily_records_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `daily_records_report_file_id_fkey`: 종류 `f`, 필드 `["report_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (report_file_id) REFERENCES files(id)
```

- `daily_records_result_file_id_fkey`: 종류 `f`, 필드 `["result_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (result_file_id) REFERENCES files(id)
```

- `daily_records_selected_candidate_fk`: 종류 `f`, 필드 `["site_id", "id", "selected_candidate_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.vision_photo_candidates` `["site_id", "daily_record_id", "id"]`.

```sql
FOREIGN KEY (site_id, id, selected_candidate_id) REFERENCES vision_photo_candidates(site_id, daily_record_id, id)
```

- `daily_records_selection_digest_check`: 종류 `c`, 필드 `["selection_digest"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (selection_digest IS NULL OR selection_digest ~ '^[0-9a-f]{64}$'::text)
```

- `daily_records_selection_file_fk`: 종류 `f`, 필드 `["site_id", "selection_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, selection_file_id) REFERENCES files(site_id, id)
```

- `daily_records_selection_state_check`: 종류 `c`, 필드 `["selection_state"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (selection_state = ANY (ARRAY['legacy'::text, 'collecting'::text, 'finalizing'::text, 'finalized'::text, 'held'::text]))
```

- `daily_records_selection_version_check`: 종류 `c`, 필드 `["selection_version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (selection_version >= 0)
```

- `daily_records_site_id_id_key`: 종류 `u`, 필드 `["site_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, id)
```

- `daily_records_site_id_location_id_fkey`: 종류 `f`, 필드 `["site_id", "location_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.locations` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, location_id) REFERENCES locations(site_id, id)
```

- `daily_records_site_id_schedule_id_fkey`: 종류 `f`, 필드 `["site_id", "schedule_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.schedules` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, schedule_id) REFERENCES schedules(site_id, id)
```

- `daily_records_status_check`: 종류 `c`, 필드 `["status"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status = ANY (ARRAY['pending'::text, 'processing'::text, 'completed'::text, 'failed'::text]))
```

- `daily_records_vision_representative_consistency`: 종류 `c`, 필드 `["selection_state", "selected_candidate_id", "photo_file_id", "captured_at", "result_file_id", "model_version_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK ((selection_state <> ALL (ARRAY['finalized'::text, 'held'::text])) OR selection_state = 'held'::text AND selected_candidate_id IS NULL AND photo_file_id IS NULL AND captured_at IS NULL AND result_file_id IS NULL AND model_version_id IS NULL OR selection_state = 'held'::text AND selected_candidate_id IS NOT NULL AND photo_file_id IS NOT NULL AND captured_at IS NOT NULL AND result_file_id IS NULL AND model_version_id IS NULL OR selection_state = 'finalized'::text AND selected_candidate_id IS NOT NULL AND photo_file_id IS NOT NULL AND captured_at IS NOT NULL AND result_file_id IS NOT NULL AND model_version_id IS NOT NULL)
```

#### 인덱스 (8개)

- `daily_records_location_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX daily_records_location_id_id_key ON public.daily_records USING btree (location_id, id)
```

- `daily_records_location_id_observation_date_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX daily_records_location_id_observation_date_key ON public.daily_records USING btree (location_id, observation_date)
```

- `daily_records_model_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX daily_records_model_idx ON public.daily_records USING btree (model_version_id)
```

- `daily_records_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX daily_records_pkey ON public.daily_records USING btree (id)
```

- `daily_records_previous_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX daily_records_previous_idx ON public.daily_records USING btree (previous_record_id)
```

- `daily_records_site_date_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX daily_records_site_date_idx ON public.daily_records USING btree (site_id, observation_date DESC)
```

- `daily_records_site_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX daily_records_site_id_id_key ON public.daily_records USING btree (site_id, id)
```

- `daily_records_status_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=`(status <> 'completed'::text)`.

```sql
CREATE INDEX daily_records_status_idx ON public.daily_records USING btree (status) WHERE (status <> 'completed'::text)
```

#### 트리거 (0개)

없음.

<a id="table-public-files"></a>

### `public.files`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{alo_app=arwdDxt/alo_app,alo_db_owner=arwd/alo_app}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `relative_path` | `text` | false | — | — | — | — | — |
| 3 | `kind` | `text` | false | — | — | — | — | — |
| 4 | `size_bytes` | `bigint` | true | — | — | — | — | — |
| 5 | `sha256` | `text` | true | — | — | — | — | — |
| 6 | `status` | `text` | false | `'pending'::text` | — | — | — | — |
| 7 | `created_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |
| 8 | `site_id` | `uuid` | true | — | — | — | — | — |
| 9 | `visibility` | `text` | false | `'internal'::text` | — | — | — | — |
| 10 | `uploaded_by` | `uuid` | true | — | — | — | — | — |

#### 제약 (12개)

- `files_check`: 종류 `c`, 필드 `["status", "size_bytes", "sha256"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status <> 'ready'::text OR size_bytes IS NOT NULL AND sha256 IS NOT NULL)
```

- `files_kind_check`: 종류 `c`, 필드 `["kind"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(kind)) > 0)
```

- `files_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `files_relative_path_check`: 종류 `c`, 필드 `["relative_path"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(relative_path) > 0 AND relative_path !~~ '/%'::text AND relative_path !~ '^[A-Za-z]:'::text AND POSITION((chr(92)) IN (relative_path)) = 0 AND relative_path !~ '(^|/)\.{1,2}(/|$)'::text)
```

- `files_relative_path_key`: 종류 `u`, 필드 `["relative_path"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (relative_path)
```

- `files_sha256_check`: 종류 `c`, 필드 `["sha256"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (sha256 ~ '^[0-9a-f]{64}$'::text)
```

- `files_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id)
```

- `files_site_id_id_key`: 종류 `u`, 필드 `["site_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, id)
```

- `files_size_bytes_check`: 종류 `c`, 필드 `["size_bytes"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (size_bytes >= 0)
```

- `files_status_check`: 종류 `c`, 필드 `["status"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status = ANY (ARRAY['pending'::text, 'ready'::text, 'failed'::text]))
```

- `files_uploaded_by_fkey`: 종류 `f`, 필드 `["uploaded_by"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (uploaded_by) REFERENCES users(id)
```

- `files_visibility_check`: 종류 `c`, 필드 `["visibility"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (visibility = ANY (ARRAY['internal'::text, 'site'::text, 'request'::text]))
```

#### 인덱스 (3개)

- `files_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX files_pkey ON public.files USING btree (id)
```

- `files_relative_path_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX files_relative_path_key ON public.files USING btree (relative_path)
```

- `files_site_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX files_site_id_id_key ON public.files USING btree (site_id, id)
```

#### 트리거 (0개)

없음.

<a id="table-public-gt_datasets"></a>

### `public.gt_datasets`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{alo_app=arwdDxt/alo_app,alo_db_owner=arwd/alo_app}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `name` | `text` | false | — | — | — | — | — |
| 3 | `version` | `text` | false | — | — | — | — | — |
| 4 | `archive_file_id` | `uuid` | false | — | — | — | — | — |
| 5 | `manifest_file_id` | `uuid` | false | — | — | — | — | — |
| 6 | `label_schema_version` | `text` | false | — | — | — | — | — |
| 7 | `preprocessing_tool` | `text` | false | `'SAM3'::text` | — | — | — | — |
| 8 | `review_status` | `text` | false | `'draft'::text` | — | — | — | — |
| 9 | `description` | `text` | true | — | — | — | — | — |
| 10 | `created_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |

#### 제약 (8개)

- `gt_datasets_archive_file_id_fkey`: 종류 `f`, 필드 `["archive_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (archive_file_id) REFERENCES files(id)
```

- `gt_datasets_check`: 종류 `c`, 필드 `["archive_file_id", "manifest_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (archive_file_id <> manifest_file_id)
```

- `gt_datasets_manifest_file_id_fkey`: 종류 `f`, 필드 `["manifest_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (manifest_file_id) REFERENCES files(id)
```

- `gt_datasets_name_check`: 종류 `c`, 필드 `["name"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (name ~ '^[a-z0-9]+(-[a-z0-9]+)*$'::text)
```

- `gt_datasets_name_version_key`: 종류 `u`, 필드 `["name", "version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (name, version)
```

- `gt_datasets_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `gt_datasets_review_status_check`: 종류 `c`, 필드 `["review_status"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (review_status = ANY (ARRAY['draft'::text, 'reviewed'::text, 'approved'::text]))
```

- `gt_datasets_version_check`: 종류 `c`, 필드 `["version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (version ~ '^v[0-9]{3,}$'::text)
```

#### 인덱스 (2개)

- `gt_datasets_name_version_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX gt_datasets_name_version_key ON public.gt_datasets USING btree (name, version)
```

- `gt_datasets_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX gt_datasets_pkey ON public.gt_datasets USING btree (id)
```

#### 트리거 (0개)

없음.

<a id="table-public-locations"></a>

### `public.locations`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{alo_app=arwdDxt/alo_app,alo_db_owner=arwd/alo_app}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `code` | `text` | false | — | — | — | — | — |
| 4 | `name` | `text` | false | — | — | — | — | — |
| 5 | `description` | `text` | true | — | — | — | — | — |
| 6 | `created_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |
| 7 | `camera_provider` | `text` | true | — | — | — | — | — |
| 8 | `camera_external_id` | `text` | true | — | — | — | — | — |
| 9 | `credential_ref` | `text` | true | — | — | — | — | — |

#### 제약 (6개)

- `locations_code_check`: 종류 `c`, 필드 `["code"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (code ~ '^[a-z0-9]+(-[a-z0-9]+)*$'::text)
```

- `locations_name_check`: 종류 `c`, 필드 `["name"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(name)) > 0)
```

- `locations_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `locations_site_id_code_key`: 종류 `u`, 필드 `["site_id", "code"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, code)
```

- `locations_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id)
```

- `locations_site_id_id_key`: 종류 `u`, 필드 `["site_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, id)
```

#### 인덱스 (3개)

- `locations_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX locations_pkey ON public.locations USING btree (id)
```

- `locations_site_id_code_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX locations_site_id_code_key ON public.locations USING btree (site_id, code)
```

- `locations_site_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX locations_site_id_id_key ON public.locations USING btree (site_id, id)
```

#### 트리거 (0개)

없음.

<a id="table-public-model_versions"></a>

### `public.model_versions`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{alo_app=arwdDxt/alo_app,alo_db_owner=arwd/alo_app}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `model_type` | `text` | false | — | — | — | — | — |
| 3 | `version` | `text` | false | — | — | — | — | — |
| 4 | `backbone` | `text` | false | `'ResNet-50'::text` | — | — | — | — |
| 5 | `gt_dataset_id` | `uuid` | true | — | — | — | — | — |
| 6 | `weights_file_id` | `uuid` | false | — | — | — | — | — |
| 7 | `config_file_id` | `uuid` | false | — | — | — | — | — |
| 8 | `classes_file_id` | `uuid` | false | — | — | — | — | — |
| 9 | `metrics_file_id` | `uuid` | true | — | — | — | — | — |
| 10 | `trained_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 11 | `code_version` | `text` | true | — | — | — | — | — |
| 12 | `library_versions` | `jsonb` | false | `'{}'::jsonb` | — | — | — | — |
| 13 | `description` | `text` | true | — | — | — | — | — |
| 14 | `created_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |

#### 제약 (10개)

- `model_versions_classes_file_id_fkey`: 종류 `f`, 필드 `["classes_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (classes_file_id) REFERENCES files(id)
```

- `model_versions_config_file_id_fkey`: 종류 `f`, 필드 `["config_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (config_file_id) REFERENCES files(id)
```

- `model_versions_gt_dataset_id_fkey`: 종류 `f`, 필드 `["gt_dataset_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.gt_datasets` `["id"]`.

```sql
FOREIGN KEY (gt_dataset_id) REFERENCES gt_datasets(id)
```

- `model_versions_library_versions_check`: 종류 `c`, 필드 `["library_versions"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (jsonb_typeof(library_versions) = 'object'::text)
```

- `model_versions_metrics_file_id_fkey`: 종류 `f`, 필드 `["metrics_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (metrics_file_id) REFERENCES files(id)
```

- `model_versions_model_type_check`: 종류 `c`, 필드 `["model_type"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (model_type = ANY (ARRAY['unet'::text, 'mask-rcnn'::text, 'deeplab-v3'::text, 'upernet'::text]))
```

- `model_versions_model_type_version_key`: 종류 `u`, 필드 `["model_type", "version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (model_type, version)
```

- `model_versions_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `model_versions_version_check`: 종류 `c`, 필드 `["version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (version ~ '^v[0-9]{3,}$'::text)
```

- `model_versions_weights_file_id_fkey`: 종류 `f`, 필드 `["weights_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (weights_file_id) REFERENCES files(id)
```

#### 인덱스 (3개)

- `model_versions_dataset_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX model_versions_dataset_idx ON public.model_versions USING btree (gt_dataset_id)
```

- `model_versions_model_type_version_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX model_versions_model_type_version_key ON public.model_versions USING btree (model_type, version)
```

- `model_versions_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX model_versions_pkey ON public.model_versions USING btree (id)
```

#### 트리거 (0개)

없음.

<a id="table-public-organizations"></a>

### `public.organizations`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arwd/postgres,alo_db_owner=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `name` | `text` | false | — | — | — | — | — |
| 3 | `organization_type` | `text` | false | `'partner'::text` | — | — | — | — |

#### 제약 (2개)

- `organizations_name_check`: 종류 `c`, 필드 `["name"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(name)) >= 1 AND length(btrim(name)) <= 200)
```

- `organizations_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

#### 인덱스 (1개)

- `organizations_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX organizations_pkey ON public.organizations USING btree (id)
```

#### 트리거 (0개)

없음.

<a id="table-public-portal_access_tokens"></a>

### `public.portal_access_tokens`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arwd/postgres,alo_db_owner=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `token_sha256` | `character varying(64)` | false | — | — | — | — | — |
| 2 | `account_id` | `uuid` | false | — | — | — | — | — |
| 3 | `created_at` | `timestamp with time zone` | false | — | — | — | — | — |
| 4 | `expires_at` | `timestamp with time zone` | false | — | — | — | — | — |

#### 제약 (2개)

- `portal_access_tokens_account_id_fkey`: 종류 `f`, 필드 `["account_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.portal_accounts` `["id"]`.

```sql
FOREIGN KEY (account_id) REFERENCES portal_accounts(id) ON DELETE CASCADE
```

- `portal_access_tokens_pkey`: 종류 `p`, 필드 `["token_sha256"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (token_sha256)
```

#### 인덱스 (2개)

- `portal_access_tokens_expires`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX portal_access_tokens_expires ON public.portal_access_tokens USING btree (expires_at)
```

- `portal_access_tokens_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX portal_access_tokens_pkey ON public.portal_access_tokens USING btree (token_sha256)
```

#### 트리거 (0개)

없음.

<a id="table-public-portal_accounts"></a>

### `public.portal_accounts`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arwd/postgres,alo_db_owner=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | — | — | — | — | — |
| 2 | `username` | `character varying(48)` | false | — | — | — | — | — |
| 3 | `password_salt` | `character varying(32)` | false | — | — | — | — | — |
| 4 | `password_hash` | `character varying(64)` | false | — | — | — | — | — |
| 5 | `display_name` | `character varying(100)` | false | — | — | — | — | — |
| 6 | `email` | `character varying(254)` | false | — | — | — | — | — |
| 7 | `company` | `character varying(200)` | false | — | — | — | — | — |
| 8 | `requested_site` | `character varying(200)` | false | — | — | — | — | — |
| 9 | `status` | `character varying(16)` | false | — | — | — | — | — |
| 10 | `role` | `character varying(8)` | true | — | — | — | — | — |
| 11 | `can_approve` | `boolean` | false | `false` | — | — | — | — |
| 12 | `user_id` | `uuid` | true | — | — | — | — | — |
| 13 | `organization_id` | `uuid` | true | — | — | — | — | — |
| 14 | `site_id` | `uuid` | true | — | — | — | — | — |
| 15 | `created_at` | `timestamp with time zone` | false | — | — | — | — | — |
| 16 | `decided_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 17 | `decided_by` | `uuid` | true | — | — | — | — | — |
| 18 | `decision_reason` | `text` | false | `''::text` | — | — | — | — |
| 19 | `version` | `integer` | false | `0` | — | — | — | — |
| 20 | `requested_role` | `character varying(8)` | true | — | — | — | — | — |
| 21 | `requested_discipline_codes` | `jsonb` | false | `'[]'::jsonb` | — | — | — | — |

#### 제약 (12개)

- `portal_accounts_check`: 종류 `c`, 필드 `["status", "user_id", "organization_id", "site_id", "role"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status::text <> 'approved'::text OR user_id IS NOT NULL AND organization_id IS NOT NULL AND site_id IS NOT NULL AND role IS NOT NULL)
```

- `portal_accounts_decided_by_fkey`: 종류 `f`, 필드 `["decided_by"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (decided_by) REFERENCES users(id)
```

- `portal_accounts_organization_id_fkey`: 종류 `f`, 필드 `["organization_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.organizations` `["id"]`.

```sql
FOREIGN KEY (organization_id) REFERENCES organizations(id)
```

- `portal_accounts_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `portal_accounts_requested_discipline_codes_check`: 종류 `c`, 필드 `["requested_discipline_codes"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (jsonb_typeof(requested_discipline_codes) = 'array'::text)
```

- `portal_accounts_requested_role_check`: 종류 `c`, 필드 `["requested_role"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (requested_role::text = ANY (ARRAY['field'::character varying, 'hq'::character varying]::text[]))
```

- `portal_accounts_role_check`: 종류 `c`, 필드 `["role"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (role::text = ANY (ARRAY['field'::character varying, 'hq'::character varying]::text[]))
```

- `portal_accounts_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id)
```

- `portal_accounts_status_check`: 종류 `c`, 필드 `["status"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status::text = ANY (ARRAY['pending'::character varying, 'approved'::character varying, 'rejected'::character varying]::text[]))
```

- `portal_accounts_user_id_fkey`: 종류 `f`, 필드 `["user_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (user_id) REFERENCES users(id)
```

- `portal_accounts_user_id_key`: 종류 `u`, 필드 `["user_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (user_id)
```

- `portal_accounts_username_key`: 종류 `u`, 필드 `["username"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (username)
```

#### 인덱스 (4개)

- `portal_accounts_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX portal_accounts_pkey ON public.portal_accounts USING btree (id)
```

- `portal_accounts_status_created`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX portal_accounts_status_created ON public.portal_accounts USING btree (status, created_at)
```

- `portal_accounts_user_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX portal_accounts_user_id_key ON public.portal_accounts USING btree (user_id)
```

- `portal_accounts_username_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX portal_accounts_username_key ON public.portal_accounts USING btree (username)
```

#### 트리거 (0개)

없음.

<a id="table-public-question_archives"></a>

### `public.question_archives`

DB 설명: Site question/answer Markdown archives. Full content lives in files, not chat sessions.

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{alo_app=arwdDxt/alo_app,alo_db_owner=arwd/alo_app}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `title` | `text` | false | — | — | — | — | — |
| 4 | `asked_at` | `timestamp with time zone` | false | — | — | — | — | — |
| 5 | `archive_file_id` | `uuid` | false | — | — | — | — | — |
| 6 | `description` | `text` | true | — | — | — | — | — |
| 7 | `created_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |

#### 제약 (5개)

- `question_archives_archive_file_id_fkey`: 종류 `f`, 필드 `["archive_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (archive_file_id) REFERENCES files(id)
```

- `question_archives_archive_file_id_key`: 종류 `u`, 필드 `["archive_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (archive_file_id)
```

- `question_archives_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `question_archives_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id)
```

- `question_archives_title_check`: 종류 `c`, 필드 `["title"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(title)) >= 1 AND length(btrim(title)) <= 200)
```

#### 인덱스 (3개)

- `question_archives_archive_file_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX question_archives_archive_file_id_key ON public.question_archives USING btree (archive_file_id)
```

- `question_archives_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX question_archives_pkey ON public.question_archives USING btree (id)
```

- `question_archives_site_date_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX question_archives_site_date_idx ON public.question_archives USING btree (site_id, asked_at DESC, id)
```

#### 트리거 (0개)

없음.

<a id="table-public-schedule_sources"></a>

### `public.schedule_sources`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{alo_app=arwdDxt/alo_app,alo_db_owner=arwd/alo_app}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `schedule_id` | `uuid` | false | — | — | — | — | — |
| 3 | `file_id` | `uuid` | false | — | — | — | — | — |
| 4 | `display_order` | `integer` | false | — | — | — | — | — |
| 5 | `description` | `text` | true | — | — | — | — | — |

#### 제약 (6개)

- `schedule_sources_display_order_check`: 종류 `c`, 필드 `["display_order"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (display_order >= 0)
```

- `schedule_sources_file_id_fkey`: 종류 `f`, 필드 `["file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (file_id) REFERENCES files(id)
```

- `schedule_sources_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `schedule_sources_schedule_id_file_id_key`: 종류 `u`, 필드 `["schedule_id", "file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (schedule_id, file_id)
```

- `schedule_sources_schedule_id_fkey`: 종류 `f`, 필드 `["schedule_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.schedules` `["id"]`.

```sql
FOREIGN KEY (schedule_id) REFERENCES schedules(id)
```

- `schedule_sources_schedule_id_id_key`: 종류 `u`, 필드 `["schedule_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (schedule_id, id)
```

#### 인덱스 (4개)

- `schedule_sources_file_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX schedule_sources_file_idx ON public.schedule_sources USING btree (file_id)
```

- `schedule_sources_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX schedule_sources_pkey ON public.schedule_sources USING btree (id)
```

- `schedule_sources_schedule_id_file_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX schedule_sources_schedule_id_file_id_key ON public.schedule_sources USING btree (schedule_id, file_id)
```

- `schedule_sources_schedule_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX schedule_sources_schedule_id_id_key ON public.schedule_sources USING btree (schedule_id, id)
```

#### 트리거 (0개)

없음.

<a id="table-public-schedule_task_locations"></a>

### `public.schedule_task_locations`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{alo_app=arwdDxt/alo_app,alo_db_owner=arwd/alo_app}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `site_id` | `uuid` | false | — | — | — | — | — |
| 2 | `schedule_id` | `uuid` | false | — | — | — | — | — |
| 3 | `task_id` | `uuid` | false | — | — | — | — | — |
| 4 | `location_id` | `uuid` | false | — | — | — | — | — |

#### 제약 (4개)

- `schedule_task_locations_pkey`: 종류 `p`, 필드 `["task_id", "location_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (task_id, location_id)
```

- `schedule_task_locations_schedule_id_task_id_fkey`: 종류 `f`, 필드 `["schedule_id", "task_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.schedule_tasks` `["schedule_id", "id"]`.

```sql
FOREIGN KEY (schedule_id, task_id) REFERENCES schedule_tasks(schedule_id, id)
```

- `schedule_task_locations_site_id_location_id_fkey`: 종류 `f`, 필드 `["site_id", "location_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.locations` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, location_id) REFERENCES locations(site_id, id)
```

- `schedule_task_locations_site_id_schedule_id_fkey`: 종류 `f`, 필드 `["site_id", "schedule_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.schedules` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, schedule_id) REFERENCES schedules(site_id, id)
```

#### 인덱스 (2개)

- `schedule_task_locations_location_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX schedule_task_locations_location_idx ON public.schedule_task_locations USING btree (location_id)
```

- `schedule_task_locations_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX schedule_task_locations_pkey ON public.schedule_task_locations USING btree (task_id, location_id)
```

#### 트리거 (0개)

없음.

<a id="table-public-schedule_tasks"></a>

### `public.schedule_tasks`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{alo_app=arwdDxt/alo_app,alo_db_owner=arwd/alo_app}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `schedule_id` | `uuid` | false | — | — | — | — | — |
| 3 | `schedule_source_id` | `uuid` | true | — | — | — | — | — |
| 4 | `source_task_id` | `text` | true | — | — | — | — | — |
| 5 | `display_order` | `integer` | false | — | — | — | — | — |
| 6 | `week` | `text` | true | — | — | — | — | — |
| 7 | `task_name` | `text` | false | — | — | — | — | — |
| 8 | `start` | `date` | true | — | — | — | — | — |
| 9 | `finish` | `date` | true | — | — | — | — | — |
| 10 | `predecessor_id` | `uuid` | true | — | — | — | — | — |
| 11 | `successor_id` | `uuid` | true | — | — | — | — | — |
| 12 | `surface_type` | `text` | true | — | — | — | — | Related surface only: floor/ceiling/wall or SQL NULL. Not activity completion or progress. |
| 13 | `category_codes` | `text[]` | false | `'{}'::text[]` | — | — | — | — |
| 14 | `processing_route` | `text` | true | — | — | — | — | ai / field / manual_check; independent of category_codes and completion. |
| 15 | `effective_start` | `date` | true | — | — | — | — | — |
| 16 | `effective_finish` | `date` | true | — | — | — | — | — |
| 17 | `plan_state` | `text` | false | `'active'::text` | — | — | — | — |
| 18 | `effective_source_task_id` | `text` | true | — | — | — | — | — |
| 19 | `effective_display_order` | `integer` | true | — | — | — | — | — |
| 20 | `actual_start` | `date` | true | — | — | — | — | — |
| 21 | `plan_created_event_id` | `uuid` | true | — | — | — | — | — |

#### 제약 (25개)

- `schedule_tasks_category_tags_check`: 종류 `c`, 필드 `["category_codes"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (category_codes <@ ARRAY['wall'::text, 'floor'::text, 'ceiling'::text, 'fixture'::text, 'mep'::text, 'admin'::text, 'other'::text] AND array_position(category_codes, NULL::text) IS NULL)
```

- `schedule_tasks_check`: 종류 `c`, 필드 `["start", "finish"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (start IS NULL OR finish IS NULL OR finish >= start)
```

- `schedule_tasks_check1`: 종류 `c`, 필드 `["predecessor_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (predecessor_id IS NULL OR predecessor_id <> id)
```

- `schedule_tasks_check2`: 종류 `c`, 필드 `["successor_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (successor_id IS NULL OR successor_id <> id)
```

- `schedule_tasks_check3`: 종류 `c`, 필드 `["predecessor_id", "successor_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (predecessor_id IS NULL OR successor_id IS NULL OR predecessor_id <> successor_id)
```

- `schedule_tasks_check4`: 종류 `c`, 필드 `["effective_start", "start", "effective_finish", "finish"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (COALESCE(effective_start, start) <= COALESCE(effective_finish, finish))
```

- `schedule_tasks_display_order_check`: 종류 `c`, 필드 `["display_order"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (display_order >= 0)
```

- `schedule_tasks_effective_display_order_check`: 종류 `c`, 필드 `["effective_display_order"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (effective_display_order IS NULL OR effective_display_order >= 0)
```

- `schedule_tasks_effective_source_task_id_check`: 종류 `c`, 필드 `["effective_source_task_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (effective_source_task_id IS NULL OR length(btrim(effective_source_task_id)) > 0)
```

- `schedule_tasks_evidence_route_check`: 종류 `c`, 필드 `["processing_route"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (processing_route = ANY (ARRAY['ai'::text, 'field'::text, 'manual_check'::text]))
```

- `schedule_tasks_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `schedule_tasks_plan_created_event_id_fkey`: 종류 `f`, 필드 `["plan_created_event_id"]`; validated=`true`, deferrable=`true`, initially_deferred=`true`.

  참조: `public.task_events` `["id"]`.

```sql
FOREIGN KEY (plan_created_event_id) REFERENCES task_events(id) DEFERRABLE INITIALLY DEFERRED
```

- `schedule_tasks_plan_source_required`: 종류 `c`, 필드 `["schedule_source_id", "plan_created_event_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (schedule_source_id IS NOT NULL OR plan_created_event_id IS NOT NULL)
```

- `schedule_tasks_plan_state_check`: 종류 `c`, 필드 `["plan_state"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (plan_state = ANY (ARRAY['active'::text, 'cancelled'::text]))
```

- `schedule_tasks_schedule_id_fkey`: 종류 `f`, 필드 `["schedule_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.schedules` `["id"]`.

```sql
FOREIGN KEY (schedule_id) REFERENCES schedules(id)
```

- `schedule_tasks_schedule_id_id_key`: 종류 `u`, 필드 `["schedule_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (schedule_id, id)
```

- `schedule_tasks_schedule_id_predecessor_id_fkey`: 종류 `f`, 필드 `["schedule_id", "predecessor_id"]`; validated=`true`, deferrable=`true`, initially_deferred=`true`.

  참조: `public.schedule_tasks` `["schedule_id", "id"]`.

```sql
FOREIGN KEY (schedule_id, predecessor_id) REFERENCES schedule_tasks(schedule_id, id) DEFERRABLE INITIALLY DEFERRED
```

- `schedule_tasks_schedule_id_predecessor_id_key`: 종류 `u`, 필드 `["schedule_id", "predecessor_id"]`; validated=`true`, deferrable=`true`, initially_deferred=`true`.

```sql
UNIQUE (schedule_id, predecessor_id) DEFERRABLE INITIALLY DEFERRED
```

- `schedule_tasks_schedule_id_schedule_source_id_fkey`: 종류 `f`, 필드 `["schedule_id", "schedule_source_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.schedule_sources` `["schedule_id", "id"]`.

```sql
FOREIGN KEY (schedule_id, schedule_source_id) REFERENCES schedule_sources(schedule_id, id)
```

- `schedule_tasks_schedule_id_successor_id_fkey`: 종류 `f`, 필드 `["schedule_id", "successor_id"]`; validated=`true`, deferrable=`true`, initially_deferred=`true`.

  참조: `public.schedule_tasks` `["schedule_id", "id"]`.

```sql
FOREIGN KEY (schedule_id, successor_id) REFERENCES schedule_tasks(schedule_id, id) DEFERRABLE INITIALLY DEFERRED
```

- `schedule_tasks_schedule_id_successor_id_key`: 종류 `u`, 필드 `["schedule_id", "successor_id"]`; validated=`true`, deferrable=`true`, initially_deferred=`true`.

```sql
UNIQUE (schedule_id, successor_id) DEFERRABLE INITIALLY DEFERRED
```

- `schedule_tasks_schedule_source_id_source_task_id_key`: 종류 `u`, 필드 `["schedule_source_id", "source_task_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (schedule_source_id, source_task_id)
```

- `schedule_tasks_surface_type_check`: 종류 `c`, 필드 `["surface_type"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (surface_type = ANY (ARRAY['floor'::text, 'ceiling'::text, 'wall'::text]))
```

- `schedule_tasks_task_name_check`: 종류 `c`, 필드 `["task_name"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(task_name)) > 0)
```

- `schedule_tasks_validate_links`: 종류 `t`, 필드 —; validated=`true`, deferrable=`true`, initially_deferred=`true`.

```sql
TRIGGER DEFERRABLE INITIALLY DEFERRED
```

#### 인덱스 (8개)

- `schedule_tasks_dates_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX schedule_tasks_dates_idx ON public.schedule_tasks USING btree (schedule_id, start, finish)
```

- `schedule_tasks_order_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX schedule_tasks_order_idx ON public.schedule_tasks USING btree (schedule_id, display_order, id)
```

- `schedule_tasks_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX schedule_tasks_pkey ON public.schedule_tasks USING btree (id)
```

- `schedule_tasks_schedule_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX schedule_tasks_schedule_id_id_key ON public.schedule_tasks USING btree (schedule_id, id)
```

- `schedule_tasks_schedule_id_predecessor_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX schedule_tasks_schedule_id_predecessor_id_key ON public.schedule_tasks USING btree (schedule_id, predecessor_id)
```

- `schedule_tasks_schedule_id_successor_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX schedule_tasks_schedule_id_successor_id_key ON public.schedule_tasks USING btree (schedule_id, successor_id)
```

- `schedule_tasks_schedule_source_id_source_task_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX schedule_tasks_schedule_source_id_source_task_id_key ON public.schedule_tasks USING btree (schedule_source_id, source_task_id)
```

- `schedule_tasks_surface_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX schedule_tasks_surface_idx ON public.schedule_tasks USING btree (schedule_id, surface_type, display_order)
```

#### 트리거 (3개)

- `schedule_tasks_lock`: enabled=`O`, 함수=`public.lock_schedule_tasks`.

```sql
CREATE TRIGGER schedule_tasks_lock BEFORE INSERT OR DELETE OR UPDATE ON schedule_tasks FOR EACH ROW EXECUTE FUNCTION lock_schedule_tasks()
```

- `schedule_tasks_manual_plan_origin`: enabled=`O`, 함수=`public.validate_manual_plan_origin`.

```sql
CREATE TRIGGER schedule_tasks_manual_plan_origin BEFORE INSERT OR UPDATE ON schedule_tasks FOR EACH ROW EXECUTE FUNCTION validate_manual_plan_origin()
```

- `schedule_tasks_validate_links`: enabled=`O`, 함수=`public.validate_schedule_task_links`.

```sql
CREATE CONSTRAINT TRIGGER schedule_tasks_validate_links AFTER INSERT OR UPDATE ON schedule_tasks DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION validate_schedule_task_links()
```

<a id="table-public-schedules"></a>

### `public.schedules`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{alo_app=arwdDxt/alo_app,alo_db_owner=arwd/alo_app}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `version` | `text` | false | — | — | — | — | — |
| 4 | `document_date` | `date` | true | — | — | — | — | — |
| 5 | `description` | `text` | true | — | — | — | — | — |
| 6 | `created_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |
| 7 | `plan_revision` | `integer` | false | `0` | — | — | — | — |

#### 제약 (6개)

- `schedules_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `schedules_plan_revision_check`: 종류 `c`, 필드 `["plan_revision"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (plan_revision >= 0)
```

- `schedules_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id)
```

- `schedules_site_id_id_key`: 종류 `u`, 필드 `["site_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, id)
```

- `schedules_site_id_version_key`: 종류 `u`, 필드 `["site_id", "version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, version)
```

- `schedules_version_check`: 종류 `c`, 필드 `["version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (version ~ '^v[0-9]{3,}$'::text)
```

#### 인덱스 (3개)

- `schedules_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX schedules_pkey ON public.schedules USING btree (id)
```

- `schedules_site_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX schedules_site_id_id_key ON public.schedules USING btree (site_id, id)
```

- `schedules_site_id_version_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX schedules_site_id_version_key ON public.schedules USING btree (site_id, version)
```

#### 트리거 (0개)

없음.

<a id="table-public-site_deletions"></a>

### `public.site_deletions`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arw/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | — | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `requester_id` | `uuid` | false | — | — | — | — | — |
| 4 | `organization_id` | `uuid` | false | — | — | — | — | — |
| 5 | `request_digest` | `text` | false | — | — | — | — | — |
| 6 | `created_at` | `timestamp with time zone` | false | — | — | — | — | — |
| 7 | `purge_at` | `timestamp with time zone` | false | — | — | — | — | — |
| 8 | `cancelled_at` | `timestamp with time zone` | true | — | — | — | — | — |

#### 제약 (7개)

- `site_deletions_check`: 종류 `c`, 필드 `["purge_at", "created_at"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (purge_at = (created_at + '168:00:00'::interval))
```

- `site_deletions_check1`: 종류 `c`, 필드 `["cancelled_at", "created_at", "purge_at"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (cancelled_at >= created_at AND cancelled_at < purge_at)
```

- `site_deletions_organization_id_fkey`: 종류 `f`, 필드 `["organization_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.organizations` `["id"]`.

```sql
FOREIGN KEY (organization_id) REFERENCES organizations(id)
```

- `site_deletions_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `site_deletions_request_digest_check`: 종류 `c`, 필드 `["request_digest"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (request_digest ~ '^[0-9a-f]{64}$'::text)
```

- `site_deletions_requester_id_fkey`: 종류 `f`, 필드 `["requester_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (requester_id) REFERENCES users(id)
```

- `site_deletions_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id)
```

#### 인덱스 (3개)

- `site_deletions_one_pending`: unique=`true`, primary=`false`, valid=`true`, 조건식=`(cancelled_at IS NULL)`.

```sql
CREATE UNIQUE INDEX site_deletions_one_pending ON public.site_deletions USING btree (site_id) WHERE (cancelled_at IS NULL)
```

- `site_deletions_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_deletions_pkey ON public.site_deletions USING btree (id)
```

- `site_deletions_site_history`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX site_deletions_site_history ON public.site_deletions USING btree (site_id)
```

#### 트리거 (0개)

없음.

<a id="table-public-site_lifecycle_requests"></a>

### `public.site_lifecycle_requests`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arw/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | — | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `kind` | `text` | false | — | — | — | — | — |
| 4 | `status` | `text` | false | — | — | — | — | — |
| 5 | `requester_id` | `uuid` | false | — | — | — | — | — |
| 6 | `organization_id` | `uuid` | false | — | — | — | — | — |
| 7 | `reason` | `text` | false | `''::text` | — | — | — | — |
| 8 | `snapshot` | `jsonb` | false | — | — | — | — | — |
| 9 | `request_digest` | `text` | false | — | — | — | — | — |
| 10 | `lifecycle_revision` | `integer` | false | — | — | — | — | — |
| 11 | `created_at` | `timestamp with time zone` | false | — | — | — | — | — |
| 12 | `decided_by` | `uuid` | true | — | — | — | — | — |
| 13 | `decided_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 14 | `decision_body` | `text` | false | `''::text` | — | — | — | — |
| 15 | `decision_digest` | `text` | true | — | — | — | — | — |

#### 제약 (16개)

- `site_lifecycle_requests_check`: 종류 `c`, 필드 `["kind", "status"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (kind = 'close'::text AND status = 'applied'::text OR kind = 'restore'::text AND (status = ANY (ARRAY['pending'::text, 'approved'::text, 'rejected'::text])))
```

- `site_lifecycle_requests_check1`: 종류 `c`, 필드 `["status", "decided_by", "decided_at", "decision_digest"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK ((status = 'pending'::text) = (decided_by IS NULL AND decided_at IS NULL AND decision_digest IS NULL))
```

- `site_lifecycle_requests_check2`: 종류 `c`, 필드 `["status", "decided_by", "decided_at", "decision_digest"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status = 'pending'::text OR decided_by IS NOT NULL AND decided_at IS NOT NULL AND decision_digest IS NOT NULL)
```

- `site_lifecycle_requests_decided_by_fkey`: 종류 `f`, 필드 `["decided_by"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (decided_by) REFERENCES users(id)
```

- `site_lifecycle_requests_decision_body_check`: 종류 `c`, 필드 `["decision_body"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(decision_body) <= 2000)
```

- `site_lifecycle_requests_decision_digest_check`: 종류 `c`, 필드 `["decision_digest"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (decision_digest ~ '^[0-9a-f]{64}$'::text)
```

- `site_lifecycle_requests_kind_check`: 종류 `c`, 필드 `["kind"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (kind = ANY (ARRAY['close'::text, 'restore'::text]))
```

- `site_lifecycle_requests_lifecycle_revision_check`: 종류 `c`, 필드 `["lifecycle_revision"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (lifecycle_revision > 0)
```

- `site_lifecycle_requests_organization_id_fkey`: 종류 `f`, 필드 `["organization_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.organizations` `["id"]`.

```sql
FOREIGN KEY (organization_id) REFERENCES organizations(id)
```

- `site_lifecycle_requests_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `site_lifecycle_requests_reason_check`: 종류 `c`, 필드 `["reason"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(reason) <= 2000)
```

- `site_lifecycle_requests_request_digest_check`: 종류 `c`, 필드 `["request_digest"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (request_digest ~ '^[0-9a-f]{64}$'::text)
```

- `site_lifecycle_requests_requester_id_fkey`: 종류 `f`, 필드 `["requester_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (requester_id) REFERENCES users(id)
```

- `site_lifecycle_requests_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id)
```

- `site_lifecycle_requests_site_id_id_key`: 종류 `u`, 필드 `["site_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, id)
```

- `site_lifecycle_requests_snapshot_check`: 종류 `c`, 필드 `["snapshot"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (jsonb_typeof(snapshot) = 'object'::text)
```

#### 인덱스 (4개)

- `site_lifecycle_history`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX site_lifecycle_history ON public.site_lifecycle_requests USING btree (site_id, created_at DESC)
```

- `site_lifecycle_one_pending_restore`: unique=`true`, primary=`false`, valid=`true`, 조건식=`((kind = 'restore'::text) AND (status = 'pending'::text))`.

```sql
CREATE UNIQUE INDEX site_lifecycle_one_pending_restore ON public.site_lifecycle_requests USING btree (site_id) WHERE ((kind = 'restore'::text) AND (status = 'pending'::text))
```

- `site_lifecycle_requests_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_lifecycle_requests_pkey ON public.site_lifecycle_requests USING btree (id)
```

- `site_lifecycle_requests_site_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_lifecycle_requests_site_id_id_key ON public.site_lifecycle_requests USING btree (site_id, id)
```

#### 트리거 (0개)

없음.

<a id="table-public-site_memberships"></a>

### `public.site_memberships`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arwd/postgres,alo_db_owner=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `site_id` | `uuid` | false | — | — | — | — | — |
| 2 | `user_id` | `uuid` | false | — | — | — | — | — |
| 3 | `organization_id` | `uuid` | false | — | — | — | — | — |
| 4 | `role` | `text` | false | — | — | — | — | — |
| 5 | `is_active` | `boolean` | false | `true` | — | — | — | — |

#### 제약 (5개)

- `site_memberships_organization_id_fkey`: 종류 `f`, 필드 `["organization_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.organizations` `["id"]`.

```sql
FOREIGN KEY (organization_id) REFERENCES organizations(id)
```

- `site_memberships_pkey`: 종류 `p`, 필드 `["site_id", "user_id", "organization_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (site_id, user_id, organization_id)
```

- `site_memberships_role_check`: 종류 `c`, 필드 `["role"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (role = ANY (ARRAY['hq'::text, 'field'::text, 'viewer'::text]))
```

- `site_memberships_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id)
```

- `site_memberships_user_id_fkey`: 종류 `f`, 필드 `["user_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (user_id) REFERENCES users(id)
```

#### 인덱스 (2개)

- `site_memberships_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_memberships_pkey ON public.site_memberships USING btree (site_id, user_id, organization_id)
```

- `site_memberships_user_site_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX site_memberships_user_site_idx ON public.site_memberships USING btree (user_id, site_id)
```

#### 트리거 (0개)

없음.

<a id="table-public-site_purge_jobs"></a>

### `public.site_purge_jobs`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `site_id` | `uuid` | false | — | — | — | — | — |
| 2 | `site_code` | `text` | false | — | — | — | — | — |
| 3 | `paths` | `jsonb` | false | — | — | — | — | — |
| 4 | `archive_file_ids` | `jsonb` | false | — | — | — | — | — |
| 5 | `created_at` | `timestamp with time zone` | false | — | — | — | — | — |
| 6 | `completed_at` | `timestamp with time zone` | true | — | — | — | — | — |

#### 제약 (5개)

- `site_purge_jobs_archive_file_ids_check`: 종류 `c`, 필드 `["archive_file_ids"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (jsonb_typeof(archive_file_ids) = 'array'::text)
```

- `site_purge_jobs_check`: 종류 `c`, 필드 `["completed_at", "paths", "archive_file_ids"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (completed_at IS NULL OR paths = '[]'::jsonb AND archive_file_ids = '[]'::jsonb)
```

- `site_purge_jobs_paths_check`: 종류 `c`, 필드 `["paths"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (jsonb_typeof(paths) = 'array'::text)
```

- `site_purge_jobs_pkey`: 종류 `p`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (site_id)
```

- `site_purge_jobs_site_code_key`: 종류 `u`, 필드 `["site_code"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_code)
```

#### 인덱스 (2개)

- `site_purge_jobs_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_purge_jobs_pkey ON public.site_purge_jobs USING btree (site_id)
```

- `site_purge_jobs_site_code_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_purge_jobs_site_code_key ON public.site_purge_jobs USING btree (site_code)
```

#### 트리거 (0개)

없음.

<a id="table-public-sites"></a>

### `public.sites`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{alo_app=arwdDxt/alo_app,alo_db_owner=arwd/alo_app}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `code` | `text` | false | — | — | — | — | — |
| 3 | `name` | `text` | false | — | — | — | — | — |
| 4 | `address` | `text` | true | — | — | — | — | — |
| 5 | `timezone` | `text` | false | — | — | — | — | — |
| 6 | `description` | `text` | true | — | — | — | — | — |
| 7 | `created_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |
| 8 | `latitude` | `numeric(8,5)` | true | — | — | — | — | — |
| 9 | `longitude` | `numeric(8,5)` | true | — | — | — | — | — |
| 10 | `lifecycle_status` | `text` | false | `'active'::text` | — | — | — | — |
| 11 | `lifecycle_revision` | `integer` | false | `0` | — | — | — | — |
| 12 | `deletion_requested_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 13 | `deletion_purge_at` | `timestamp with time zone` | true | — | — | — | — | — |

#### 제약 (8개)

- `sites_check`: 종류 `c`, 필드 `["latitude", "longitude"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (latitude IS NULL AND longitude IS NULL OR latitude IS NOT NULL AND longitude IS NOT NULL AND latitude >= '-90'::integer::numeric AND latitude <= 90::numeric AND longitude >= '-180'::integer::numeric AND longitude <= 180::numeric)
```

- `sites_code_check`: 종류 `c`, 필드 `["code"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (code ~ '^[a-z0-9]+(-[a-z0-9]+)*$'::text)
```

- `sites_code_key`: 종류 `u`, 필드 `["code"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (code)
```

- `sites_deletion_dates`: 종류 `c`, 필드 `["deletion_requested_at", "deletion_purge_at"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (deletion_requested_at IS NULL AND deletion_purge_at IS NULL OR deletion_requested_at IS NOT NULL AND deletion_purge_at IS NOT NULL AND deletion_purge_at = (deletion_requested_at + '168:00:00'::interval))
```

- `sites_lifecycle_revision_check`: 종류 `c`, 필드 `["lifecycle_revision"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (lifecycle_revision >= 0)
```

- `sites_lifecycle_status_check`: 종류 `c`, 필드 `["lifecycle_status"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (lifecycle_status = ANY (ARRAY['active'::text, 'closed'::text]))
```

- `sites_name_check`: 종류 `c`, 필드 `["name"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(name)) > 0)
```

- `sites_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

#### 인덱스 (3개)

- `sites_code_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX sites_code_key ON public.sites USING btree (code)
```

- `sites_deletion_due`: unique=`false`, primary=`false`, valid=`true`, 조건식=`(deletion_requested_at IS NOT NULL)`.

```sql
CREATE INDEX sites_deletion_due ON public.sites USING btree (deletion_purge_at) WHERE (deletion_requested_at IS NOT NULL)
```

- `sites_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX sites_pkey ON public.sites USING btree (id)
```

#### 트리거 (1개)

- `site_disciplines_after_insert`: enabled=`O`, 함수=`collaboration.seed_site_disciplines`.

```sql
CREATE TRIGGER site_disciplines_after_insert AFTER INSERT ON sites FOR EACH ROW EXECUTE FUNCTION collaboration.seed_site_disciplines()
```

<a id="table-public-task_event_files"></a>

### `public.task_event_files`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arwd/postgres,alo_db_owner=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `site_id` | `uuid` | false | — | — | — | — | — |
| 2 | `event_id` | `uuid` | false | — | — | — | — | — |
| 3 | `file_id` | `uuid` | false | — | — | — | — | — |
| 4 | `sort_order` | `integer` | false | `0` | — | — | — | — |

#### 제약 (4개)

- `task_event_files_pkey`: 종류 `p`, 필드 `["event_id", "file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (event_id, file_id)
```

- `task_event_files_site_id_event_id_fkey`: 종류 `f`, 필드 `["site_id", "event_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.task_events` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, event_id) REFERENCES task_events(site_id, id)
```

- `task_event_files_site_id_file_id_fkey`: 종류 `f`, 필드 `["site_id", "file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, file_id) REFERENCES files(site_id, id)
```

- `task_event_files_sort_order_check`: 종류 `c`, 필드 `["sort_order"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (sort_order >= 0)
```

#### 인덱스 (1개)

- `task_event_files_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX task_event_files_pkey ON public.task_event_files USING btree (event_id, file_id)
```

#### 트리거 (0개)

없음.

<a id="table-public-task_events"></a>

### `public.task_events`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arwd/postgres,alo_db_owner=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `schedule_id` | `uuid` | true | — | — | — | — | — |
| 4 | `task_id` | `uuid` | true | — | — | — | — | — |
| 5 | `actor_id` | `uuid` | true | — | — | — | — | — |
| 6 | `event_type` | `text` | false | — | — | — | — | — |
| 7 | `occurred_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |
| 8 | `request_id` | `uuid` | true | — | — | — | — | — |
| 9 | `target_event_id` | `uuid` | true | — | — | — | — | — |
| 10 | `observation_id` | `uuid` | true | — | — | — | — | — |
| 11 | `body` | `text` | true | — | — | — | — | — |
| 12 | `details` | `jsonb` | false | `'{}'::jsonb` | — | — | — | Event-specific metadata and system execution state. Access uses canonical tables, without compatibility views. |

#### 제약 (18개)

- `task_events_actor_id_fkey`: 종류 `f`, 필드 `["actor_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (actor_id) REFERENCES users(id)
```

- `task_events_check`: 종류 `c`, 필드 `["event_type", "schedule_id", "task_id", "actor_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (event_type = 'workflow_state'::text OR schedule_id IS NOT NULL AND task_id IS NOT NULL AND actor_id IS NOT NULL)
```

- `task_events_check1`: 종류 `c`, 필드 `["request_id", "schedule_id", "task_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (request_id IS NULL OR schedule_id IS NOT NULL AND task_id IS NOT NULL)
```

- `task_events_check2`: 종류 `c`, 필드 `["observation_id", "schedule_id", "task_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (observation_id IS NULL OR schedule_id IS NOT NULL AND task_id IS NOT NULL)
```

- `task_events_check3`: 종류 `c`, 필드 `["event_type", "request_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK ((event_type <> ALL (ARRAY['message'::text, 'request_accept'::text, 'request_reject'::text, 'schedule_apply'::text, 'work_apply'::text])) OR request_id IS NOT NULL)
```

- `task_events_check4`: 종류 `c`, 필드 `["event_type", "target_event_id", "observation_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK ((event_type <> ALL (ARRAY['review_accept'::text, 'review_reject'::text, 'completion_confirm'::text])) OR ((target_event_id IS NOT NULL)::integer + (observation_id IS NOT NULL)::integer) = 1)
```

- `task_events_check5`: 종류 `c`, 필드 `["target_event_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (target_event_id IS NULL OR target_event_id <> id)
```

- `task_events_check6`: 종류 `c`, 필드 `["event_type", "body"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK ((event_type <> ALL (ARRAY['review_reject'::text, 'request_reject'::text])) OR btrim(COALESCE(body, ''::text)) <> ''::text)
```

- `task_events_details_check`: 종류 `c`, 필드 `["details"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (jsonb_typeof(details) = 'object'::text)
```

- `task_events_event_type_check`: 종류 `c`, 필드 `["event_type"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (event_type = ANY (ARRAY['submission'::text, 'resubmission'::text, 'review_accept'::text, 'review_reject'::text, 'completion_confirm'::text, 'message'::text, 'request_accept'::text, 'request_reject'::text, 'schedule_apply'::text, 'work_apply'::text, 'classification_change'::text, 'workflow_state'::text]))
```

- `task_events_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `task_events_schedule_id_task_id_fkey`: 종류 `f`, 필드 `["schedule_id", "task_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.schedule_tasks` `["schedule_id", "id"]`.

```sql
FOREIGN KEY (schedule_id, task_id) REFERENCES schedule_tasks(schedule_id, id)
```

- `task_events_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id)
```

- `task_events_site_id_id_key`: 종류 `u`, 필드 `["site_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, id)
```

- `task_events_site_id_schedule_id_fkey`: 종류 `f`, 필드 `["site_id", "schedule_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.schedules` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, schedule_id) REFERENCES schedules(site_id, id)
```

- `task_events_site_id_schedule_id_task_id_observation_id_fkey`: 종류 `f`, 필드 `["site_id", "schedule_id", "task_id", "observation_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.task_observations` `["site_id", "schedule_id", "task_id", "id"]`.

```sql
FOREIGN KEY (site_id, schedule_id, task_id, observation_id) REFERENCES task_observations(site_id, schedule_id, task_id, id)
```

- `task_events_site_id_schedule_id_task_id_request_id_fkey`: 종류 `f`, 필드 `["site_id", "schedule_id", "task_id", "request_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.change_requests` `["site_id", "schedule_id", "task_id", "id"]`.

```sql
FOREIGN KEY (site_id, schedule_id, task_id, request_id) REFERENCES change_requests(site_id, schedule_id, task_id, id)
```

- `task_events_site_id_target_event_id_fkey`: 종류 `f`, 필드 `["site_id", "target_event_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.task_events` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, target_event_id) REFERENCES task_events(site_id, id)
```

#### 인덱스 (11개)

- `task_events_gantt_revision_lookup`: unique=`false`, primary=`false`, valid=`true`, 조건식=`((event_type = 'workflow_state'::text) AND ((details ->> 'kind'::text) = ANY (ARRAY['gantt_revision_proposal'::text, 'gantt_revision_applied'::text])))`.

```sql
CREATE INDEX task_events_gantt_revision_lookup ON public.task_events USING btree (site_id, schedule_id, occurred_at, id) WHERE ((event_type = 'workflow_state'::text) AND ((details ->> 'kind'::text) = ANY (ARRAY['gantt_revision_proposal'::text, 'gantt_revision_applied'::text])))
```

- `task_events_observation_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=`(observation_id IS NOT NULL)`.

```sql
CREATE INDEX task_events_observation_idx ON public.task_events USING btree (observation_id) WHERE (observation_id IS NOT NULL)
```

- `task_events_one_request_application`: unique=`true`, primary=`false`, valid=`true`, 조건식=`(event_type = ANY (ARRAY['schedule_apply'::text, 'work_apply'::text]))`.

```sql
CREATE UNIQUE INDEX task_events_one_request_application ON public.task_events USING btree (request_id) WHERE (event_type = ANY (ARRAY['schedule_apply'::text, 'work_apply'::text]))
```

- `task_events_one_request_decision`: unique=`true`, primary=`false`, valid=`true`, 조건식=`(event_type = ANY (ARRAY['request_accept'::text, 'request_reject'::text]))`.

```sql
CREATE UNIQUE INDEX task_events_one_request_decision ON public.task_events USING btree (request_id) WHERE (event_type = ANY (ARRAY['request_accept'::text, 'request_reject'::text]))
```

- `task_events_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX task_events_pkey ON public.task_events USING btree (id)
```

- `task_events_request_time_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=`(request_id IS NOT NULL)`.

```sql
CREATE INDEX task_events_request_time_idx ON public.task_events USING btree (request_id, occurred_at, id) WHERE (request_id IS NOT NULL)
```

- `task_events_review_target_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=`(target_event_id IS NOT NULL)`.

```sql
CREATE INDEX task_events_review_target_idx ON public.task_events USING btree (target_event_id) WHERE (target_event_id IS NOT NULL)
```

- `task_events_site_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX task_events_site_id_id_key ON public.task_events USING btree (site_id, id)
```

- `task_events_task_time_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX task_events_task_time_idx ON public.task_events USING btree (site_id, task_id, occurred_at DESC, id)
```

- `task_events_workflow_delivery_revision`: unique=`true`, primary=`false`, valid=`true`, 조건식=`((event_type = 'workflow_state'::text) AND ((details ->> 'relation'::text) = 'workflow_vision_deliveries'::text))`.

```sql
CREATE UNIQUE INDEX task_events_workflow_delivery_revision ON public.task_events USING btree ((((details -> 'row'::text) ->> 'cycle_key'::text)), ((((details -> 'row'::text) ->> 'revision'::text))::integer)) WHERE ((event_type = 'workflow_state'::text) AND ((details ->> 'relation'::text) = 'workflow_vision_deliveries'::text))
```

- `task_events_workflow_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=`(event_type = 'workflow_state'::text)`.

```sql
CREATE UNIQUE INDEX task_events_workflow_key ON public.task_events USING btree (((details ->> 'relation'::text)), ((details ->> 'key'::text))) WHERE (event_type = 'workflow_state'::text)
```

#### 트리거 (1개)

- `task_event_scope`: enabled=`O`, 함수=`public.alo_task_event_scope`.

```sql
CREATE TRIGGER task_event_scope BEFORE INSERT OR UPDATE ON task_events FOR EACH ROW EXECUTE FUNCTION alo_task_event_scope()
```

<a id="table-public-task_observations"></a>

### `public.task_observations`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arwd/postgres,alo_db_owner=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `schedule_id` | `uuid` | false | — | — | — | — | — |
| 4 | `task_id` | `uuid` | false | — | — | — | — | — |
| 5 | `daily_record_id` | `uuid` | false | — | — | — | — | — |
| 6 | `target_key` | `text` | false | — | — | — | — | — |
| 7 | `view_key` | `text` | false | — | — | — | — | — |
| 8 | `revision` | `integer` | false | `1` | — | — | — | — |
| 9 | `installed_ratio` | `numeric` | true | — | — | — | — | — |
| 10 | `status` | `text` | false | — | — | — | — | — |
| 11 | `hold_reason` | `text` | true | — | — | — | — | — |
| 12 | `overlay_file_id` | `uuid` | true | — | — | — | — | — |
| 13 | `created_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |

#### 제약 (14개)

- `task_observations_check`: 종류 `c`, 필드 `["status", "installed_ratio"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK ((status = 'observed'::text) = (installed_ratio IS NOT NULL))
```

- `task_observations_check1`: 종류 `c`, 필드 `["status", "hold_reason"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status = 'observed'::text OR hold_reason IS NOT NULL AND btrim(hold_reason) <> ''::text)
```

- `task_observations_installed_ratio_check`: 종류 `c`, 필드 `["installed_ratio"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (installed_ratio >= 0::numeric AND installed_ratio <= 1::numeric)
```

- `task_observations_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `task_observations_revision_check`: 종류 `c`, 필드 `["revision"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (revision > 0)
```

- `task_observations_schedule_id_task_id_fkey`: 종류 `f`, 필드 `["schedule_id", "task_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.schedule_tasks` `["schedule_id", "id"]`.

```sql
FOREIGN KEY (schedule_id, task_id) REFERENCES schedule_tasks(schedule_id, id)
```

- `task_observations_site_id_daily_record_id_fkey`: 종류 `f`, 필드 `["site_id", "daily_record_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.daily_records` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, daily_record_id) REFERENCES daily_records(site_id, id)
```

- `task_observations_site_id_overlay_file_id_fkey`: 종류 `f`, 필드 `["site_id", "overlay_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, overlay_file_id) REFERENCES files(site_id, id)
```

- `task_observations_site_id_schedule_id_fkey`: 종류 `f`, 필드 `["site_id", "schedule_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.schedules` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, schedule_id) REFERENCES schedules(site_id, id)
```

- `task_observations_site_id_schedule_id_task_id_id_key`: 종류 `u`, 필드 `["site_id", "schedule_id", "task_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, schedule_id, task_id, id)
```

- `task_observations_status_check`: 종류 `c`, 필드 `["status"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status = ANY (ARRAY['observed'::text, 'unobserved'::text, 'held'::text, 'failed'::text]))
```

- `task_observations_target_key_check`: 종류 `c`, 필드 `["target_key"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (btrim(target_key) <> ''::text)
```

- `task_observations_task_id_daily_record_id_target_key_view_k_key`: 종류 `u`, 필드 `["task_id", "daily_record_id", "target_key", "view_key", "revision"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (task_id, daily_record_id, target_key, view_key, revision)
```

- `task_observations_view_key_check`: 종류 `c`, 필드 `["view_key"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (btrim(view_key) <> ''::text)
```

#### 인덱스 (3개)

- `task_observations_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX task_observations_pkey ON public.task_observations USING btree (id)
```

- `task_observations_site_id_schedule_id_task_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX task_observations_site_id_schedule_id_task_id_id_key ON public.task_observations USING btree (site_id, schedule_id, task_id, id)
```

- `task_observations_task_id_daily_record_id_target_key_view_k_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX task_observations_task_id_daily_record_id_target_key_view_k_key ON public.task_observations USING btree (task_id, daily_record_id, target_key, view_key, revision)
```

#### 트리거 (0개)

없음.

<a id="table-public-users"></a>

### `public.users`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arwd/postgres,alo_db_owner=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `auth_provider` | `text` | false | `'local'::text` | — | — | — | — |
| 3 | `auth_subject` | `text` | false | — | — | — | — | — |
| 4 | `display_name` | `text` | false | — | — | — | — | — |
| 5 | `is_active` | `boolean` | false | `true` | — | — | — | — |

#### 제약 (5개)

- `users_auth_provider_auth_subject_key`: 종류 `u`, 필드 `["auth_provider", "auth_subject"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (auth_provider, auth_subject)
```

- `users_auth_provider_check`: 종류 `c`, 필드 `["auth_provider"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (btrim(auth_provider) <> ''::text)
```

- `users_auth_subject_check`: 종류 `c`, 필드 `["auth_subject"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (btrim(auth_subject) <> ''::text)
```

- `users_display_name_check`: 종류 `c`, 필드 `["display_name"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (btrim(display_name) <> ''::text)
```

- `users_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

#### 인덱스 (2개)

- `users_auth_provider_auth_subject_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX users_auth_provider_auth_subject_key ON public.users USING btree (auth_provider, auth_subject)
```

- `users_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX users_pkey ON public.users USING btree (id)
```

#### 트리거 (0개)

없음.

<a id="table-public-vision_location_mappings"></a>

### `public.vision_location_mappings`

DB 설명: Server-approved location/view/ROI/target mapping. No store mapping is seeded by migration.

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=r/postgres,alo_db_owner=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `location_id` | `uuid` | false | — | — | — | — | — |
| 4 | `schedule_id` | `uuid` | false | — | — | — | — | — |
| 5 | `view_key` | `text` | false | — | — | — | — | — |
| 6 | `mapping_version` | `text` | false | — | — | — | — | — |
| 7 | `model_key` | `text` | false | — | — | — | — | — |
| 8 | `model_version_id` | `uuid` | false | — | — | — | — | — |
| 9 | `model_fingerprint` | `text` | false | — | — | — | — | — |
| 10 | `roi_fingerprint` | `text` | false | — | — | — | — | — |
| 11 | `quality_policy_version` | `text` | false | — | — | — | — | — |
| 12 | `target_map` | `jsonb` | false | — | — | — | — | — |
| 13 | `status` | `text` | false | `'draft'::text` | — | — | — | — |
| 14 | `approved_by` | `uuid` | true | — | — | — | — | — |
| 15 | `approved_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 16 | `created_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |
| 17 | `auto_finalize_enabled` | `boolean` | false | `false` | — | — | — | Only true after independent, site-specific accuracy validation. False by default. |
| 18 | `auto_finalize_config_digest` | `text` | true | — | — | — | — | SHA-256 of the exact mapping/model/ROI/policy/target configuration approved by the reviewer. |
| 19 | `auto_finalize_validation_sha256` | `text` | true | — | — | — | — | SHA-256 of the private, site-specific validation evidence used for approval. |
| 20 | `auto_finalize_approved_by` | `uuid` | true | — | — | — | — | — |
| 21 | `auto_finalize_approved_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 22 | `approval_mode` | `text` | false | `'manual_validation'::text` | — | — | — | — |
| 23 | `policy_authorization` | `jsonb` | true | — | — | — | — | User-authorized automatic operating policy, bound to exact config. Not field accuracy validation. |

#### 제약 (20개)

- `vision_location_mapping_approval_provenance`: 종류 `c`, 필드 `["status", "approved_at", "approval_mode", "approved_by", "policy_authorization"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status <> 'approved'::text OR approved_at IS NOT NULL AND (approval_mode = 'manual_validation'::text AND approved_by IS NOT NULL OR approval_mode = 'quality_auto'::text AND policy_authorization IS NOT NULL))
```

- `vision_location_mappings_approval_mode_check`: 종류 `c`, 필드 `["approval_mode"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (approval_mode = ANY (ARRAY['manual_validation'::text, 'quality_auto'::text]))
```

- `vision_location_mappings_approved_by_fkey`: 종류 `f`, 필드 `["approved_by"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (approved_by) REFERENCES users(id)
```

- `vision_location_mappings_auto_finalize_approved_by_fkey`: 종류 `f`, 필드 `["auto_finalize_approved_by"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (auto_finalize_approved_by) REFERENCES users(id)
```

- `vision_location_mappings_mapping_version_check`: 종류 `c`, 필드 `["mapping_version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (mapping_version ~ '^[A-Za-z0-9._-]{1,64}$'::text)
```

- `vision_location_mappings_model_fingerprint_check`: 종류 `c`, 필드 `["model_fingerprint"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (model_fingerprint ~ '^[0-9a-f]{64}$'::text)
```

- `vision_location_mappings_model_key_check`: 종류 `c`, 필드 `["model_key"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(model_key)) >= 1 AND length(btrim(model_key)) <= 128)
```

- `vision_location_mappings_model_version_id_fkey`: 종류 `f`, 필드 `["model_version_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.model_versions` `["id"]`.

```sql
FOREIGN KEY (model_version_id) REFERENCES model_versions(id)
```

- `vision_location_mappings_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `vision_location_mappings_quality_policy_version_check`: 종류 `c`, 필드 `["quality_policy_version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(quality_policy_version)) >= 1 AND length(btrim(quality_policy_version)) <= 64)
```

- `vision_location_mappings_roi_fingerprint_check`: 종류 `c`, 필드 `["roi_fingerprint"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (roi_fingerprint ~ '^[0-9a-f]{64}$'::text)
```

- `vision_location_mappings_site_id_id_key`: 종류 `u`, 필드 `["site_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, id)
```

- `vision_location_mappings_site_id_location_id_fkey`: 종류 `f`, 필드 `["site_id", "location_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.locations` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, location_id) REFERENCES locations(site_id, id)
```

- `vision_location_mappings_site_id_location_id_schedule_id_vi_key`: 종류 `u`, 필드 `["site_id", "location_id", "schedule_id", "view_key", "mapping_version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, location_id, schedule_id, view_key, mapping_version)
```

- `vision_location_mappings_site_id_schedule_id_fkey`: 종류 `f`, 필드 `["site_id", "schedule_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.schedules` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, schedule_id) REFERENCES schedules(site_id, id)
```

- `vision_location_mappings_status_check`: 종류 `c`, 필드 `["status"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status = ANY (ARRAY['draft'::text, 'approved'::text, 'retired'::text]))
```

- `vision_location_mappings_target_map_check`: 종류 `c`, 필드 `["target_map"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (jsonb_typeof(target_map) = 'array'::text AND jsonb_array_length(target_map) > 0)
```

- `vision_location_mappings_view_key_check`: 종류 `c`, 필드 `["view_key"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(view_key)) >= 1 AND length(btrim(view_key)) <= 128)
```

- `vision_mapping_auto_finalize_evidence_check`: 종류 `c`, 필드 `["auto_finalize_enabled", "auto_finalize_config_digest", "auto_finalize_validation_sha256", "auto_finalize_approved_by", "auto_finalize_approved_at", "status"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (NOT auto_finalize_enabled AND auto_finalize_config_digest IS NULL AND auto_finalize_validation_sha256 IS NULL AND auto_finalize_approved_by IS NULL AND auto_finalize_approved_at IS NULL OR auto_finalize_enabled AND status = 'approved'::text AND auto_finalize_config_digest IS NOT NULL AND auto_finalize_config_digest ~ '^[0-9a-f]{64}$'::text AND auto_finalize_validation_sha256 IS NOT NULL AND auto_finalize_validation_sha256 ~ '^[0-9a-f]{64}$'::text AND auto_finalize_approved_by IS NOT NULL AND auto_finalize_approved_at IS NOT NULL)
```

- `vision_quality_auto_policy_check`: 종류 `c`, 필드 `["approval_mode", "policy_authorization", "status", "auto_finalize_enabled"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (COALESCE(approval_mode = 'manual_validation'::text AND policy_authorization IS NULL OR approval_mode = 'quality_auto'::text AND status = 'approved'::text AND NOT auto_finalize_enabled AND policy_authorization IS NOT NULL AND jsonb_typeof(policy_authorization) = 'object'::text AND policy_authorization ?& ARRAY['policy_id'::text, 'source'::text, 'authorized_at'::text, 'authorization_sha256'::text, 'config_digest'::text] AND (policy_authorization ->> 'policy_id'::text) = 'quality-auto-v1'::text AND (policy_authorization ->> 'source'::text) = 'conversation_user'::text AND (policy_authorization ->> 'authorization_sha256'::text) ~ '^[0-9a-f]{64}$'::text AND (policy_authorization ->> 'config_digest'::text) ~ '^[0-9a-f]{64}$'::text AND jsonb_typeof(policy_authorization -> 'authorized_at'::text) = 'string'::text, false))
```

#### 인덱스 (4개)

- `vision_location_mappings_one_approved_idx`: unique=`true`, primary=`false`, valid=`true`, 조건식=`(status = 'approved'::text)`.

```sql
CREATE UNIQUE INDEX vision_location_mappings_one_approved_idx ON public.vision_location_mappings USING btree (site_id, location_id, schedule_id, view_key) WHERE (status = 'approved'::text)
```

- `vision_location_mappings_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX vision_location_mappings_pkey ON public.vision_location_mappings USING btree (id)
```

- `vision_location_mappings_site_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX vision_location_mappings_site_id_id_key ON public.vision_location_mappings USING btree (site_id, id)
```

- `vision_location_mappings_site_id_location_id_schedule_id_vi_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX vision_location_mappings_site_id_location_id_schedule_id_vi_key ON public.vision_location_mappings USING btree (site_id, location_id, schedule_id, view_key, mapping_version)
```

#### 트리거 (0개)

없음.

<a id="table-public-vision_photo_candidates"></a>

### `public.vision_photo_candidates`

DB 설명: Idempotent per-photo daily inference queue and immutable selection/archive provenance.

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arw/postgres,alo_db_owner=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `daily_record_id` | `uuid` | false | — | — | — | — | — |
| 4 | `photo_file_id` | `uuid` | false | — | — | — | — | — |
| 5 | `mapping_id` | `uuid` | false | — | — | — | — | — |
| 6 | `model_version_id` | `uuid` | false | — | — | — | — | — |
| 7 | `captured_at` | `timestamp with time zone` | false | — | — | — | — | — |
| 8 | `capture_slot` | `timestamp with time zone` | false | — | — | — | — | — |
| 9 | `view_key` | `text` | false | — | — | — | — | — |
| 10 | `mapping_version` | `text` | false | — | — | — | — | — |
| 11 | `model_fingerprint` | `text` | false | — | — | — | — | — |
| 12 | `roi_fingerprint` | `text` | false | — | — | — | — | — |
| 13 | `quality_policy_version` | `text` | false | — | — | — | — | — |
| 14 | `source_sha256` | `text` | false | — | — | — | — | — |
| 15 | `request_id` | `uuid` | false | — | — | — | — | — |
| 16 | `request_digest` | `text` | false | — | — | — | — | — |
| 17 | `result_digest` | `text` | true | — | — | — | — | — |
| 18 | `input_fingerprint` | `text` | false | — | — | — | — | — |
| 19 | `status` | `text` | false | `'queued'::text` | — | — | — | — |
| 20 | `attempt_count` | `integer` | false | `0` | — | — | — | — |
| 21 | `next_attempt_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 22 | `claim_id` | `uuid` | true | — | — | — | — | — |
| 23 | `claim_owner` | `text` | true | — | — | — | — | — |
| 24 | `claim_expires_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 25 | `error_code` | `text` | true | — | — | — | — | — |
| 26 | `temp_key` | `text` | true | — | — | — | — | — |
| 27 | `archive_key` | `text` | true | — | — | — | — | — |
| 28 | `archive_expires_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 29 | `expired_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 30 | `manifest_sha256` | `text` | true | — | — | — | — | — |
| 31 | `result_file_id` | `uuid` | true | — | — | — | — | — |
| 32 | `quality_summary` | `jsonb` | true | — | — | — | — | — |
| 33 | `rank` | `integer` | true | — | — | — | — | — |
| 34 | `selection_reason` | `text` | true | — | — | — | — | — |
| 35 | `artifact_state` | `text` | false | `'none'::text` | — | — | — | — |
| 36 | `run_revision` | `integer` | false | `1` | — | — | — | — |
| 37 | `created_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |
| 38 | `finished_at` | `timestamp with time zone` | true | — | — | — | — | — |

#### 제약 (34개)

- `vision_photo_candidates_artifact_state_check`: 종류 `c`, 필드 `["artifact_state"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (artifact_state = ANY (ARRAY['none'::text, 'temp'::text, 'archiving'::text, 'archived'::text, 'selected'::text, 'expired'::text]))
```

- `vision_photo_candidates_attempt_count_check`: 종류 `c`, 필드 `["attempt_count"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (attempt_count >= 0)
```

- `vision_photo_candidates_check`: 종류 `c`, 필드 `["status", "claim_id", "claim_owner", "claim_expires_at"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK ((status = 'processing'::text) = (claim_id IS NOT NULL AND claim_owner IS NOT NULL AND claim_expires_at IS NOT NULL))
```

- `vision_photo_candidates_check1`: 종류 `c`, 필드 `["status", "manifest_sha256", "quality_summary", "result_file_id", "artifact_state"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status <> 'succeeded'::text OR manifest_sha256 IS NOT NULL AND quality_summary IS NOT NULL AND (result_file_id IS NOT NULL OR artifact_state = 'expired'::text))
```

- `vision_photo_candidates_check2`: 종류 `c`, 필드 `["artifact_state", "archive_key", "manifest_sha256", "archive_expires_at"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (artifact_state <> 'archived'::text OR archive_key IS NOT NULL AND manifest_sha256 IS NOT NULL AND archive_expires_at IS NOT NULL)
```

- `vision_photo_candidates_check3`: 종류 `c`, 필드 `["artifact_state", "archive_key", "manifest_sha256", "archive_expires_at"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (artifact_state <> 'selected'::text OR archive_key IS NOT NULL AND manifest_sha256 IS NOT NULL AND archive_expires_at IS NULL)
```

- `vision_photo_candidates_check4`: 종류 `c`, 필드 `["artifact_state", "archive_key", "manifest_sha256", "archive_expires_at", "expired_at", "result_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (artifact_state <> 'expired'::text OR archive_key IS NOT NULL AND manifest_sha256 IS NOT NULL AND archive_expires_at IS NOT NULL AND expired_at IS NOT NULL AND result_file_id IS NULL)
```

- `vision_photo_candidates_claim_owner_check`: 종류 `c`, 필드 `["claim_owner"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (claim_owner IS NULL OR length(claim_owner) <= 128)
```

- `vision_photo_candidates_error_code_check`: 종류 `c`, 필드 `["error_code"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (error_code IS NULL OR length(error_code) <= 128)
```

- `vision_photo_candidates_input_fingerprint_check`: 종류 `c`, 필드 `["input_fingerprint"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (input_fingerprint ~ '^[0-9a-f]{64}$'::text)
```

- `vision_photo_candidates_manifest_sha256_check`: 종류 `c`, 필드 `["manifest_sha256"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (manifest_sha256 IS NULL OR manifest_sha256 ~ '^[0-9a-f]{64}$'::text)
```

- `vision_photo_candidates_mapping_version_check`: 종류 `c`, 필드 `["mapping_version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (mapping_version ~ '^[A-Za-z0-9._-]{1,64}$'::text)
```

- `vision_photo_candidates_model_fingerprint_check`: 종류 `c`, 필드 `["model_fingerprint"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (model_fingerprint ~ '^[0-9a-f]{64}$'::text)
```

- `vision_photo_candidates_model_version_id_fkey`: 종류 `f`, 필드 `["model_version_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.model_versions` `["id"]`.

```sql
FOREIGN KEY (model_version_id) REFERENCES model_versions(id)
```

- `vision_photo_candidates_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `vision_photo_candidates_quality_policy_version_check`: 종류 `c`, 필드 `["quality_policy_version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(quality_policy_version)) >= 1 AND length(btrim(quality_policy_version)) <= 64)
```

- `vision_photo_candidates_quality_summary_check`: 종류 `c`, 필드 `["quality_summary"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (quality_summary IS NULL OR jsonb_typeof(quality_summary) = 'object'::text)
```

- `vision_photo_candidates_rank_check`: 종류 `c`, 필드 `["rank"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (rank IS NULL OR rank > 0)
```

- `vision_photo_candidates_request_digest_check`: 종류 `c`, 필드 `["request_digest"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (request_digest ~ '^[0-9a-f]{64}$'::text)
```

- `vision_photo_candidates_result_digest_check`: 종류 `c`, 필드 `["result_digest"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (result_digest IS NULL OR result_digest ~ '^[0-9a-f]{64}$'::text)
```

- `vision_photo_candidates_roi_fingerprint_check`: 종류 `c`, 필드 `["roi_fingerprint"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (roi_fingerprint ~ '^[0-9a-f]{64}$'::text)
```

- `vision_photo_candidates_run_revision_check`: 종류 `c`, 필드 `["run_revision"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (run_revision > 0)
```

- `vision_photo_candidates_selection_reason_check`: 종류 `c`, 필드 `["selection_reason"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (selection_reason IS NULL OR length(selection_reason) <= 256)
```

- `vision_photo_candidates_site_id_daily_record_id_fkey`: 종류 `f`, 필드 `["site_id", "daily_record_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.daily_records` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, daily_record_id) REFERENCES daily_records(site_id, id)
```

- `vision_photo_candidates_site_id_daily_record_id_id_key`: 종류 `u`, 필드 `["site_id", "daily_record_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, daily_record_id, id)
```

- `vision_photo_candidates_site_id_daily_record_id_input_finge_key`: 종류 `u`, 필드 `["site_id", "daily_record_id", "input_fingerprint", "run_revision"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, daily_record_id, input_fingerprint, run_revision)
```

- `vision_photo_candidates_site_id_id_key`: 종류 `u`, 필드 `["site_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, id)
```

- `vision_photo_candidates_site_id_mapping_id_fkey`: 종류 `f`, 필드 `["site_id", "mapping_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.vision_location_mappings` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, mapping_id) REFERENCES vision_location_mappings(site_id, id)
```

- `vision_photo_candidates_site_id_photo_file_id_fkey`: 종류 `f`, 필드 `["site_id", "photo_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, photo_file_id) REFERENCES files(site_id, id)
```

- `vision_photo_candidates_site_id_request_id_key`: 종류 `u`, 필드 `["site_id", "request_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, request_id)
```

- `vision_photo_candidates_site_id_result_file_id_fkey`: 종류 `f`, 필드 `["site_id", "result_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, result_file_id) REFERENCES files(site_id, id)
```

- `vision_photo_candidates_source_sha256_check`: 종류 `c`, 필드 `["source_sha256"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (source_sha256 ~ '^[0-9a-f]{64}$'::text)
```

- `vision_photo_candidates_status_check`: 종류 `c`, 필드 `["status"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status = ANY (ARRAY['queued'::text, 'processing'::text, 'succeeded'::text, 'failed'::text, 'late'::text]))
```

- `vision_photo_candidates_view_key_check`: 종류 `c`, 필드 `["view_key"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(view_key)) >= 1 AND length(btrim(view_key)) <= 128)
```

#### 인덱스 (8개)

- `vision_photo_candidates_claim_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=`(status = ANY (ARRAY['queued'::text, 'failed'::text]))`.

```sql
CREATE INDEX vision_photo_candidates_claim_idx ON public.vision_photo_candidates USING btree (status, next_attempt_at, created_at) WHERE (status = ANY (ARRAY['queued'::text, 'failed'::text]))
```

- `vision_photo_candidates_daily_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX vision_photo_candidates_daily_idx ON public.vision_photo_candidates USING btree (site_id, daily_record_id, captured_at, id)
```

- `vision_photo_candidates_lease_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=`(status = 'processing'::text)`.

```sql
CREATE INDEX vision_photo_candidates_lease_idx ON public.vision_photo_candidates USING btree (claim_expires_at) WHERE (status = 'processing'::text)
```

- `vision_photo_candidates_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX vision_photo_candidates_pkey ON public.vision_photo_candidates USING btree (id)
```

- `vision_photo_candidates_site_id_daily_record_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX vision_photo_candidates_site_id_daily_record_id_id_key ON public.vision_photo_candidates USING btree (site_id, daily_record_id, id)
```

- `vision_photo_candidates_site_id_daily_record_id_input_finge_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX vision_photo_candidates_site_id_daily_record_id_input_finge_key ON public.vision_photo_candidates USING btree (site_id, daily_record_id, input_fingerprint, run_revision)
```

- `vision_photo_candidates_site_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX vision_photo_candidates_site_id_id_key ON public.vision_photo_candidates USING btree (site_id, id)
```

- `vision_photo_candidates_site_id_request_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX vision_photo_candidates_site_id_request_id_key ON public.vision_photo_candidates USING btree (site_id, request_id)
```

#### 트리거 (0개)

없음.

<a id="table-public-weekly_reports"></a>

### `public.weekly_reports`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{alo_app=arwdDxt/alo_app,alo_db_owner=arwd/alo_app}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `schedule_id` | `uuid` | true | — | — | — | — | — |
| 4 | `week` | `text` | false | — | — | — | — | Original report week w1/w2/...; not an ISO calendar week. |
| 5 | `period_start` | `date` | true | — | — | — | — | — |
| 6 | `period_finish` | `date` | true | — | — | — | — | — |
| 7 | `report_file_id` | `uuid` | false | — | — | — | — | — |
| 8 | `metadata_file_id` | `uuid` | false | — | — | — | — | — |
| 9 | `description` | `text` | true | — | — | — | — | — |
| 10 | `created_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |

#### 제약 (11개)

- `weekly_reports_check`: 종류 `c`, 필드 `["period_start", "period_finish"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (period_start IS NULL OR period_finish IS NULL OR period_finish >= period_start)
```

- `weekly_reports_check1`: 종류 `c`, 필드 `["report_file_id", "metadata_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (report_file_id <> metadata_file_id)
```

- `weekly_reports_metadata_file_id_fkey`: 종류 `f`, 필드 `["metadata_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (metadata_file_id) REFERENCES files(id)
```

- `weekly_reports_metadata_file_id_key`: 종류 `u`, 필드 `["metadata_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (metadata_file_id)
```

- `weekly_reports_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `weekly_reports_report_file_id_fkey`: 종류 `f`, 필드 `["report_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (report_file_id) REFERENCES files(id)
```

- `weekly_reports_report_file_id_key`: 종류 `u`, 필드 `["report_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (report_file_id)
```

- `weekly_reports_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id)
```

- `weekly_reports_site_id_schedule_id_fkey`: 종류 `f`, 필드 `["site_id", "schedule_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.schedules` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, schedule_id) REFERENCES schedules(site_id, id)
```

- `weekly_reports_site_id_week_key`: 종류 `u`, 필드 `["site_id", "week"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, week)
```

- `weekly_reports_week_check`: 종류 `c`, 필드 `["week"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (week ~ '^w[1-9][0-9]*$'::text)
```

#### 인덱스 (5개)

- `weekly_reports_metadata_file_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX weekly_reports_metadata_file_id_key ON public.weekly_reports USING btree (metadata_file_id)
```

- `weekly_reports_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX weekly_reports_pkey ON public.weekly_reports USING btree (id)
```

- `weekly_reports_report_file_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX weekly_reports_report_file_id_key ON public.weekly_reports USING btree (report_file_id)
```

- `weekly_reports_site_id_week_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX weekly_reports_site_id_week_key ON public.weekly_reports USING btree (site_id, week)
```

- `weekly_reports_site_period_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX weekly_reports_site_period_idx ON public.weekly_reports USING btree (site_id, period_start, period_finish)
```

#### 트리거 (0개)

없음.

## 루틴 전체 서명과 실행 속성 (43개)

루틴 본문은 공개 범위에서 제외했다. `identity_arguments`는 오버로드 식별용 서명이며, `arguments`는 이름·기본 인수를 포함하는 카탈로그 표기다. 종류 `f`=함수, `a`=집계. volatility `i`=IMMUTABLE, `s`=STABLE, `v`=VOLATILE; parallel `s`=SAFE, `r`=RESTRICTED, `u`=UNSAFE다. `security_definer=false`는 호출자 권한 실행이다. 확장 소속 `—`는 확장 소속이 아닌 프로젝트 루틴이다.

### `collaboration.seed_site_disciplines()`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | — |
| `arguments` | — |
| `result` | `trigger` |
| `language` | `plpgsql` |
| `volatility` | `v` |
| `parallel` | `u` |
| `security_definer` | `false` |
| `extension` | — |
| `comment` | — |

### `public.alo_report_sections_valid(doc jsonb)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `doc jsonb` |
| `arguments` | `doc jsonb` |
| `result` | `boolean` |
| `language` | `plpgsql` |
| `volatility` | `i` |
| `parallel` | `u` |
| `security_definer` | `false` |
| `extension` | — |
| `comment` | — |

### `public.alo_task_event_scope()`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | — |
| `arguments` | — |
| `result` | `trigger` |
| `language` | `plpgsql` |
| `volatility` | `v` |
| `parallel` | `u` |
| `security_definer` | `false` |
| `extension` | — |
| `comment` | — |

### `public.array_to_vector(double precision[], integer, boolean)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `double precision[], integer, boolean` |
| `arguments` | `double precision[], integer, boolean` |
| `result` | `vector` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.array_to_vector(integer[], integer, boolean)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `integer[], integer, boolean` |
| `arguments` | `integer[], integer, boolean` |
| `result` | `vector` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.array_to_vector(numeric[], integer, boolean)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `numeric[], integer, boolean` |
| `arguments` | `numeric[], integer, boolean` |
| `result` | `vector` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.array_to_vector(real[], integer, boolean)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `real[], integer, boolean` |
| `arguments` | `real[], integer, boolean` |
| `result` | `vector` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.avg(vector)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `a` |
| `identity_arguments` | `vector` |
| `arguments` | `vector` |
| `result` | `vector` |
| `language` | `internal` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.cosine_distance(vector, vector)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `vector, vector` |
| `arguments` | `vector, vector` |
| `result` | `double precision` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.hnswhandler(internal)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `internal` |
| `arguments` | `internal` |
| `result` | `index_am_handler` |
| `language` | `c` |
| `volatility` | `v` |
| `parallel` | `u` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.inner_product(vector, vector)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `vector, vector` |
| `arguments` | `vector, vector` |
| `result` | `double precision` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.ivfflathandler(internal)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `internal` |
| `arguments` | `internal` |
| `result` | `index_am_handler` |
| `language` | `c` |
| `volatility` | `v` |
| `parallel` | `u` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.l1_distance(vector, vector)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `vector, vector` |
| `arguments` | `vector, vector` |
| `result` | `double precision` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.l2_distance(vector, vector)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `vector, vector` |
| `arguments` | `vector, vector` |
| `result` | `double precision` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.lock_schedule_tasks()`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | — |
| `arguments` | — |
| `result` | `trigger` |
| `language` | `plpgsql` |
| `volatility` | `v` |
| `parallel` | `u` |
| `security_definer` | `false` |
| `extension` | — |
| `comment` | — |

### `public.sum(vector)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `a` |
| `identity_arguments` | `vector` |
| `arguments` | `vector` |
| `result` | `vector` |
| `language` | `internal` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.validate_manual_plan_origin()`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | — |
| `arguments` | — |
| `result` | `trigger` |
| `language` | `plpgsql` |
| `volatility` | `v` |
| `parallel` | `u` |
| `security_definer` | `false` |
| `extension` | — |
| `comment` | — |

### `public.validate_schedule_task_links()`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | — |
| `arguments` | — |
| `result` | `trigger` |
| `language` | `plpgsql` |
| `volatility` | `v` |
| `parallel` | `u` |
| `security_definer` | `false` |
| `extension` | — |
| `comment` | — |

### `public.vector(vector, integer, boolean)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `vector, integer, boolean` |
| `arguments` | `vector, integer, boolean` |
| `result` | `vector` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.vector_accum(double precision[], vector)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `double precision[], vector` |
| `arguments` | `double precision[], vector` |
| `result` | `double precision[]` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.vector_add(vector, vector)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `vector, vector` |
| `arguments` | `vector, vector` |
| `result` | `vector` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.vector_avg(double precision[])`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `double precision[]` |
| `arguments` | `double precision[]` |
| `result` | `vector` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.vector_cmp(vector, vector)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `vector, vector` |
| `arguments` | `vector, vector` |
| `result` | `integer` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.vector_combine(double precision[], double precision[])`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `double precision[], double precision[]` |
| `arguments` | `double precision[], double precision[]` |
| `result` | `double precision[]` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.vector_dims(vector)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `vector` |
| `arguments` | `vector` |
| `result` | `integer` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.vector_eq(vector, vector)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `vector, vector` |
| `arguments` | `vector, vector` |
| `result` | `boolean` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.vector_ge(vector, vector)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `vector, vector` |
| `arguments` | `vector, vector` |
| `result` | `boolean` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.vector_gt(vector, vector)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `vector, vector` |
| `arguments` | `vector, vector` |
| `result` | `boolean` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.vector_in(cstring, oid, integer)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `cstring, oid, integer` |
| `arguments` | `cstring, oid, integer` |
| `result` | `vector` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.vector_l2_squared_distance(vector, vector)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `vector, vector` |
| `arguments` | `vector, vector` |
| `result` | `double precision` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.vector_le(vector, vector)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `vector, vector` |
| `arguments` | `vector, vector` |
| `result` | `boolean` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.vector_lt(vector, vector)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `vector, vector` |
| `arguments` | `vector, vector` |
| `result` | `boolean` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.vector_mul(vector, vector)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `vector, vector` |
| `arguments` | `vector, vector` |
| `result` | `vector` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.vector_ne(vector, vector)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `vector, vector` |
| `arguments` | `vector, vector` |
| `result` | `boolean` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.vector_negative_inner_product(vector, vector)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `vector, vector` |
| `arguments` | `vector, vector` |
| `result` | `double precision` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.vector_norm(vector)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `vector` |
| `arguments` | `vector` |
| `result` | `double precision` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.vector_out(vector)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `vector` |
| `arguments` | `vector` |
| `result` | `cstring` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.vector_recv(internal, oid, integer)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `internal, oid, integer` |
| `arguments` | `internal, oid, integer` |
| `result` | `vector` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.vector_send(vector)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `vector` |
| `arguments` | `vector` |
| `result` | `bytea` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.vector_spherical_distance(vector, vector)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `vector, vector` |
| `arguments` | `vector, vector` |
| `result` | `double precision` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.vector_sub(vector, vector)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `vector, vector` |
| `arguments` | `vector, vector` |
| `result` | `vector` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.vector_to_float4(vector, integer, boolean)`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `vector, integer, boolean` |
| `arguments` | `vector, integer, boolean` |
| `result` | `real[]` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

### `public.vector_typmod_in(cstring[])`

| 속성 | 카탈로그 값 |
| --- | --- |
| `kind` | `f` |
| `identity_arguments` | `cstring[]` |
| `arguments` | `cstring[]` |
| `result` | `integer` |
| `language` | `c` |
| `volatility` | `i` |
| `parallel` | `s` |
| `security_definer` | `false` |
| `extension` | `vector` |
| `comment` | — |

## 독립 타입 (1개)

테이블마다 자동 생성되는 복합 행 타입·배열 타입을 별도 설계 타입으로 중복 나열하지 않는다. 아래는 조회 범위에 포함된 독립 타입이다.

| 스키마·타입 | 종류 | 기반 타입 | NOT NULL | 기본식 | enum labels | 타입 제약 | DB 설명 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `public.vector` | `b` | — | false | — | — | — | — |

타입 종류 `b`는 기본 타입이다. 이번 조회에는 별도의 enum·domain 타입이 없다.

## 설치된 확장 (2개)

| 확장 | 버전 | 설치 스키마 |
| --- | --- | --- |
| `plpgsql` | `1.0` | `pg_catalog` |
| `vector` | `0.6.0` | `public` |

## 뷰·시퀀스·정책과 트리거 코드

이번 조회 범위에는 일반 뷰 0개, 구체화 뷰 0개, 외부 테이블 0개, 시퀀스 0개, RLS 정책 0개다. 따라서 해당 정의 목록도 비어 있다. 43개 테이블 모두 일반 영구 테이블이며 파티션·상속은 없다.

트리거 `enabled` 코드는 `O`=origin/local 실행, `D`=비활성, `R`=replica 실행, `A`=항상 실행이다. 이번 조회의 5개 트리거는 모두 `O`이며 해당 테이블에 원문 정의를 기록했다.

## 과거 ERD·SQL과의 관계

[기존 ERD와 업무 흐름](../erd-workflow/README.md), [11월 9일 한국어 상세 트리](../DB_한국어_상세_트리.md), 005 통합·020 신규 설치 SQL은 당시 구조와 검증 기록이다. 기존 ERD의 `schema.json`에는 005 당시 호환 뷰 12개가 포함되어 있다. 이 명세는 그 파일을 이름만 바꾼 것이 아니라 12월 11일 운영 카탈로그를 새로 읽어 작성했다. 최신 구조를 확인할 때는 본 문서와 같은 폴더의 `schema.json`을 기준으로 한다.

공개 저장소의 서버 소스·과거 설치 SQL과 운영 DB의 현재 구조가 모두 같은 버전이라는 가정은 하지 않는다. 새 빈 DB 설치, 복원, 기존 운영 DB 변경은 별도의 검증된 절차가 필요하다.
