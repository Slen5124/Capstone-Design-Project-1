[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-collaboration-site_disciplines"></a>

### `collaboration.site_disciplines`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `site_id` | `uuid` | false | — | — | — | — | — |
| 2 | `code` | `character varying(48)` | false | — | — | — | — | — |
| 3 | `name` | `character varying(100)` | false | — | — | — | — | — |
| 4 | `is_active` | `boolean` | false | `true` | — | — | — | — |

#### 제약 (4개)

- `site_disciplines_code_check`: 종류 `c`, 필드 `["code"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (code::text ~ '^[a-z][a-z0-9_]{0,47}$'::text)
```

- `site_disciplines_name_check`: 종류 `c`, 필드 `["name"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(TRIM(BOTH FROM name)) > 0)
```

- `site_disciplines_pkey`: 종류 `p`, 필드 `["site_id", "code"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (site_id, code)
```

- `site_disciplines_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE
```

#### 인덱스 (1개)

- `site_disciplines_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_disciplines_pkey ON collaboration.site_disciplines USING btree (site_id, code)
```

#### 트리거 (0개)

없음.
