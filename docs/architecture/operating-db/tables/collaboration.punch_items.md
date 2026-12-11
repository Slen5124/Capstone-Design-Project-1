[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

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
