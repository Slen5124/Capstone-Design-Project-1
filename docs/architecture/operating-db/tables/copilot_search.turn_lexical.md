[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-copilot_search-turn_lexical"></a>

### `copilot_search.turn_lexical`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arwd/postgres,alo_db_owner=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `scope` | `character varying(32)` | false | — | — | — | — | — |
| 2 | `turn_id` | `uuid` | false | — | — | — | — | — |
| 3 | `file_id` | `uuid` | false | — | — | — | — | — |
| 4 | `week_start` | `date` | true | — | — | — | — | — |
| 5 | `user_id` | `uuid` | false | — | — | — | — | — |
| 6 | `organization_id` | `uuid` | false | — | — | — | — | — |
| 7 | `site_id` | `uuid` | false | — | — | — | — | — |
| 8 | `schedule_id` | `uuid` | true | — | — | — | — | — |
| 9 | `asked_at` | `timestamp with time zone` | false | — | — | — | — | — |
| 10 | `index_version` | `character varying(64)` | false | — | — | — | — | — |
| 11 | `question_tf` | `jsonb` | false | — | — | — | — | — |
| 12 | `answer_tf` | `jsonb` | false | — | — | — | — | — |
| 13 | `terms` | `text[]` | false | — | — | — | — | — |
| 14 | `doc_length` | `integer` | false | — | — | — | — | — |
| 15 | `indexed_at` | `timestamp with time zone` | false | `CURRENT_TIMESTAMP` | — | — | — | — |

#### 제약 (2개)

- `turn_lexical_doc_length_check`: 종류 `c`, 필드 `["doc_length"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (doc_length > 0)
```

- `turn_lexical_pkey`: 종류 `p`, 필드 `["scope", "turn_id", "index_version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (scope, turn_id, index_version)
```

#### 인덱스 (2개)

- `turn_lexical_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX turn_lexical_pkey ON copilot_search.turn_lexical USING btree (scope, turn_id, index_version)
```

- `turn_lexical_terms_gin`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX turn_lexical_terms_gin ON copilot_search.turn_lexical USING gin (terms)
```

#### 트리거 (0개)

없음.
