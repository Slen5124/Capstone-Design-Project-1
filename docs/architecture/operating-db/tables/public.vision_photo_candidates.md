[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-public-vision_photo_candidates"></a>

### `public.vision_photo_candidates`

DB 설명: Idempotent per-photo daily inference queue and immutable selection/archive provenance.

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arw/postgres,alo_db_owner=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `daily_record_id` | `uuid` | false | — | — | — | — | — |
| 4 | `photo_file_id` | `uuid` | false | — | — | — | — | — |
| 5 | `mapping_id` | `uuid` | false | — | — | — | — | — |
| 6 | `model_version_id` | `uuid` | false | — | — | — | — | — |
| 7 | `captured_at` | `timestamp with time zone` | false | — | — | — | — | — |
| 8 | `capture_slot` | `timestamp with time zone` | false | — | — | — | — | — |
| 9 | `view_key` | `text` | false | — | — | — | — | — |
| 10 | `mapping_version` | `text` | false | — | — | — | — | — |
| 11 | `model_fingerprint` | `text` | false | — | — | — | — | — |
| 12 | `roi_fingerprint` | `text` | false | — | — | — | — | — |
| 13 | `quality_policy_version` | `text` | false | — | — | — | — | — |
| 14 | `source_sha256` | `text` | false | — | — | — | — | — |
| 15 | `request_id` | `uuid` | false | — | — | — | — | — |
| 16 | `request_digest` | `text` | false | — | — | — | — | — |
| 17 | `result_digest` | `text` | true | — | — | — | — | — |
| 18 | `input_fingerprint` | `text` | false | — | — | — | — | — |
| 19 | `status` | `text` | false | `'queued'::text` | — | — | — | — |
| 20 | `attempt_count` | `integer` | false | `0` | — | — | — | — |
| 21 | `next_attempt_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 22 | `claim_id` | `uuid` | true | — | — | — | — | — |
| 23 | `claim_owner` | `text` | true | — | — | — | — | — |
| 24 | `claim_expires_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 25 | `error_code` | `text` | true | — | — | — | — | — |
| 26 | `temp_key` | `text` | true | — | — | — | — | — |
| 27 | `archive_key` | `text` | true | — | — | — | — | — |
| 28 | `archive_expires_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 29 | `expired_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 30 | `manifest_sha256` | `text` | true | — | — | — | — | — |
| 31 | `result_file_id` | `uuid` | true | — | — | — | — | — |
| 32 | `quality_summary` | `jsonb` | true | — | — | — | — | — |
| 33 | `rank` | `integer` | true | — | — | — | — | — |
| 34 | `selection_reason` | `text` | true | — | — | — | — | — |
| 35 | `artifact_state` | `text` | false | `'none'::text` | — | — | — | — |
| 36 | `run_revision` | `integer` | false | `1` | — | — | — | — |
| 37 | `created_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |
| 38 | `finished_at` | `timestamp with time zone` | true | — | — | — | — | — |

#### 제약 (34개)

- `vision_photo_candidates_artifact_state_check`: 종류 `c`, 필드 `["artifact_state"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (artifact_state = ANY (ARRAY['none'::text, 'temp'::text, 'archiving'::text, 'archived'::text, 'selected'::text, 'expired'::text]))
```

- `vision_photo_candidates_attempt_count_check`: 종류 `c`, 필드 `["attempt_count"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (attempt_count >= 0)
```

- `vision_photo_candidates_check`: 종류 `c`, 필드 `["status", "claim_id", "claim_owner", "claim_expires_at"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK ((status = 'processing'::text) = (claim_id IS NOT NULL AND claim_owner IS NOT NULL AND claim_expires_at IS NOT NULL))
```

- `vision_photo_candidates_check1`: 종류 `c`, 필드 `["status", "manifest_sha256", "quality_summary", "result_file_id", "artifact_state"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status <> 'succeeded'::text OR manifest_sha256 IS NOT NULL AND quality_summary IS NOT NULL AND (result_file_id IS NOT NULL OR artifact_state = 'expired'::text))
```

- `vision_photo_candidates_check2`: 종류 `c`, 필드 `["artifact_state", "archive_key", "manifest_sha256", "archive_expires_at"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (artifact_state <> 'archived'::text OR archive_key IS NOT NULL AND manifest_sha256 IS NOT NULL AND archive_expires_at IS NOT NULL)
```

- `vision_photo_candidates_check3`: 종류 `c`, 필드 `["artifact_state", "archive_key", "manifest_sha256", "archive_expires_at"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (artifact_state <> 'selected'::text OR archive_key IS NOT NULL AND manifest_sha256 IS NOT NULL AND archive_expires_at IS NULL)
```

- `vision_photo_candidates_check4`: 종류 `c`, 필드 `["artifact_state", "archive_key", "manifest_sha256", "archive_expires_at", "expired_at", "result_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (artifact_state <> 'expired'::text OR archive_key IS NOT NULL AND manifest_sha256 IS NOT NULL AND archive_expires_at IS NOT NULL AND expired_at IS NOT NULL AND result_file_id IS NULL)
```

- `vision_photo_candidates_claim_owner_check`: 종류 `c`, 필드 `["claim_owner"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (claim_owner IS NULL OR length(claim_owner) <= 128)
```

- `vision_photo_candidates_error_code_check`: 종류 `c`, 필드 `["error_code"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (error_code IS NULL OR length(error_code) <= 128)
```

- `vision_photo_candidates_input_fingerprint_check`: 종류 `c`, 필드 `["input_fingerprint"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (input_fingerprint ~ '^[0-9a-f]{64}$'::text)
```

- `vision_photo_candidates_manifest_sha256_check`: 종류 `c`, 필드 `["manifest_sha256"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (manifest_sha256 IS NULL OR manifest_sha256 ~ '^[0-9a-f]{64}$'::text)
```

- `vision_photo_candidates_mapping_version_check`: 종류 `c`, 필드 `["mapping_version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (mapping_version ~ '^[A-Za-z0-9._-]{1,64}$'::text)
```

- `vision_photo_candidates_model_fingerprint_check`: 종류 `c`, 필드 `["model_fingerprint"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (model_fingerprint ~ '^[0-9a-f]{64}$'::text)
```

- `vision_photo_candidates_model_version_id_fkey`: 종류 `f`, 필드 `["model_version_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.model_versions` `["id"]`.

```sql
FOREIGN KEY (model_version_id) REFERENCES model_versions(id)
```

- `vision_photo_candidates_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `vision_photo_candidates_quality_policy_version_check`: 종류 `c`, 필드 `["quality_policy_version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(quality_policy_version)) >= 1 AND length(btrim(quality_policy_version)) <= 64)
```

- `vision_photo_candidates_quality_summary_check`: 종류 `c`, 필드 `["quality_summary"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (quality_summary IS NULL OR jsonb_typeof(quality_summary) = 'object'::text)
```

- `vision_photo_candidates_rank_check`: 종류 `c`, 필드 `["rank"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (rank IS NULL OR rank > 0)
```

- `vision_photo_candidates_request_digest_check`: 종류 `c`, 필드 `["request_digest"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (request_digest ~ '^[0-9a-f]{64}$'::text)
```

- `vision_photo_candidates_result_digest_check`: 종류 `c`, 필드 `["result_digest"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (result_digest IS NULL OR result_digest ~ '^[0-9a-f]{64}$'::text)
```

- `vision_photo_candidates_roi_fingerprint_check`: 종류 `c`, 필드 `["roi_fingerprint"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (roi_fingerprint ~ '^[0-9a-f]{64}$'::text)
```

- `vision_photo_candidates_run_revision_check`: 종류 `c`, 필드 `["run_revision"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (run_revision > 0)
```

- `vision_photo_candidates_selection_reason_check`: 종류 `c`, 필드 `["selection_reason"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (selection_reason IS NULL OR length(selection_reason) <= 256)
```

- `vision_photo_candidates_site_id_daily_record_id_fkey`: 종류 `f`, 필드 `["site_id", "daily_record_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.daily_records` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, daily_record_id) REFERENCES daily_records(site_id, id)
```

- `vision_photo_candidates_site_id_daily_record_id_id_key`: 종류 `u`, 필드 `["site_id", "daily_record_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, daily_record_id, id)
```

- `vision_photo_candidates_site_id_daily_record_id_input_finge_key`: 종류 `u`, 필드 `["site_id", "daily_record_id", "input_fingerprint", "run_revision"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, daily_record_id, input_fingerprint, run_revision)
```

- `vision_photo_candidates_site_id_id_key`: 종류 `u`, 필드 `["site_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, id)
```

- `vision_photo_candidates_site_id_mapping_id_fkey`: 종류 `f`, 필드 `["site_id", "mapping_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.vision_location_mappings` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, mapping_id) REFERENCES vision_location_mappings(site_id, id)
```

- `vision_photo_candidates_site_id_photo_file_id_fkey`: 종류 `f`, 필드 `["site_id", "photo_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, photo_file_id) REFERENCES files(site_id, id)
```

- `vision_photo_candidates_site_id_request_id_key`: 종류 `u`, 필드 `["site_id", "request_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, request_id)
```

- `vision_photo_candidates_site_id_result_file_id_fkey`: 종류 `f`, 필드 `["site_id", "result_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, result_file_id) REFERENCES files(site_id, id)
```

- `vision_photo_candidates_source_sha256_check`: 종류 `c`, 필드 `["source_sha256"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (source_sha256 ~ '^[0-9a-f]{64}$'::text)
```

- `vision_photo_candidates_status_check`: 종류 `c`, 필드 `["status"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status = ANY (ARRAY['queued'::text, 'processing'::text, 'succeeded'::text, 'failed'::text, 'late'::text]))
```

- `vision_photo_candidates_view_key_check`: 종류 `c`, 필드 `["view_key"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(view_key)) >= 1 AND length(btrim(view_key)) <= 128)
```

#### 인덱스 (8개)

- `vision_photo_candidates_claim_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=`(status = ANY (ARRAY['queued'::text, 'failed'::text]))`.

```sql
CREATE INDEX vision_photo_candidates_claim_idx ON public.vision_photo_candidates USING btree (status, next_attempt_at, created_at) WHERE (status = ANY (ARRAY['queued'::text, 'failed'::text]))
```

- `vision_photo_candidates_daily_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX vision_photo_candidates_daily_idx ON public.vision_photo_candidates USING btree (site_id, daily_record_id, captured_at, id)
```

- `vision_photo_candidates_lease_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=`(status = 'processing'::text)`.

```sql
CREATE INDEX vision_photo_candidates_lease_idx ON public.vision_photo_candidates USING btree (claim_expires_at) WHERE (status = 'processing'::text)
```

- `vision_photo_candidates_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX vision_photo_candidates_pkey ON public.vision_photo_candidates USING btree (id)
```

- `vision_photo_candidates_site_id_daily_record_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX vision_photo_candidates_site_id_daily_record_id_id_key ON public.vision_photo_candidates USING btree (site_id, daily_record_id, id)
```

- `vision_photo_candidates_site_id_daily_record_id_input_finge_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX vision_photo_candidates_site_id_daily_record_id_input_finge_key ON public.vision_photo_candidates USING btree (site_id, daily_record_id, input_fingerprint, run_revision)
```

- `vision_photo_candidates_site_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX vision_photo_candidates_site_id_id_key ON public.vision_photo_candidates USING btree (site_id, id)
```

- `vision_photo_candidates_site_id_request_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX vision_photo_candidates_site_id_request_id_key ON public.vision_photo_candidates USING btree (site_id, request_id)
```

#### 트리거 (0개)

없음.
