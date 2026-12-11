[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-collaboration-punch_event_files"></a>

### `collaboration.punch_event_files`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=ar/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `site_id` | `uuid` | false | — | — | — | — | — |
| 2 | `event_id` | `uuid` | false | — | — | — | — | — |
| 3 | `file_id` | `uuid` | false | — | — | — | — | — |
| 4 | `sort_order` | `integer` | false | — | — | — | — | — |

#### 제약 (5개)

- `punch_event_files_event_id_sort_order_key`: 종류 `u`, 필드 `["event_id", "sort_order"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (event_id, sort_order)
```

- `punch_event_files_pkey`: 종류 `p`, 필드 `["event_id", "file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (event_id, file_id)
```

- `punch_event_files_site_id_event_id_fkey`: 종류 `f`, 필드 `["site_id", "event_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `collaboration.punch_events` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, event_id) REFERENCES collaboration.punch_events(site_id, id) ON DELETE CASCADE
```

- `punch_event_files_site_id_file_id_fkey`: 종류 `f`, 필드 `["site_id", "file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, file_id) REFERENCES files(site_id, id)
```

- `punch_event_files_sort_order_check`: 종류 `c`, 필드 `["sort_order"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (sort_order >= 0 AND sort_order <= 5)
```

#### 인덱스 (3개)

- `punch_event_file_lookup`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX punch_event_file_lookup ON collaboration.punch_event_files USING btree (file_id)
```

- `punch_event_files_event_id_sort_order_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX punch_event_files_event_id_sort_order_key ON collaboration.punch_event_files USING btree (event_id, sort_order)
```

- `punch_event_files_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX punch_event_files_pkey ON collaboration.punch_event_files USING btree (event_id, file_id)
```

#### 트리거 (0개)

없음.
