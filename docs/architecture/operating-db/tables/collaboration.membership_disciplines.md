[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-collaboration-membership_disciplines"></a>

### `collaboration.membership_disciplines`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `site_id` | `uuid` | false | — | — | — | — | — |
| 2 | `user_id` | `uuid` | false | — | — | — | — | — |
| 3 | `discipline_code` | `character varying(48)` | false | — | — | — | — | — |

#### 제약 (4개)

- `membership_disciplines_pkey`: 종류 `p`, 필드 `["site_id", "user_id", "discipline_code"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (site_id, user_id, discipline_code)
```

- `membership_disciplines_site_id_discipline_code_fkey`: 종류 `f`, 필드 `["site_id", "discipline_code"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `collaboration.site_disciplines` `["site_id", "code"]`.

```sql
FOREIGN KEY (site_id, discipline_code) REFERENCES collaboration.site_disciplines(site_id, code)
```

- `membership_disciplines_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE
```

- `membership_disciplines_user_id_fkey`: 종류 `f`, 필드 `["user_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (user_id) REFERENCES users(id)
```

#### 인덱스 (1개)

- `membership_disciplines_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX membership_disciplines_pkey ON collaboration.membership_disciplines USING btree (site_id, user_id, discipline_code)
```

#### 트리거 (0개)

없음.
