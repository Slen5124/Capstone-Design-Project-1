[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-public-users"></a>

### `public.users`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arwd/postgres,alo_db_owner=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `auth_provider` | `text` | false | `'local'::text` | — | — | — | — |
| 3 | `auth_subject` | `text` | false | — | — | — | — | — |
| 4 | `display_name` | `text` | false | — | — | — | — | — |
| 5 | `is_active` | `boolean` | false | `true` | — | — | — | — |

#### 제약 (5개)

- `users_auth_provider_auth_subject_key`: 종류 `u`, 필드 `["auth_provider", "auth_subject"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (auth_provider, auth_subject)
```

- `users_auth_provider_check`: 종류 `c`, 필드 `["auth_provider"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (btrim(auth_provider) <> ''::text)
```

- `users_auth_subject_check`: 종류 `c`, 필드 `["auth_subject"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (btrim(auth_subject) <> ''::text)
```

- `users_display_name_check`: 종류 `c`, 필드 `["display_name"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (btrim(display_name) <> ''::text)
```

- `users_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

#### 인덱스 (2개)

- `users_auth_provider_auth_subject_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX users_auth_provider_auth_subject_key ON public.users USING btree (auth_provider, auth_subject)
```

- `users_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX users_pkey ON public.users USING btree (id)
```

#### 트리거 (0개)

없음.
