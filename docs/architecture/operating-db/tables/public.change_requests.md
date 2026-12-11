[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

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
