[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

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
