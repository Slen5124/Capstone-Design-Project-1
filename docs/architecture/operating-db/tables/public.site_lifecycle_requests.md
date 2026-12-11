[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-public-site_lifecycle_requests"></a>

### `public.site_lifecycle_requests`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arw/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | — | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `kind` | `text` | false | — | — | — | — | — |
| 4 | `status` | `text` | false | — | — | — | — | — |
| 5 | `requester_id` | `uuid` | false | — | — | — | — | — |
| 6 | `organization_id` | `uuid` | false | — | — | — | — | — |
| 7 | `reason` | `text` | false | `''::text` | — | — | — | — |
| 8 | `snapshot` | `jsonb` | false | — | — | — | — | — |
| 9 | `request_digest` | `text` | false | — | — | — | — | — |
| 10 | `lifecycle_revision` | `integer` | false | — | — | — | — | — |
| 11 | `created_at` | `timestamp with time zone` | false | — | — | — | — | — |
| 12 | `decided_by` | `uuid` | true | — | — | — | — | — |
| 13 | `decided_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 14 | `decision_body` | `text` | false | `''::text` | — | — | — | — |
| 15 | `decision_digest` | `text` | true | — | — | — | — | — |

#### 제약 (16개)

- `site_lifecycle_requests_check`: 종류 `c`, 필드 `["kind", "status"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (kind = 'close'::text AND status = 'applied'::text OR kind = 'restore'::text AND (status = ANY (ARRAY['pending'::text, 'approved'::text, 'rejected'::text])))
```

- `site_lifecycle_requests_check1`: 종류 `c`, 필드 `["status", "decided_by", "decided_at", "decision_digest"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK ((status = 'pending'::text) = (decided_by IS NULL AND decided_at IS NULL AND decision_digest IS NULL))
```

- `site_lifecycle_requests_check2`: 종류 `c`, 필드 `["status", "decided_by", "decided_at", "decision_digest"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status = 'pending'::text OR decided_by IS NOT NULL AND decided_at IS NOT NULL AND decision_digest IS NOT NULL)
```

- `site_lifecycle_requests_decided_by_fkey`: 종류 `f`, 필드 `["decided_by"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (decided_by) REFERENCES users(id)
```

- `site_lifecycle_requests_decision_body_check`: 종류 `c`, 필드 `["decision_body"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(decision_body) <= 2000)
```

- `site_lifecycle_requests_decision_digest_check`: 종류 `c`, 필드 `["decision_digest"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (decision_digest ~ '^[0-9a-f]{64}$'::text)
```

- `site_lifecycle_requests_kind_check`: 종류 `c`, 필드 `["kind"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (kind = ANY (ARRAY['close'::text, 'restore'::text]))
```

- `site_lifecycle_requests_lifecycle_revision_check`: 종류 `c`, 필드 `["lifecycle_revision"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (lifecycle_revision > 0)
```

- `site_lifecycle_requests_organization_id_fkey`: 종류 `f`, 필드 `["organization_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.organizations` `["id"]`.

```sql
FOREIGN KEY (organization_id) REFERENCES organizations(id)
```

- `site_lifecycle_requests_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `site_lifecycle_requests_reason_check`: 종류 `c`, 필드 `["reason"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(reason) <= 2000)
```

- `site_lifecycle_requests_request_digest_check`: 종류 `c`, 필드 `["request_digest"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (request_digest ~ '^[0-9a-f]{64}$'::text)
```

- `site_lifecycle_requests_requester_id_fkey`: 종류 `f`, 필드 `["requester_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (requester_id) REFERENCES users(id)
```

- `site_lifecycle_requests_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id)
```

- `site_lifecycle_requests_site_id_id_key`: 종류 `u`, 필드 `["site_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, id)
```

- `site_lifecycle_requests_snapshot_check`: 종류 `c`, 필드 `["snapshot"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (jsonb_typeof(snapshot) = 'object'::text)
```

#### 인덱스 (4개)

- `site_lifecycle_history`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX site_lifecycle_history ON public.site_lifecycle_requests USING btree (site_id, created_at DESC)
```

- `site_lifecycle_one_pending_restore`: unique=`true`, primary=`false`, valid=`true`, 조건식=`((kind = 'restore'::text) AND (status = 'pending'::text))`.

```sql
CREATE UNIQUE INDEX site_lifecycle_one_pending_restore ON public.site_lifecycle_requests USING btree (site_id) WHERE ((kind = 'restore'::text) AND (status = 'pending'::text))
```

- `site_lifecycle_requests_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_lifecycle_requests_pkey ON public.site_lifecycle_requests USING btree (id)
```

- `site_lifecycle_requests_site_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_lifecycle_requests_site_id_id_key ON public.site_lifecycle_requests USING btree (site_id, id)
```

#### 트리거 (0개)

없음.
