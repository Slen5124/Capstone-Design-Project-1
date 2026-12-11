[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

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
