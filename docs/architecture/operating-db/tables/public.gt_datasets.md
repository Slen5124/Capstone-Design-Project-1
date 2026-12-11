[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-public-gt_datasets"></a>

### `public.gt_datasets`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{alo_app=arwdDxt/alo_app,alo_db_owner=arwd/alo_app}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `name` | `text` | false | — | — | — | — | — |
| 3 | `version` | `text` | false | — | — | — | — | — |
| 4 | `archive_file_id` | `uuid` | false | — | — | — | — | — |
| 5 | `manifest_file_id` | `uuid` | false | — | — | — | — | — |
| 6 | `label_schema_version` | `text` | false | — | — | — | — | — |
| 7 | `preprocessing_tool` | `text` | false | `'SAM3'::text` | — | — | — | — |
| 8 | `review_status` | `text` | false | `'draft'::text` | — | — | — | — |
| 9 | `description` | `text` | true | — | — | — | — | — |
| 10 | `created_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |

#### 제약 (8개)

- `gt_datasets_archive_file_id_fkey`: 종류 `f`, 필드 `["archive_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (archive_file_id) REFERENCES files(id)
```

- `gt_datasets_check`: 종류 `c`, 필드 `["archive_file_id", "manifest_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (archive_file_id <> manifest_file_id)
```

- `gt_datasets_manifest_file_id_fkey`: 종류 `f`, 필드 `["manifest_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (manifest_file_id) REFERENCES files(id)
```

- `gt_datasets_name_check`: 종류 `c`, 필드 `["name"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (name ~ '^[a-z0-9]+(-[a-z0-9]+)*$'::text)
```

- `gt_datasets_name_version_key`: 종류 `u`, 필드 `["name", "version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (name, version)
```

- `gt_datasets_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `gt_datasets_review_status_check`: 종류 `c`, 필드 `["review_status"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (review_status = ANY (ARRAY['draft'::text, 'reviewed'::text, 'approved'::text]))
```

- `gt_datasets_version_check`: 종류 `c`, 필드 `["version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (version ~ '^v[0-9]{3,}$'::text)
```

#### 인덱스 (2개)

- `gt_datasets_name_version_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX gt_datasets_name_version_key ON public.gt_datasets USING btree (name, version)
```

- `gt_datasets_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX gt_datasets_pkey ON public.gt_datasets USING btree (id)
```

#### 트리거 (0개)

없음.
