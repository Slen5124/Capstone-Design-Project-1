[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-copilot_search-turn_embeddings"></a>

### `copilot_search.turn_embeddings`

DB 설명: —

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{postgres=arwdDxt/postgres,alo_app=arw/postgres,alo_db_owner=arwd/postgres}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `scope` | `character varying(32)` | false | — | — | — | — | — |
| 2 | `turn_id` | `uuid` | false | — | — | — | — | — |
| 3 | `file_id` | `uuid` | false | — | — | — | — | — |
| 4 | `week_start` | `date` | true | — | — | — | — | — |
| 5 | `embedding_version` | `character varying(128)` | false | — | — | — | — | — |
| 6 | `embedding` | `vector(1024)` | false | — | — | — | — | — |
| 7 | `indexed_at` | `timestamp with time zone` | false | `CURRENT_TIMESTAMP` | — | — | — | — |

#### 제약 (1개)

- `turn_embeddings_pkey`: 종류 `p`, 필드 `["scope", "turn_id", "embedding_version"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (scope, turn_id, embedding_version)
```

#### 인덱스 (1개)

- `turn_embeddings_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX turn_embeddings_pkey ON copilot_search.turn_embeddings USING btree (scope, turn_id, embedding_version)
```

#### 트리거 (0개)

없음.
