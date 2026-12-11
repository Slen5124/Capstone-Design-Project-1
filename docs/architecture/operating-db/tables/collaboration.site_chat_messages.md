[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-collaboration-site_chat_messages"></a>

### `collaboration.site_chat_messages`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=ar/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | — | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `sequence` | `bigint` | false | — | — | — | — | — |
| 4 | `sender_id` | `uuid` | false | — | — | — | — | — |
| 5 | `client_message_id` | `uuid` | false | — | — | — | — | — |
| 6 | `request_digest` | `character varying(64)` | false | — | — | — | — | — |
| 7 | `text` | `text` | false | — | — | — | — | — |
| 8 | `sender_snapshot` | `json` | false | — | — | — | — | — |
| 9 | `audience` | `json` | false | — | — | — | — | — |
| 10 | `visibility` | `character varying(32)` | false | — | — | — | — | — |
| 11 | `reply_to` | `uuid` | true | — | — | — | — | — |
| 12 | `created_at` | `timestamp with time zone` | false | — | — | — | — | — |

#### 제약 (11개)

- `site_chat_messages_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `site_chat_messages_request_digest_check`: 종류 `c`, 필드 `["request_digest"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(request_digest::text) = 64)
```

- `site_chat_messages_sender_id_fkey`: 종류 `f`, 필드 `["sender_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (sender_id) REFERENCES users(id)
```

- `site_chat_messages_sequence_check`: 종류 `c`, 필드 `["sequence"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (sequence > 0)
```

- `site_chat_messages_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE
```

- `site_chat_messages_site_id_id_key`: 종류 `u`, 필드 `["site_id", "id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, id)
```

- `site_chat_messages_site_id_reply_to_fkey`: 종류 `f`, 필드 `["site_id", "reply_to"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `collaboration.site_chat_messages` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, reply_to) REFERENCES collaboration.site_chat_messages(site_id, id)
```

- `site_chat_messages_site_id_sender_id_client_message_id_key`: 종류 `u`, 필드 `["site_id", "sender_id", "client_message_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, sender_id, client_message_id)
```

- `site_chat_messages_site_id_sequence_key`: 종류 `u`, 필드 `["site_id", "sequence"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (site_id, sequence)
```

- `site_chat_messages_text_check`: 종류 `c`, 필드 `["text"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(text)) >= 1 AND length(btrim(text)) <= 4000)
```

- `site_chat_messages_visibility_check`: 종류 `c`, 필드 `["visibility"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (visibility::text = ANY (ARRAY['site'::character varying, 'recipients_and_hq'::character varying]::text[]))
```

#### 인덱스 (5개)

- `site_chat_messages_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_chat_messages_pkey ON collaboration.site_chat_messages USING btree (id)
```

- `site_chat_messages_site_id_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_chat_messages_site_id_id_key ON collaboration.site_chat_messages USING btree (site_id, id)
```

- `site_chat_messages_site_id_sender_id_client_message_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_chat_messages_site_id_sender_id_client_message_id_key ON collaboration.site_chat_messages USING btree (site_id, sender_id, client_message_id)
```

- `site_chat_messages_site_id_sequence_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_chat_messages_site_id_sequence_key ON collaboration.site_chat_messages USING btree (site_id, sequence)
```

- `site_chat_sender_time`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX site_chat_sender_time ON collaboration.site_chat_messages USING btree (sender_id, created_at)
```

#### 트리거 (0개)

없음.
