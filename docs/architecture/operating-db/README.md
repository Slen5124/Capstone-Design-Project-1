# 최신 운영 DB 전체 명세

2026년 12월 11일 운영 PostgreSQL의 시스템 카탈로그를 읽기 전용으로 조회한 **애플리케이션 구조 메타데이터 전체 명세**다. 조회 범위는 시스템 스키마를 제외한 `public`, `collaboration`, `copilot_search` 3개 스키마이며, **저장 테이블 43개·필드 451개**를 포함한다. 전체 명세는 이 목차와 아래에 연결된 43개 테이블 상세 문서로 구성한다. 테이블별 문서에는 모든 필드·제약·인덱스·트리거를 기록했으며, 같은 구조 전체를 [기계 판독용 schema.json](schema.json)으로 제공한다.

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
| [`collaboration.discipline_settings_changes`](tables/collaboration.discipline_settings_changes.md) | 8 | 3 | 1 | 0 |
| [`collaboration.membership_changes`](tables/collaboration.membership_changes.md) | 9 | 5 | 1 | 0 |
| [`collaboration.membership_discipline_changes`](tables/collaboration.membership_discipline_changes.md) | 8 | 4 | 1 | 0 |
| [`collaboration.membership_disciplines`](tables/collaboration.membership_disciplines.md) | 3 | 4 | 1 | 0 |
| [`collaboration.punch_event_files`](tables/collaboration.punch_event_files.md) | 4 | 5 | 3 | 0 |
| [`collaboration.punch_events`](tables/collaboration.punch_events.md) | 13 | 12 | 5 | 0 |
| [`collaboration.punch_items`](tables/collaboration.punch_items.md) | 19 | 18 | 4 | 0 |
| [`collaboration.site_chat_attachments`](tables/collaboration.site_chat_attachments.md) | 4 | 5 | 3 | 0 |
| [`collaboration.site_chat_messages`](tables/collaboration.site_chat_messages.md) | 12 | 11 | 5 | 0 |
| [`collaboration.site_chat_reads`](tables/collaboration.site_chat_reads.md) | 4 | 3 | 1 | 0 |
| [`collaboration.site_chat_recipients`](tables/collaboration.site_chat_recipients.md) | 4 | 3 | 2 | 0 |
| [`collaboration.site_device_link_events`](tables/collaboration.site_device_link_events.md) | 9 | 7 | 2 | 0 |
| [`collaboration.site_device_links`](tables/collaboration.site_device_links.md) | 9 | 9 | 5 | 0 |
| [`collaboration.site_disciplines`](tables/collaboration.site_disciplines.md) | 4 | 4 | 1 | 0 |
| [`copilot_search.turn_embeddings`](tables/copilot_search.turn_embeddings.md) | 7 | 1 | 1 | 0 |
| [`copilot_search.turn_lexical`](tables/copilot_search.turn_lexical.md) | 15 | 2 | 2 | 0 |
| [`public.agent_reports`](tables/public.agent_reports.md) | 12 | 11 | 2 | 0 |
| [`public.change_requests`](tables/public.change_requests.md) | 14 | 13 | 3 | 0 |
| [`public.daily_records`](tables/public.daily_records.md) | 26 | 24 | 8 | 0 |
| [`public.files`](tables/public.files.md) | 10 | 12 | 3 | 0 |
| [`public.gt_datasets`](tables/public.gt_datasets.md) | 10 | 8 | 2 | 0 |
| [`public.locations`](tables/public.locations.md) | 9 | 6 | 3 | 0 |
| [`public.model_versions`](tables/public.model_versions.md) | 14 | 10 | 3 | 0 |
| [`public.organizations`](tables/public.organizations.md) | 3 | 2 | 1 | 0 |
| [`public.portal_access_tokens`](tables/public.portal_access_tokens.md) | 4 | 2 | 2 | 0 |
| [`public.portal_accounts`](tables/public.portal_accounts.md) | 21 | 12 | 4 | 0 |
| [`public.question_archives`](tables/public.question_archives.md) | 7 | 5 | 3 | 0 |
| [`public.schedule_sources`](tables/public.schedule_sources.md) | 5 | 6 | 4 | 0 |
| [`public.schedule_task_locations`](tables/public.schedule_task_locations.md) | 4 | 4 | 2 | 0 |
| [`public.schedule_tasks`](tables/public.schedule_tasks.md) | 21 | 25 | 8 | 3 |
| [`public.schedules`](tables/public.schedules.md) | 7 | 6 | 3 | 0 |
| [`public.site_deletions`](tables/public.site_deletions.md) | 8 | 7 | 3 | 0 |
| [`public.site_lifecycle_requests`](tables/public.site_lifecycle_requests.md) | 15 | 16 | 4 | 0 |
| [`public.site_memberships`](tables/public.site_memberships.md) | 5 | 5 | 2 | 0 |
| [`public.site_purge_jobs`](tables/public.site_purge_jobs.md) | 6 | 5 | 2 | 0 |
| [`public.sites`](tables/public.sites.md) | 13 | 8 | 3 | 1 |
| [`public.task_event_files`](tables/public.task_event_files.md) | 4 | 4 | 1 | 0 |
| [`public.task_events`](tables/public.task_events.md) | 12 | 18 | 11 | 1 |
| [`public.task_observations`](tables/public.task_observations.md) | 13 | 14 | 3 | 0 |
| [`public.users`](tables/public.users.md) | 5 | 5 | 2 | 0 |
| [`public.vision_location_mappings`](tables/public.vision_location_mappings.md) | 23 | 20 | 4 | 0 |
| [`public.vision_photo_candidates`](tables/public.vision_photo_candidates.md) | 38 | 34 | 8 | 0 |
| [`public.weekly_reports`](tables/public.weekly_reports.md) | 10 | 11 | 5 | 0 |

## 테이블 상세 명세 읽는 법

필드의 `NULL 허용=false`는 NOT NULL이다. `—`는 해당 메타데이터가 미설정 또는 빈 값이라는 뜻이다. 기본식의 `—`는 기본값 없음이며 SQL 리터럴 `NULL`과 구분한다. identity·generated는 카탈로그 원문 코드로 표시한다(빈 값=설정 없음, identity `a`=ALWAYS·`d`=BY DEFAULT, generated `s`=저장 생성열). 이번 조회에는 identity·generated 설정이 없다. 설명은 DB에 등록된 코멘트 원문이며, 별도 추정 설명을 추가하지 않았다.

제약 종류는 `p`=기본키, `u`=고유, `f`=외래 키, `c`=CHECK, `t`=제약 트리거, `x`=배제다. 이번 조회의 389개 제약은 기본키 43개·고유 52개·외래 키 119개·CHECK 174개·제약 트리거 1개다. SQL 정의의 비한정 참조명은 카탈로그 원문이며, 외래 키의 참조 스키마·필드는 별도로 함께 표시한다. 인덱스는 제약을 지원하는 기본키·고유 인덱스까지 포함하므로 제약 수량과 합산하지 않는다.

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
