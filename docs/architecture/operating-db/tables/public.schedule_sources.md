[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-public-schedule_sources"></a>

### `public.schedule_sources`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{alo_app=arwdDxt/alo_app,alo_db_owner=arwd/alo_app}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `schedule_id` | `uuid` | false | — | — | — | — | — |
| 3 | `file_id` | `uuid` | false | — | — | — | — | — |
| 4 | `display_order` | `integer` | false | — | — | — | — | — |
| 5 | `description` | `text` | true | — | — | — | — | — |

#### 제약 (6개)

- `schedule_sources_display_order_check`: 종류 `c`, 필드 `["display_order"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (display_order >= 0)
```

- `schedule_sources_file_id_fkey`: 종류 `f`, 필드 `["file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (file_id) REFERENCES files(id)
```

- `schedule_sources_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `schedule_sources_schedule_id_file_id_key`: 종류 `u`, 필드 `["schedule_id", "file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (schedule_id, file_id)
```

- `schedule_sources_schedule_id_fkey`: 종류 `f`, 필드 `["schedule_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.schedules` `["id"]`.

```sql
FOREIGN KEY (schedule_id) REFERENCES schedules(id)
```

- `schedule_sources_schedule_id_id_key`: 종류 `u`, 필드 `["schedule_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (schedule_id, id)
```

#### 인덱스 (4개)

- `schedule_sources_file_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX schedule_sources_file_idx ON public.schedule_sources USING btree (file_id)
```

- `schedule_sources_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX schedule_sources_pkey ON public.schedule_sources USING btree (id)
```

- `schedule_sources_schedule_id_file_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX schedule_sources_schedule_id_file_id_key ON public.schedule_sources USING btree (schedule_id, file_id)
```

- `schedule_sources_schedule_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX schedule_sources_schedule_id_id_key ON public.schedule_sources USING btree (schedule_id, id)
```

#### 트리거 (0개)

없음.
