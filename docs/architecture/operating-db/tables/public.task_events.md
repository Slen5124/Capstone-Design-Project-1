[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-public-task_events"></a>

### `public.task_events`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arwd/postgres,alo_db_owner=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `schedule_id` | `uuid` | true | — | — | — | — | — |
| 4 | `task_id` | `uuid` | true | — | — | — | — | — |
| 5 | `actor_id` | `uuid` | true | — | — | — | — | — |
| 6 | `event_type` | `text` | false | — | — | — | — | — |
| 7 | `occurred_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |
| 8 | `request_id` | `uuid` | true | — | — | — | — | — |
| 9 | `target_event_id` | `uuid` | true | — | — | — | — | — |
| 10 | `observation_id` | `uuid` | true | — | — | — | — | — |
| 11 | `body` | `text` | true | — | — | — | — | — |
| 12 | `details` | `jsonb` | false | `'{}'::jsonb` | — | — | — | Event-specific metadata and system execution state. Access uses canonical tables, without compatibility views. |

#### 제약 (18개)

- `task_events_actor_id_fkey`: 종류 `f`, 필드 `["actor_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (actor_id) REFERENCES users(id)
```

- `task_events_check`: 종류 `c`, 필드 `["event_type", "schedule_id", "task_id", "actor_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (event_type = 'workflow_state'::text OR schedule_id IS NOT NULL AND task_id IS NOT NULL AND actor_id IS NOT NULL)
```

- `task_events_check1`: 종류 `c`, 필드 `["request_id", "schedule_id", "task_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (request_id IS NULL OR schedule_id IS NOT NULL AND task_id IS NOT NULL)
```

- `task_events_check2`: 종류 `c`, 필드 `["observation_id", "schedule_id", "task_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (observation_id IS NULL OR schedule_id IS NOT NULL AND task_id IS NOT NULL)
```

- `task_events_check3`: 종류 `c`, 필드 `["event_type", "request_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK ((event_type <> ALL (ARRAY['message'::text, 'request_accept'::text, 'request_reject'::text, 'schedule_apply'::text, 'work_apply'::text])) OR request_id IS NOT NULL)
```

- `task_events_check4`: 종류 `c`, 필드 `["event_type", "target_event_id", "observation_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK ((event_type <> ALL (ARRAY['review_accept'::text, 'review_reject'::text, 'completion_confirm'::text])) OR ((target_event_id IS NOT NULL)::integer + (observation_id IS NOT NULL)::integer) = 1)
```

- `task_events_check5`: 종류 `c`, 필드 `["target_event_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (target_event_id IS NULL OR target_event_id <> id)
```

- `task_events_check6`: 종류 `c`, 필드 `["event_type", "body"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK ((event_type <> ALL (ARRAY['review_reject'::text, 'request_reject'::text])) OR btrim(COALESCE(body, ''::text)) <> ''::text)
```

- `task_events_details_check`: 종류 `c`, 필드 `["details"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (jsonb_typeof(details) = 'object'::text)
```

- `task_events_event_type_check`: 종류 `c`, 필드 `["event_type"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (event_type = ANY (ARRAY['submission'::text, 'resubmission'::text, 'review_accept'::text, 'review_reject'::text, 'completion_confirm'::text, 'message'::text, 'request_accept'::text, 'request_reject'::text, 'schedule_apply'::text, 'work_apply'::text, 'classification_change'::text, 'workflow_state'::text]))
```

- `task_events_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `task_events_schedule_id_task_id_fkey`: 종류 `f`, 필드 `["schedule_id", "task_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.schedule_tasks` `["schedule_id", "id"]`.

```sql
FOREIGN KEY (schedule_id, task_id) REFERENCES schedule_tasks(schedule_id, id)
```

- `task_events_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id)
```

- `task_events_site_id_id_key`: 종류 `u`, 필드 `["site_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, id)
```

- `task_events_site_id_schedule_id_fkey`: 종류 `f`, 필드 `["site_id", "schedule_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.schedules` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, schedule_id) REFERENCES schedules(site_id, id)
```

- `task_events_site_id_schedule_id_task_id_observation_id_fkey`: 종류 `f`, 필드 `["site_id", "schedule_id", "task_id", "observation_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.task_observations` `["site_id", "schedule_id", "task_id", "id"]`.

```sql
FOREIGN KEY (site_id, schedule_id, task_id, observation_id) REFERENCES task_observations(site_id, schedule_id, task_id, id)
```

- `task_events_site_id_schedule_id_task_id_request_id_fkey`: 종류 `f`, 필드 `["site_id", "schedule_id", "task_id", "request_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.change_requests` `["site_id", "schedule_id", "task_id", "id"]`.

```sql
FOREIGN KEY (site_id, schedule_id, task_id, request_id) REFERENCES change_requests(site_id, schedule_id, task_id, id)
```

- `task_events_site_id_target_event_id_fkey`: 종류 `f`, 필드 `["site_id", "target_event_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.task_events` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, target_event_id) REFERENCES task_events(site_id, id)
```

#### 인덱스 (11개)

- `task_events_gantt_revision_lookup`: unique=`false`, primary=`false`, valid=`true`, 조건식=`((event_type = 'workflow_state'::text) AND ((details ->> 'kind'::text) = ANY (ARRAY['gantt_revision_proposal'::text, 'gantt_revision_applied'::text])))`.

```sql
CREATE INDEX task_events_gantt_revision_lookup ON public.task_events USING btree (site_id, schedule_id, occurred_at, id) WHERE ((event_type = 'workflow_state'::text) AND ((details ->> 'kind'::text) = ANY (ARRAY['gantt_revision_proposal'::text, 'gantt_revision_applied'::text])))
```

- `task_events_observation_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=`(observation_id IS NOT NULL)`.

```sql
CREATE INDEX task_events_observation_idx ON public.task_events USING btree (observation_id) WHERE (observation_id IS NOT NULL)
```

- `task_events_one_request_application`: unique=`true`, primary=`false`, valid=`true`, 조건식=`(event_type = ANY (ARRAY['schedule_apply'::text, 'work_apply'::text]))`.

```sql
CREATE UNIQUE INDEX task_events_one_request_application ON public.task_events USING btree (request_id) WHERE (event_type = ANY (ARRAY['schedule_apply'::text, 'work_apply'::text]))
```

- `task_events_one_request_decision`: unique=`true`, primary=`false`, valid=`true`, 조건식=`(event_type = ANY (ARRAY['request_accept'::text, 'request_reject'::text]))`.

```sql
CREATE UNIQUE INDEX task_events_one_request_decision ON public.task_events USING btree (request_id) WHERE (event_type = ANY (ARRAY['request_accept'::text, 'request_reject'::text]))
```

- `task_events_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX task_events_pkey ON public.task_events USING btree (id)
```

- `task_events_request_time_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=`(request_id IS NOT NULL)`.

```sql
CREATE INDEX task_events_request_time_idx ON public.task_events USING btree (request_id, occurred_at, id) WHERE (request_id IS NOT NULL)
```

- `task_events_review_target_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=`(target_event_id IS NOT NULL)`.

```sql
CREATE INDEX task_events_review_target_idx ON public.task_events USING btree (target_event_id) WHERE (target_event_id IS NOT NULL)
```

- `task_events_site_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX task_events_site_id_id_key ON public.task_events USING btree (site_id, id)
```

- `task_events_task_time_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX task_events_task_time_idx ON public.task_events USING btree (site_id, task_id, occurred_at DESC, id)
```

- `task_events_workflow_delivery_revision`: unique=`true`, primary=`false`, valid=`true`, 조건식=`((event_type = 'workflow_state'::text) AND ((details ->> 'relation'::text) = 'workflow_vision_deliveries'::text))`.

```sql
CREATE UNIQUE INDEX task_events_workflow_delivery_revision ON public.task_events USING btree ((((details -> 'row'::text) ->> 'cycle_key'::text)), ((((details -> 'row'::text) ->> 'revision'::text))::integer)) WHERE ((event_type = 'workflow_state'::text) AND ((details ->> 'relation'::text) = 'workflow_vision_deliveries'::text))
```

- `task_events_workflow_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=`(event_type = 'workflow_state'::text)`.

```sql
CREATE UNIQUE INDEX task_events_workflow_key ON public.task_events USING btree (((details ->> 'relation'::text)), ((details ->> 'key'::text))) WHERE (event_type = 'workflow_state'::text)
```

#### 트리거 (1개)

- `task_event_scope`: enabled=`O`, 함수=`public.alo_task_event_scope`.

```sql
CREATE TRIGGER task_event_scope BEFORE INSERT OR UPDATE ON task_events FOR EACH ROW EXECUTE FUNCTION alo_task_event_scope()
```
