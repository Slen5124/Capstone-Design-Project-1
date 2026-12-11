[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-public-vision_location_mappings"></a>

### `public.vision_location_mappings`

DB 설명: Server-approved location/view/ROI/target mapping. No store mapping is seeded by migration.

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=r/postgres,alo_db_owner=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `location_id` | `uuid` | false | — | — | — | — | — |
| 4 | `schedule_id` | `uuid` | false | — | — | — | — | — |
| 5 | `view_key` | `text` | false | — | — | — | — | — |
| 6 | `mapping_version` | `text` | false | — | — | — | — | — |
| 7 | `model_key` | `text` | false | — | — | — | — | — |
| 8 | `model_version_id` | `uuid` | false | — | — | — | — | — |
| 9 | `model_fingerprint` | `text` | false | — | — | — | — | — |
| 10 | `roi_fingerprint` | `text` | false | — | — | — | — | — |
| 11 | `quality_policy_version` | `text` | false | — | — | — | — | — |
| 12 | `target_map` | `jsonb` | false | — | — | — | — | — |
| 13 | `status` | `text` | false | `'draft'::text` | — | — | — | — |
| 14 | `approved_by` | `uuid` | true | — | — | — | — | — |
| 15 | `approved_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 16 | `created_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |
| 17 | `auto_finalize_enabled` | `boolean` | false | `false` | — | — | — | Only true after independent, site-specific accuracy validation. False by default. |
| 18 | `auto_finalize_config_digest` | `text` | true | — | — | — | — | SHA-256 of the exact mapping/model/ROI/policy/target configuration approved by the reviewer. |
| 19 | `auto_finalize_validation_sha256` | `text` | true | — | — | — | — | SHA-256 of the private, site-specific validation evidence used for approval. |
| 20 | `auto_finalize_approved_by` | `uuid` | true | — | — | — | — | — |
| 21 | `auto_finalize_approved_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 22 | `approval_mode` | `text` | false | `'manual_validation'::text` | — | — | — | — |
| 23 | `policy_authorization` | `jsonb` | true | — | — | — | — | User-authorized automatic operating policy, bound to exact config. Not field accuracy validation. |

#### 제약 (20개)

- `vision_location_mapping_approval_provenance`: 종류 `c`, 필드 `["status", "approved_at", "approval_mode", "approved_by", "policy_authorization"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status <> 'approved'::text OR approved_at IS NOT NULL AND (approval_mode = 'manual_validation'::text AND approved_by IS NOT NULL OR approval_mode = 'quality_auto'::text AND policy_authorization IS NOT NULL))
```

- `vision_location_mappings_approval_mode_check`: 종류 `c`, 필드 `["approval_mode"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (approval_mode = ANY (ARRAY['manual_validation'::text, 'quality_auto'::text]))
```

- `vision_location_mappings_approved_by_fkey`: 종류 `f`, 필드 `["approved_by"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (approved_by) REFERENCES users(id)
```

- `vision_location_mappings_auto_finalize_approved_by_fkey`: 종류 `f`, 필드 `["auto_finalize_approved_by"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (auto_finalize_approved_by) REFERENCES users(id)
```

- `vision_location_mappings_mapping_version_check`: 종류 `c`, 필드 `["mapping_version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (mapping_version ~ '^[A-Za-z0-9._-]{1,64}$'::text)
```

- `vision_location_mappings_model_fingerprint_check`: 종류 `c`, 필드 `["model_fingerprint"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (model_fingerprint ~ '^[0-9a-f]{64}$'::text)
```

- `vision_location_mappings_model_key_check`: 종류 `c`, 필드 `["model_key"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(model_key)) >= 1 AND length(btrim(model_key)) <= 128)
```

- `vision_location_mappings_model_version_id_fkey`: 종류 `f`, 필드 `["model_version_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.model_versions` `["id"]`.

```sql
FOREIGN KEY (model_version_id) REFERENCES model_versions(id)
```

- `vision_location_mappings_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `vision_location_mappings_quality_policy_version_check`: 종류 `c`, 필드 `["quality_policy_version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(quality_policy_version)) >= 1 AND length(btrim(quality_policy_version)) <= 64)
```

- `vision_location_mappings_roi_fingerprint_check`: 종류 `c`, 필드 `["roi_fingerprint"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (roi_fingerprint ~ '^[0-9a-f]{64}$'::text)
```

- `vision_location_mappings_site_id_id_key`: 종류 `u`, 필드 `["site_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, id)
```

- `vision_location_mappings_site_id_location_id_fkey`: 종류 `f`, 필드 `["site_id", "location_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.locations` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, location_id) REFERENCES locations(site_id, id)
```

- `vision_location_mappings_site_id_location_id_schedule_id_vi_key`: 종류 `u`, 필드 `["site_id", "location_id", "schedule_id", "view_key", "mapping_version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, location_id, schedule_id, view_key, mapping_version)
```

- `vision_location_mappings_site_id_schedule_id_fkey`: 종류 `f`, 필드 `["site_id", "schedule_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.schedules` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, schedule_id) REFERENCES schedules(site_id, id)
```

- `vision_location_mappings_status_check`: 종류 `c`, 필드 `["status"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status = ANY (ARRAY['draft'::text, 'approved'::text, 'retired'::text]))
```

- `vision_location_mappings_target_map_check`: 종류 `c`, 필드 `["target_map"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (jsonb_typeof(target_map) = 'array'::text AND jsonb_array_length(target_map) > 0)
```

- `vision_location_mappings_view_key_check`: 종류 `c`, 필드 `["view_key"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(view_key)) >= 1 AND length(btrim(view_key)) <= 128)
```

- `vision_mapping_auto_finalize_evidence_check`: 종류 `c`, 필드 `["auto_finalize_enabled", "auto_finalize_config_digest", "auto_finalize_validation_sha256", "auto_finalize_approved_by", "auto_finalize_approved_at", "status"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (NOT auto_finalize_enabled AND auto_finalize_config_digest IS NULL AND auto_finalize_validation_sha256 IS NULL AND auto_finalize_approved_by IS NULL AND auto_finalize_approved_at IS NULL OR auto_finalize_enabled AND status = 'approved'::text AND auto_finalize_config_digest IS NOT NULL AND auto_finalize_config_digest ~ '^[0-9a-f]{64}$'::text AND auto_finalize_validation_sha256 IS NOT NULL AND auto_finalize_validation_sha256 ~ '^[0-9a-f]{64}$'::text AND auto_finalize_approved_by IS NOT NULL AND auto_finalize_approved_at IS NOT NULL)
```

- `vision_quality_auto_policy_check`: 종류 `c`, 필드 `["approval_mode", "policy_authorization", "status", "auto_finalize_enabled"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (COALESCE(approval_mode = 'manual_validation'::text AND policy_authorization IS NULL OR approval_mode = 'quality_auto'::text AND status = 'approved'::text AND NOT auto_finalize_enabled AND policy_authorization IS NOT NULL AND jsonb_typeof(policy_authorization) = 'object'::text AND policy_authorization ?& ARRAY['policy_id'::text, 'source'::text, 'authorized_at'::text, 'authorization_sha256'::text, 'config_digest'::text] AND (policy_authorization ->> 'policy_id'::text) = 'quality-auto-v1'::text AND (policy_authorization ->> 'source'::text) = 'conversation_user'::text AND (policy_authorization ->> 'authorization_sha256'::text) ~ '^[0-9a-f]{64}$'::text AND (policy_authorization ->> 'config_digest'::text) ~ '^[0-9a-f]{64}$'::text AND jsonb_typeof(policy_authorization -> 'authorized_at'::text) = 'string'::text, false))
```

#### 인덱스 (4개)

- `vision_location_mappings_one_approved_idx`: unique=`true`, primary=`false`, valid=`true`, 조건식=`(status = 'approved'::text)`.

```sql
CREATE UNIQUE INDEX vision_location_mappings_one_approved_idx ON public.vision_location_mappings USING btree (site_id, location_id, schedule_id, view_key) WHERE (status = 'approved'::text)
```

- `vision_location_mappings_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX vision_location_mappings_pkey ON public.vision_location_mappings USING btree (id)
```

- `vision_location_mappings_site_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX vision_location_mappings_site_id_id_key ON public.vision_location_mappings USING btree (site_id, id)
```

- `vision_location_mappings_site_id_location_id_schedule_id_vi_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX vision_location_mappings_site_id_location_id_schedule_id_vi_key ON public.vision_location_mappings USING btree (site_id, location_id, schedule_id, view_key, mapping_version)
```

#### 트리거 (0개)

없음.
