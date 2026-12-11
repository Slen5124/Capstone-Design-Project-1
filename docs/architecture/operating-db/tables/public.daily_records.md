[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-public-daily_records"></a>

### `public.daily_records`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{alo_app=arwdDxt/alo_app,alo_db_owner=arwd/alo_app}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `location_id` | `uuid` | false | — | — | — | — | — |
| 4 | `observation_date` | `date` | false | — | — | — | — | — |
| 5 | `captured_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 6 | `photo_file_id` | `uuid` | true | — | — | — | — | — |
| 7 | `model_version_id` | `uuid` | true | — | — | — | — | — |
| 8 | `result_file_id` | `uuid` | true | — | — | — | — | — |
| 9 | `changes_file_id` | `uuid` | true | — | — | — | — | — |
| 10 | `report_file_id` | `uuid` | true | — | — | — | — | — |
| 11 | `previous_record_id` | `uuid` | true | — | — | — | — | — |
| 12 | `schedule_id` | `uuid` | true | — | — | — | — | — |
| 13 | `comparison_rule_version` | `text` | true | — | — | — | — | — |
| 14 | `status` | `text` | false | `'pending'::text` | — | — | — | — |
| 15 | `description` | `text` | true | — | — | — | — | — |
| 16 | `error_message` | `text` | true | — | — | — | — | — |
| 17 | `created_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |
| 18 | `updated_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |
| 19 | `selection_state` | `text` | false | `'legacy'::text` | — | — | — | legacy rows preserve their prior workflow; new rows collect until one candidate is finalized or held. |
| 20 | `selection_version` | `integer` | false | `0` | — | — | — | — |
| 21 | `selected_candidate_id` | `uuid` | true | — | — | — | — | — |
| 22 | `selection_file_id` | `uuid` | true | — | — | — | — | — |
| 23 | `selection_policy_version` | `text` | true | — | — | — | — | — |
| 24 | `finalize_request_id` | `uuid` | true | — | — | — | — | — |
| 25 | `selection_digest` | `text` | true | — | — | — | — | — |
| 26 | `finalized_at` | `timestamp with time zone` | true | — | — | — | — | — |

#### 제약 (24개)

- `daily_records_changes_file_id_fkey`: 종류 `f`, 필드 `["changes_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (changes_file_id) REFERENCES files(id)
```

- `daily_records_check`: 종류 `c`, 필드 `["previous_record_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (previous_record_id IS NULL OR previous_record_id <> id)
```

- `daily_records_check2`: 종류 `c`, 필드 `["changes_file_id", "previous_record_id", "comparison_rule_version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (changes_file_id IS NULL OR previous_record_id IS NOT NULL AND comparison_rule_version IS NOT NULL)
```

- `daily_records_completed_requires_analysis`: 종류 `c`, 필드 `["status", "selection_state", "selection_file_id", "finalize_request_id", "selection_digest", "finalized_at", "selection_version", "model_version_id", "result_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status <> 'completed'::text OR (selection_state = ANY (ARRAY['finalized'::text, 'held'::text])) AND selection_file_id IS NOT NULL AND finalize_request_id IS NOT NULL AND selection_digest IS NOT NULL AND finalized_at IS NOT NULL AND selection_version > 0 OR model_version_id IS NOT NULL AND result_file_id IS NOT NULL)
```

- `daily_records_finalized_selection_complete`: 종류 `c`, 필드 `["selection_state", "selected_candidate_id", "selection_file_id", "finalized_at", "selection_version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (selection_state <> 'finalized'::text OR selected_candidate_id IS NOT NULL AND selection_file_id IS NOT NULL AND finalized_at IS NOT NULL AND selection_version > 0)
```

- `daily_records_held_selection_complete`: 종류 `c`, 필드 `["selection_state", "selection_file_id", "finalize_request_id", "selection_digest", "finalized_at", "selection_version", "selected_candidate_id", "result_file_id", "model_version_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (selection_state <> 'held'::text OR selection_file_id IS NOT NULL AND finalize_request_id IS NOT NULL AND selection_digest IS NOT NULL AND finalized_at IS NOT NULL AND selection_version > 0 AND (selected_candidate_id IS NOT NULL OR result_file_id IS NULL AND model_version_id IS NULL))
```

- `daily_records_location_id_id_key`: 종류 `u`, 필드 `["location_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (location_id, id)
```

- `daily_records_location_id_observation_date_key`: 종류 `u`, 필드 `["location_id", "observation_date"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (location_id, observation_date)
```

- `daily_records_location_id_previous_record_id_fkey`: 종류 `f`, 필드 `["location_id", "previous_record_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.daily_records` `["location_id", "id"]`.

```sql
FOREIGN KEY (location_id, previous_record_id) REFERENCES daily_records(location_id, id)
```

- `daily_records_model_version_id_fkey`: 종류 `f`, 필드 `["model_version_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.model_versions` `["id"]`.

```sql
FOREIGN KEY (model_version_id) REFERENCES model_versions(id)
```

- `daily_records_photo_file_id_fkey`: 종류 `f`, 필드 `["photo_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (photo_file_id) REFERENCES files(id)
```

- `daily_records_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `daily_records_report_file_id_fkey`: 종류 `f`, 필드 `["report_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (report_file_id) REFERENCES files(id)
```

- `daily_records_result_file_id_fkey`: 종류 `f`, 필드 `["result_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (result_file_id) REFERENCES files(id)
```

- `daily_records_selected_candidate_fk`: 종류 `f`, 필드 `["site_id", "id", "selected_candidate_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.vision_photo_candidates` `["site_id", "daily_record_id", "id"]`.

```sql
FOREIGN KEY (site_id, id, selected_candidate_id) REFERENCES vision_photo_candidates(site_id, daily_record_id, id)
```

- `daily_records_selection_digest_check`: 종류 `c`, 필드 `["selection_digest"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (selection_digest IS NULL OR selection_digest ~ '^[0-9a-f]{64}$'::text)
```

- `daily_records_selection_file_fk`: 종류 `f`, 필드 `["site_id", "selection_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, selection_file_id) REFERENCES files(site_id, id)
```

- `daily_records_selection_state_check`: 종류 `c`, 필드 `["selection_state"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (selection_state = ANY (ARRAY['legacy'::text, 'collecting'::text, 'finalizing'::text, 'finalized'::text, 'held'::text]))
```

- `daily_records_selection_version_check`: 종류 `c`, 필드 `["selection_version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (selection_version >= 0)
```

- `daily_records_site_id_id_key`: 종류 `u`, 필드 `["site_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, id)
```

- `daily_records_site_id_location_id_fkey`: 종류 `f`, 필드 `["site_id", "location_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.locations` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, location_id) REFERENCES locations(site_id, id)
```

- `daily_records_site_id_schedule_id_fkey`: 종류 `f`, 필드 `["site_id", "schedule_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.schedules` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, schedule_id) REFERENCES schedules(site_id, id)
```

- `daily_records_status_check`: 종류 `c`, 필드 `["status"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status = ANY (ARRAY['pending'::text, 'processing'::text, 'completed'::text, 'failed'::text]))
```

- `daily_records_vision_representative_consistency`: 종류 `c`, 필드 `["selection_state", "selected_candidate_id", "photo_file_id", "captured_at", "result_file_id", "model_version_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK ((selection_state <> ALL (ARRAY['finalized'::text, 'held'::text])) OR selection_state = 'held'::text AND selected_candidate_id IS NULL AND photo_file_id IS NULL AND captured_at IS NULL AND result_file_id IS NULL AND model_version_id IS NULL OR selection_state = 'held'::text AND selected_candidate_id IS NOT NULL AND photo_file_id IS NOT NULL AND captured_at IS NOT NULL AND result_file_id IS NULL AND model_version_id IS NULL OR selection_state = 'finalized'::text AND selected_candidate_id IS NOT NULL AND photo_file_id IS NOT NULL AND captured_at IS NOT NULL AND result_file_id IS NOT NULL AND model_version_id IS NOT NULL)
```

#### 인덱스 (8개)

- `daily_records_location_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX daily_records_location_id_id_key ON public.daily_records USING btree (location_id, id)
```

- `daily_records_location_id_observation_date_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX daily_records_location_id_observation_date_key ON public.daily_records USING btree (location_id, observation_date)
```

- `daily_records_model_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX daily_records_model_idx ON public.daily_records USING btree (model_version_id)
```

- `daily_records_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX daily_records_pkey ON public.daily_records USING btree (id)
```

- `daily_records_previous_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX daily_records_previous_idx ON public.daily_records USING btree (previous_record_id)
```

- `daily_records_site_date_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX daily_records_site_date_idx ON public.daily_records USING btree (site_id, observation_date DESC)
```

- `daily_records_site_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX daily_records_site_id_id_key ON public.daily_records USING btree (site_id, id)
```

- `daily_records_status_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=`(status <> 'completed'::text)`.

```sql
CREATE INDEX daily_records_status_idx ON public.daily_records USING btree (status) WHERE (status <> 'completed'::text)
```

#### 트리거 (0개)

없음.
