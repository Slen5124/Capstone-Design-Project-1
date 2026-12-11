[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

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
