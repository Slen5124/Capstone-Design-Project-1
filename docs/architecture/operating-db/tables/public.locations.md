[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-public-locations"></a>

### `public.locations`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{alo_app=arwdDxt/alo_app,alo_db_owner=arwd/alo_app}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `code` | `text` | false | — | — | — | — | — |
| 4 | `name` | `text` | false | — | — | — | — | — |
| 5 | `description` | `text` | true | — | — | — | — | — |
| 6 | `created_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |
| 7 | `camera_provider` | `text` | true | — | — | — | — | — |
| 8 | `camera_external_id` | `text` | true | — | — | — | — | — |
| 9 | `credential_ref` | `text` | true | — | — | — | — | — |

#### 제약 (6개)

- `locations_code_check`: 종류 `c`, 필드 `["code"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (code ~ '^[a-z0-9]+(-[a-z0-9]+)*$'::text)
```

- `locations_name_check`: 종류 `c`, 필드 `["name"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(name)) > 0)
```

- `locations_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `locations_site_id_code_key`: 종류 `u`, 필드 `["site_id", "code"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, code)
```

- `locations_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id)
```

- `locations_site_id_id_key`: 종류 `u`, 필드 `["site_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, id)
```

#### 인덱스 (3개)

- `locations_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX locations_pkey ON public.locations USING btree (id)
```

- `locations_site_id_code_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX locations_site_id_code_key ON public.locations USING btree (site_id, code)
```

- `locations_site_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX locations_site_id_id_key ON public.locations USING btree (site_id, id)
```

#### 트리거 (0개)

없음.
