[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-collaboration-site_chat_recipients"></a>

### `collaboration.site_chat_recipients`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=ar/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `site_id` | `uuid` | false | — | — | — | — | — |
| 2 | `message_id` | `uuid` | false | — | — | — | — | — |
| 3 | `user_id` | `uuid` | false | — | — | — | — | — |
| 4 | `snapshot` | `json` | false | — | — | — | — | — |

#### 제약 (3개)

- `site_chat_recipients_pkey`: 종류 `p`, 필드 `["message_id", "user_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (message_id, user_id)
```

- `site_chat_recipients_site_id_message_id_fkey`: 종류 `f`, 필드 `["site_id", "message_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `collaboration.site_chat_messages` `["site_id", "id"]`.

```sql
FOREIGN KEY (site_id, message_id) REFERENCES collaboration.site_chat_messages(site_id, id) ON DELETE CASCADE
```

- `site_chat_recipients_user_id_fkey`: 종류 `f`, 필드 `["user_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.users` `["id"]`.

```sql
FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
```

#### 인덱스 (2개)

- `site_chat_recipient_user`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX site_chat_recipient_user ON collaboration.site_chat_recipients USING btree (user_id, message_id)
```

- `site_chat_recipients_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX site_chat_recipients_pkey ON collaboration.site_chat_recipients USING btree (message_id, user_id)
```

#### 트리거 (0개)

없음.
