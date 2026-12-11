[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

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
