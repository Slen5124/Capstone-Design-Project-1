[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-public-portal_access_tokens"></a>

### `public.portal_access_tokens`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arwd/postgres,alo_db_owner=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `token_sha256` | `character varying(64)` | false | — | — | — | — | — |
| 2 | `account_id` | `uuid` | false | — | — | — | — | — |
| 3 | `created_at` | `timestamp with time zone` | false | — | — | — | — | — |
| 4 | `expires_at` | `timestamp with time zone` | false | — | — | — | — | — |

#### 제약 (2개)

- `portal_access_tokens_account_id_fkey`: 종류 `f`, 필드 `["account_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.portal_accounts` `["id"]`.

```sql
FOREIGN KEY (account_id) REFERENCES portal_accounts(id) ON DELETE CASCADE
```

- `portal_access_tokens_pkey`: 종류 `p`, 필드 `["token_sha256"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (token_sha256)
```

#### 인덱스 (2개)

- `portal_access_tokens_expires`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX portal_access_tokens_expires ON public.portal_access_tokens USING btree (expires_at)
```

- `portal_access_tokens_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX portal_access_tokens_pkey ON public.portal_access_tokens USING btree (token_sha256)
```

#### 트리거 (0개)

없음.
