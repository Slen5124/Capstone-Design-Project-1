[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-collaboration-membership_changes"></a>

### `collaboration.membership_changes`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=ar/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | — | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `user_id` | `uuid` | false | — | — | — | — | — |
| 4 | `actor_id` | `uuid` | false | — | — | — | — | — |
| 5 | `operation` | `character varying(16)` | false | — | — | — | — | — |
| 6 | `before_state` | `jsonb` | true | — | — | — | — | — |
| 7 | `after_state` | `jsonb` | false | — | — | — | — | — |
| 8 | `reason` | `text` | false | — | — | — | — | — |
| 9 | `created_at` | `timestamp with time zone` | false | — | — | — | — | — |

#### 제약 (5개)

- `membership_changes_actor_id_fkey`: 종류 `f`, 필드 `["actor_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (actor_id) REFERENCES users(id)
```

- `membership_changes_operation_check`: 종류 `c`, 필드 `["operation"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (operation::text = ANY (ARRAY['add'::character varying, 'remove'::character varying, 'set_default'::character varying]::text[]))
```

- `membership_changes_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `membership_changes_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE
```

- `membership_changes_user_id_fkey`: 종류 `f`, 필드 `["user_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (user_id) REFERENCES users(id)
```

#### 인덱스 (1개)

- `membership_changes_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX membership_changes_pkey ON collaboration.membership_changes USING btree (id)
```

#### 트리거 (0개)

없음.
