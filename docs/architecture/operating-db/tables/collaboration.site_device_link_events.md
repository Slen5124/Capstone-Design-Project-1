[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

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
