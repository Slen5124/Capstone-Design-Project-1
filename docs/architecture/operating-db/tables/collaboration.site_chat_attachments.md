[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-collaboration-site_chat_attachments"></a>

### `collaboration.site_chat_attachments`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=ar/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `site_id` | `uuid` | false | — | — | — | — | — |
| 2 | `message_id` | `uuid` | false | — | — | — | — | — |
| 3 | `file_id` | `uuid` | false | — | — | — | — | — |
| 4 | `sort_order` | `integer` | false | — | — | — | — | — |

#### 제약 (5개)

- `site_chat_attachments_file_id_fkey`: 종류 `f`, 필드 `["file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (file_id) REFERENCES files(id) ON DELETE CASCADE
```

- `site_chat_attachments_message_id_sort_order_key`: 종류 `u`, 필드 `["message_id", "sort_order"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (message_id, sort_order)
```

- `site_chat_attachments_pkey`: 종류 `p`, 필드 `["message_id", "file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (message_id, file_id)
```

- `site_chat_attachments_site_id_message_id_fkey`: 종류 `f`, 필드 `["site_id", "message_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `collaboration.site_chat_messages` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, message_id) REFERENCES collaboration.site_chat_messages(site_id, id) ON DELETE CASCADE
```

- `site_chat_attachments_sort_order_check`: 종류 `c`, 필드 `["sort_order"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (sort_order >= 0 AND sort_order <= 2)
```

#### 인덱스 (3개)

- `site_chat_attachment_file_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX site_chat_attachment_file_idx ON collaboration.site_chat_attachments USING btree (file_id)
```

- `site_chat_attachments_message_id_sort_order_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_chat_attachments_message_id_sort_order_key ON collaboration.site_chat_attachments USING btree (message_id, sort_order)
```

- `site_chat_attachments_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_chat_attachments_pkey ON collaboration.site_chat_attachments USING btree (message_id, file_id)
```

#### 트리거 (0개)

없음.
