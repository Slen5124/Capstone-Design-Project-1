[전체 명세 목차·조회 기준으로 돌아가기](../README.md)

<a id="table-public-question_archives"></a>

### `public.question_archives`

DB 설명: Site question/answer Markdown archives. Full content lives in files, not chat sessions.

종류 `r`(일반 테이블), 지속성 `p`(영구). RLS 사용 `false`, 강제 RLS `false`, 정책 `0`개. 파티션 `false`, 파티션 키 —, 파티션 경계 —, 상속 `[]`. 뷰 정의 —.

ACL 원문: `{alo_app=arwdDxt/alo_app,alo_db_owner=arwd/alo_app}`

| 순서 | 필드 | SQL 타입 | NULL 허용 | 기본식 | identity | generated | collation | DB 설명 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `id` | `uuid` | false | `gen_random_uuid()` | — | — | — | — |
| 2 | `site_id` | `uuid` | false | — | — | — | — | — |
| 3 | `title` | `text` | false | — | — | — | — | — |
| 4 | `asked_at` | `timestamp with time zone` | false | — | — | — | — | — |
| 5 | `archive_file_id` | `uuid` | false | — | — | — | — | — |
| 6 | `description` | `text` | true | — | — | — | — | — |
| 7 | `created_at` | `timestamp with time zone` | false | `now()` | — | — | — | — |

#### 제약 (5개)

- `question_archives_archive_file_id_fkey`: 종류 `f`, 필드 `["archive_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.files` `["id"]`.

```sql
FOREIGN KEY (archive_file_id) REFERENCES files(id)
```

- `question_archives_archive_file_id_key`: 종류 `u`, 필드 `["archive_file_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
UNIQUE (archive_file_id)
```

- `question_archives_pkey`: 종류 `p`, 필드 `["id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
PRIMARY KEY (id)
```

- `question_archives_site_id_fkey`: 종류 `f`, 필드 `["site_id"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

  참조: `public.sites` `["id"]`.

```sql
FOREIGN KEY (site_id) REFERENCES sites(id)
```

- `question_archives_title_check`: 종류 `c`, 필드 `["title"]`; validated=`true`, deferrable=`false`, initially_deferred=`false`.

```sql
CHECK (length(btrim(title)) >= 1 AND length(btrim(title)) <= 200)
```

#### 인덱스 (3개)

- `question_archives_archive_file_id_key`: unique=`true`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX question_archives_archive_file_id_key ON public.question_archives USING btree (archive_file_id)
```

- `question_archives_pkey`: unique=`true`, primary=`true`, valid=`true`, 조건식=—.

```sql
CREATE UNIQUE INDEX question_archives_pkey ON public.question_archives USING btree (id)
```

- `question_archives_site_date_idx`: unique=`false`, primary=`false`, valid=`true`, 조건식=—.

```sql
CREATE INDEX question_archives_site_date_idx ON public.question_archives USING btree (site_id, asked_at DESC, id)
```

#### 트리거 (0개)

없음.
