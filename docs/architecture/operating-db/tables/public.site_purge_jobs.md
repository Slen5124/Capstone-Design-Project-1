[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-public-site_purge_jobs"></a>

### `public.site_purge_jobs`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `site_id` | `uuid` | false | — | — | — | — | — |
| 2 | `site_code` | `text` | false | — | — | — | — | — |
| 3 | `paths` | `jsonb` | false | — | — | — | — | — |
| 4 | `archive_file_ids` | `jsonb` | false | — | — | — | — | — |
| 5 | `created_at` | `timestamp with time zone` | false | — | — | — | — | — |
| 6 | `completed_at` | `timestamp with time zone` | true | — | — | — | — | — |

#### 제약 (5개)

- `site_purge_jobs_archive_file_ids_check`: 종류 `c`, 필드 `["archive_file_ids"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (jsonb_typeof(archive_file_ids) = 'array'::text)
```

- `site_purge_jobs_check`: 종류 `c`, 필드 `["completed_at", "paths", "archive_file_ids"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (completed_at IS NULL OR paths = '[]'::jsonb AND archive_file_ids = '[]'::jsonb)
```

- `site_purge_jobs_paths_check`: 종류 `c`, 필드 `["paths"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (jsonb_typeof(paths) = 'array'::text)
```

- `site_purge_jobs_pkey`: 종류 `p`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (site_id)
```

- `site_purge_jobs_site_code_key`: 종류 `u`, 필드 `["site_code"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_code)
```

#### 인덱스 (2개)

- `site_purge_jobs_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_purge_jobs_pkey ON public.site_purge_jobs USING btree (site_id)
```

- `site_purge_jobs_site_code_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_purge_jobs_site_code_key ON public.site_purge_jobs USING btree (site_code)
```

#### 트리거 (0개)

없음.
