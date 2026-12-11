[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-public-sites"></a>

### `public.sites`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{alo_app=arwdDxt/alo_app,alo_db_owner=arwd/alo_app}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `code` | `text` | false | — | — | — | — | — |
| 3 | `name` | `text` | false | — | — | — | — | — |
| 4 | `address` | `text` | true | — | — | — | — | — |
| 5 | `timezone` | `text` | false | — | — | — | — | — |
| 6 | `description` | `text` | true | — | — | — | — | — |
| 7 | `created_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |
| 8 | `latitude` | `numeric(8,5)` | true | — | — | — | — | — |
| 9 | `longitude` | `numeric(8,5)` | true | — | — | — | — | — |
| 10 | `lifecycle_status` | `text` | false | `'active'::text` | — | — | — | — |
| 11 | `lifecycle_revision` | `integer` | false | `0` | — | — | — | — |
| 12 | `deletion_requested_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 13 | `deletion_purge_at` | `timestamp with time zone` | true | — | — | — | — | — |

#### 제약 (8개)

- `sites_check`: 종류 `c`, 필드 `["latitude", "longitude"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (latitude IS NULL AND longitude IS NULL OR latitude IS NOT NULL AND longitude IS NOT NULL AND latitude >= '-90'::integer::numeric AND latitude <= 90::numeric AND longitude >= '-180'::integer::numeric AND longitude <= 180::numeric)
```

- `sites_code_check`: 종류 `c`, 필드 `["code"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (code ~ '^[a-z0-9]+(-[a-z0-9]+)*$'::text)
```

- `sites_code_key`: 종류 `u`, 필드 `["code"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (code)
```

- `sites_deletion_dates`: 종류 `c`, 필드 `["deletion_requested_at", "deletion_purge_at"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (deletion_requested_at IS NULL AND deletion_purge_at IS NULL OR deletion_requested_at IS NOT NULL AND deletion_purge_at IS NOT NULL AND deletion_purge_at = (deletion_requested_at + '168:00:00'::interval))
```

- `sites_lifecycle_revision_check`: 종류 `c`, 필드 `["lifecycle_revision"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (lifecycle_revision >= 0)
```

- `sites_lifecycle_status_check`: 종류 `c`, 필드 `["lifecycle_status"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (lifecycle_status = ANY (ARRAY['active'::text, 'closed'::text]))
```

- `sites_name_check`: 종류 `c`, 필드 `["name"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(name)) > 0)
```

- `sites_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

#### 인덱스 (3개)

- `sites_code_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX sites_code_key ON public.sites USING btree (code)
```

- `sites_deletion_due`: unique=`false`, primary=`false`, valid=`true`, 조건식=`(deletion_requested_at IS NOT NULL)`.

```sql
CREATE INDEX sites_deletion_due ON public.sites USING btree (deletion_purge_at) WHERE (deletion_requested_at IS NOT NULL)
```

- `sites_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX sites_pkey ON public.sites USING btree (id)
```

#### 트리거 (1개)

- `site_disciplines_after_insert`: enabled=`O`, 함수=`collaboration.seed_site_disciplines`.

```sql
CREATE TRIGGER site_disciplines_after_insert AFTER INSERT ON sites FOR EACH ROW EXECUTE FUNCTION collaboration.seed_site_disciplines()
```
