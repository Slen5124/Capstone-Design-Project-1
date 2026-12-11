[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-public-model_versions"></a>

### `public.model_versions`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{alo_app=arwdDxt/alo_app,alo_db_owner=arwd/alo_app}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `model_type` | `text` | false | — | — | — | — | — |
| 3 | `version` | `text` | false | — | — | — | — | — |
| 4 | `backbone` | `text` | false | `'ResNet-50'::text` | — | — | — | — |
| 5 | `gt_dataset_id` | `uuid` | true | — | — | — | — | — |
| 6 | `weights_file_id` | `uuid` | false | — | — | — | — | — |
| 7 | `config_file_id` | `uuid` | false | — | — | — | — | — |
| 8 | `classes_file_id` | `uuid` | false | — | — | — | — | — |
| 9 | `metrics_file_id` | `uuid` | true | — | — | — | — | — |
| 10 | `trained_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 11 | `code_version` | `text` | true | — | — | — | — | — |
| 12 | `library_versions` | `jsonb` | false | `'{}'::jsonb` | — | — | — | — |
| 13 | `description` | `text` | true | — | — | — | — | — |
| 14 | `created_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |

#### 제약 (10개)

- `model_versions_classes_file_id_fkey`: 종류 `f`, 필드 `["classes_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (classes_file_id) REFERENCES files(id)
```

- `model_versions_config_file_id_fkey`: 종류 `f`, 필드 `["config_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (config_file_id) REFERENCES files(id)
```

- `model_versions_gt_dataset_id_fkey`: 종류 `f`, 필드 `["gt_dataset_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.gt_datasets` `["id"]`.

```sql
FOREIGN KEY (gt_dataset_id) REFERENCES gt_datasets(id)
```

- `model_versions_library_versions_check`: 종류 `c`, 필드 `["library_versions"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (jsonb_typeof(library_versions) = 'object'::text)
```

- `model_versions_metrics_file_id_fkey`: 종류 `f`, 필드 `["metrics_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (metrics_file_id) REFERENCES files(id)
```

- `model_versions_model_type_check`: 종류 `c`, 필드 `["model_type"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (model_type = ANY (ARRAY['unet'::text, 'mask-rcnn'::text, 'deeplab-v3'::text, 'upernet'::text]))
```

- `model_versions_model_type_version_key`: 종류 `u`, 필드 `["model_type", "version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (model_type, version)
```

- `model_versions_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `model_versions_version_check`: 종류 `c`, 필드 `["version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (version ~ '^v[0-9]{3,}$'::text)
```

- `model_versions_weights_file_id_fkey`: 종류 `f`, 필드 `["weights_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (weights_file_id) REFERENCES files(id)
```

#### 인덱스 (3개)

- `model_versions_dataset_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX model_versions_dataset_idx ON public.model_versions USING btree (gt_dataset_id)
```

- `model_versions_model_type_version_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX model_versions_model_type_version_key ON public.model_versions USING btree (model_type, version)
```

- `model_versions_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX model_versions_pkey ON public.model_versions USING btree (id)
```

#### 트리거 (0개)

없음.
