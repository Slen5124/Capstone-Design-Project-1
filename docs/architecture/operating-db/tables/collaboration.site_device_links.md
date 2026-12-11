[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-collaboration-site_device_links"></a>

### `collaboration.site_device_links`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arw/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | — | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `user_id` | `uuid` | false | — | — | — | — | — |
| 4 | `certificate_sha256` | `character varying(64)` | false | — | — | — | — | — |
| 5 | `linked_by` | `uuid` | false | — | — | — | — | — |
| 6 | `linked_at` | `timestamp with time zone` | false | — | — | — | — | — |
| 7 | `certificate_verified_at` | `timestamp with time zone` | true | — | — | — | — | — |
| 8 | `unlinked_by` | `uuid` | true | — | — | — | — | — |
| 9 | `unlinked_at` | `timestamp with time zone` | true | — | — | — | — | — |

#### 제약 (9개)

- `site_device_links_certificate_sha256_check`: 종류 `c`, 필드 `["certificate_sha256"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (certificate_sha256::text ~ '^[a-f0-9]{64}$'::text)
```

- `site_device_links_check`: 종류 `c`, 필드 `["unlinked_at", "unlinked_by"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK ((unlinked_at IS NULL) = (unlinked_by IS NULL))
```

- `site_device_links_linked_by_fkey`: 종류 `f`, 필드 `["linked_by"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (linked_by) REFERENCES users(id)
```

- `site_device_links_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `site_device_links_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE
```

- `site_device_links_site_id_id_key`: 종류 `u`, 필드 `["site_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, id)
```

- `site_device_links_site_id_user_id_certificate_sha256_key`: 종류 `u`, 필드 `["site_id", "user_id", "certificate_sha256"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, user_id, certificate_sha256)
```

- `site_device_links_unlinked_by_fkey`: 종류 `f`, 필드 `["unlinked_by"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (unlinked_by) REFERENCES users(id)
```

- `site_device_links_user_id_fkey`: 종류 `f`, 필드 `["user_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (user_id) REFERENCES users(id)
```

#### 인덱스 (5개)

- `site_device_links_member`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX site_device_links_member ON collaboration.site_device_links USING btree (site_id, user_id)
```

- `site_device_links_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_device_links_pkey ON collaboration.site_device_links USING btree (id)
```

- `site_device_links_site_created`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX site_device_links_site_created ON collaboration.site_device_links USING btree (site_id, linked_at, id)
```

- `site_device_links_site_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_device_links_site_id_id_key ON collaboration.site_device_links USING btree (site_id, id)
```

- `site_device_links_site_id_user_id_certificate_sha256_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_device_links_site_id_user_id_certificate_sha256_key ON collaboration.site_device_links USING btree (site_id, user_id, certificate_sha256)
```

#### 트리거 (0개)

없음.
