[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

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
