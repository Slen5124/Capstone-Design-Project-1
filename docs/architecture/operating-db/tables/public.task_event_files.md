[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-public-task_event_files"></a>

### `public.task_event_files`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arwd/postgres,alo_db_owner=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `site_id` | `uuid` | false | — | — | — | — | — |
| 2 | `event_id` | `uuid` | false | — | — | — | — | — |
| 3 | `file_id` | `uuid` | false | — | — | — | — | — |
| 4 | `sort_order` | `integer` | false | `0` | — | — | — | — |

#### 제약 (4개)

- `task_event_files_pkey`: 종류 `p`, 필드 `["event_id", "file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (event_id, file_id)
```

- `task_event_files_site_id_event_id_fkey`: 종류 `f`, 필드 `["site_id", "event_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.task_events` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, event_id) REFERENCES task_events(site_id, id)
```

- `task_event_files_site_id_file_id_fkey`: 종류 `f`, 필드 `["site_id", "file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, file_id) REFERENCES files(site_id, id)
```

- `task_event_files_sort_order_check`: 종류 `c`, 필드 `["sort_order"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (sort_order >= 0)
```

#### 인덱스 (1개)

- `task_event_files_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX task_event_files_pkey ON public.task_event_files USING btree (event_id, file_id)
```

#### 트리거 (0개)

없음.
