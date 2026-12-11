[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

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
