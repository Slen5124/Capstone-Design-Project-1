[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-public-site_deletions"></a>

### `public.site_deletions`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arw/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | — | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `requester_id` | `uuid` | false | — | — | — | — | — |
| 4 | `organization_id` | `uuid` | false | — | — | — | — | — |
| 5 | `request_digest` | `text` | false | — | — | — | — | — |
| 6 | `created_at` | `timestamp with time zone` | false | — | — | — | — | — |
| 7 | `purge_at` | `timestamp with time zone` | false | — | — | — | — | — |
| 8 | `cancelled_at` | `timestamp with time zone` | true | — | — | — | — | — |

#### 제약 (7개)

- `site_deletions_check`: 종류 `c`, 필드 `["purge_at", "created_at"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (purge_at = (created_at + '168:00:00'::interval))
```

- `site_deletions_check1`: 종류 `c`, 필드 `["cancelled_at", "created_at", "purge_at"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (cancelled_at >= created_at AND cancelled_at < purge_at)
```

- `site_deletions_organization_id_fkey`: 종류 `f`, 필드 `["organization_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.organizations` `["id"]`.

```sql
FOREIGN KEY (organization_id) REFERENCES organizations(id)
```

- `site_deletions_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `site_deletions_request_digest_check`: 종류 `c`, 필드 `["request_digest"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (request_digest ~ '^[0-9a-f]{64}$'::text)
```

- `site_deletions_requester_id_fkey`: 종류 `f`, 필드 `["requester_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (requester_id) REFERENCES users(id)
```

- `site_deletions_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id)
```

#### 인덱스 (3개)

- `site_deletions_one_pending`: unique=`true`, primary=`false`, valid=`true`, 조건식=`(cancelled_at IS NULL)`.

```sql
CREATE UNIQUE INDEX site_deletions_one_pending ON public.site_deletions USING btree (site_id) WHERE (cancelled_at IS NULL)
```

- `site_deletions_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_deletions_pkey ON public.site_deletions USING btree (id)
```

- `site_deletions_site_history`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX site_deletions_site_history ON public.site_deletions USING btree (site_id)
```

#### 트리거 (0개)

없음.
