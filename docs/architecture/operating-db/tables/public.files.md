[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-public-files"></a>

### `public.files`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{alo_app=arwdDxt/alo_app,alo_db_owner=arwd/alo_app}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `relative_path` | `text` | false | — | — | — | — | — |
| 3 | `kind` | `text` | false | — | — | — | — | — |
| 4 | `size_bytes` | `bigint` | true | — | — | — | — | — |
| 5 | `sha256` | `text` | true | — | — | — | — | — |
| 6 | `status` | `text` | false | `'pending'::text` | — | — | — | — |
| 7 | `created_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |
| 8 | `site_id` | `uuid` | true | — | — | — | — | — |
| 9 | `visibility` | `text` | false | `'internal'::text` | — | — | — | — |
| 10 | `uploaded_by` | `uuid` | true | — | — | — | — | — |

#### 제약 (12개)

- `files_check`: 종류 `c`, 필드 `["status", "size_bytes", "sha256"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status <> 'ready'::text OR size_bytes IS NOT NULL AND sha256 IS NOT NULL)
```

- `files_kind_check`: 종류 `c`, 필드 `["kind"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(kind)) > 0)
```

- `files_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `files_relative_path_check`: 종류 `c`, 필드 `["relative_path"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(relative_path) > 0 AND relative_path !~~ '/%'::text AND relative_path !~ '^[A-Za-z]:'::text AND POSITION((chr(92)) IN (relative_path)) = 0 AND relative_path !~ '(^|/)\.{1,2}(/|$)'::text)
```

- `files_relative_path_key`: 종류 `u`, 필드 `["relative_path"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (relative_path)
```

- `files_sha256_check`: 종류 `c`, 필드 `["sha256"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (sha256 ~ '^[0-9a-f]{64}$'::text)
```

- `files_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id)
```

- `files_site_id_id_key`: 종류 `u`, 필드 `["site_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, id)
```

- `files_size_bytes_check`: 종류 `c`, 필드 `["size_bytes"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (size_bytes >= 0)
```

- `files_status_check`: 종류 `c`, 필드 `["status"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status = ANY (ARRAY['pending'::text, 'ready'::text, 'failed'::text]))
```

- `files_uploaded_by_fkey`: 종류 `f`, 필드 `["uploaded_by"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (uploaded_by) REFERENCES users(id)
```

- `files_visibility_check`: 종류 `c`, 필드 `["visibility"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (visibility = ANY (ARRAY['internal'::text, 'site'::text, 'request'::text]))
```

#### 인덱스 (3개)

- `files_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX files_pkey ON public.files USING btree (id)
```

- `files_relative_path_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX files_relative_path_key ON public.files USING btree (relative_path)
```

- `files_site_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX files_site_id_id_key ON public.files USING btree (site_id, id)
```

#### 트리거 (0개)

없음.
