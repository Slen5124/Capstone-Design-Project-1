[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-public-portal_accounts"></a>

### `public.portal_accounts`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arwd/postgres,alo_db_owner=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | — | — | — | — | — |
| 2 | `username` | `character varying(48)` | false | — | — | — | — | — |
| 3 | `password_salt` | `character varying(32)` | false | — | — | — | — | — |
| 4 | `password_hash` | `character varying(64)` | false | — | — | — | — | — |
| 5 | `display_name` | `character varying(100)` | false | — | — | — | — | — |
| 6 | `email` | `character varying(254)` | false | — | — | — | — | — |
| 7 | `company` | `character varying(200)` | false | — | — | — | — | — |
| 8 | `requested_site` | `character varying(200)` | false | — | — | — | — | — |
| 9 | `status` | `character varying(16)` | false | — | — | — | — | — |
| 10 | `role` | `character varying(8)` | true | — | — | — | — | — |
| 11 | `can_approve` | `boolean` | false | `false` | — | — | — | — |
| 12 | `user_id` | `uuid` | true | — | — | — | — | — |
| 13 | `organization_id` | `uuid` | true | — | — | — | — | — |
| 14 | `site_id` | `uuid` | true | — | — | — | — | — |
| 15 | `created_at` | `timestamp with time zone` | false | — | — | — | — | — |
| 16 | `decided_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 17 | `decided_by` | `uuid` | true | — | — | — | — | — |
| 18 | `decision_reason` | `text` | false | `''::text` | — | — | — | — |
| 19 | `version` | `integer` | false | `0` | — | — | — | — |
| 20 | `requested_role` | `character varying(8)` | true | — | — | — | — | — |
| 21 | `requested_discipline_codes` | `jsonb` | false | `'[]'::jsonb` | — | — | — | — |

#### 제약 (12개)

- `portal_accounts_check`: 종류 `c`, 필드 `["status", "user_id", "organization_id", "site_id", "role"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status::text <> 'approved'::text OR user_id IS NOT NULL AND organization_id IS NOT NULL AND site_id IS NOT NULL AND role IS NOT NULL)
```

- `portal_accounts_decided_by_fkey`: 종류 `f`, 필드 `["decided_by"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (decided_by) REFERENCES users(id)
```

- `portal_accounts_organization_id_fkey`: 종류 `f`, 필드 `["organization_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.organizations` `["id"]`.

```sql
FOREIGN KEY (organization_id) REFERENCES organizations(id)
```

- `portal_accounts_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `portal_accounts_requested_discipline_codes_check`: 종류 `c`, 필드 `["requested_discipline_codes"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (jsonb_typeof(requested_discipline_codes) = 'array'::text)
```

- `portal_accounts_requested_role_check`: 종류 `c`, 필드 `["requested_role"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (requested_role::text = ANY (ARRAY['field'::character varying, 'hq'::character varying]::text[]))
```

- `portal_accounts_role_check`: 종류 `c`, 필드 `["role"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (role::text = ANY (ARRAY['field'::character varying, 'hq'::character varying]::text[]))
```

- `portal_accounts_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id)
```

- `portal_accounts_status_check`: 종류 `c`, 필드 `["status"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (status::text = ANY (ARRAY['pending'::character varying, 'approved'::character varying, 'rejected'::character varying]::text[]))
```

- `portal_accounts_user_id_fkey`: 종류 `f`, 필드 `["user_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (user_id) REFERENCES users(id)
```

- `portal_accounts_user_id_key`: 종류 `u`, 필드 `["user_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (user_id)
```

- `portal_accounts_username_key`: 종류 `u`, 필드 `["username"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (username)
```

#### 인덱스 (4개)

- `portal_accounts_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX portal_accounts_pkey ON public.portal_accounts USING btree (id)
```

- `portal_accounts_status_created`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX portal_accounts_status_created ON public.portal_accounts USING btree (status, created_at)
```

- `portal_accounts_user_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX portal_accounts_user_id_key ON public.portal_accounts USING btree (user_id)
```

- `portal_accounts_username_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX portal_accounts_username_key ON public.portal_accounts USING btree (username)
```

#### 트리거 (0개)

없음.
