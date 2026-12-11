[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-public-site_memberships"></a>

### `public.site_memberships`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arwd/postgres,alo_db_owner=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `site_id` | `uuid` | false | — | — | — | — | — |
| 2 | `user_id` | `uuid` | false | — | — | — | — | — |
| 3 | `organization_id` | `uuid` | false | — | — | — | — | — |
| 4 | `role` | `text` | false | — | — | — | — | — |
| 5 | `is_active` | `boolean` | false | `true` | — | — | — | — |

#### 제약 (5개)

- `site_memberships_organization_id_fkey`: 종류 `f`, 필드 `["organization_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.organizations` `["id"]`.

```sql
FOREIGN KEY (organization_id) REFERENCES organizations(id)
```

- `site_memberships_pkey`: 종류 `p`, 필드 `["site_id", "user_id", "organization_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (site_id, user_id, organization_id)
```

- `site_memberships_role_check`: 종류 `c`, 필드 `["role"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (role = ANY (ARRAY['hq'::text, 'field'::text, 'viewer'::text]))
```

- `site_memberships_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id)
```

- `site_memberships_user_id_fkey`: 종류 `f`, 필드 `["user_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (user_id) REFERENCES users(id)
```

#### 인덱스 (2개)

- `site_memberships_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_memberships_pkey ON public.site_memberships USING btree (site_id, user_id, organization_id)
```

- `site_memberships_user_site_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX site_memberships_user_site_idx ON public.site_memberships USING btree (user_id, site_id)
```

#### 트리거 (0개)

없음.
