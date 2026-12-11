# 관리자 API (Admin API)

Admin API는 KPI, 문서·데이터소스 관리, 감사 로그 및 관측 도구 연동을 제공합니다. 기본 포트는 8003입니다.

## 관리자 요청 처리 흐름

관리자가 파일을 올리면 API는 테넌트의 적재 큐에 작업을 등록합니다. 외부 데이터마트를 등록할 때는 원본 테이블의 구조를 읽고, 테이블명·컬럼 설명·접근 범위를 앱 데이터베이스에 기록합니다.

```mermaid
flowchart TB
    web["관리자 웹"] --> api["관리자 API · 세션과 권한 확인"]
    api -->|문서 또는 데이터셋 업로드| queue["테넌트 적재 큐 · Redis"]
    queue --> worker["문서 적재 워커"]
    api -->|데이터마트 등록 요청| catalog["데이터마트 등록 서비스"]
    catalog -->|테이블·컬럼 확인| mart[("외부 데이터마트")]
    catalog -->|카탈로그 저장| db[("테넌트 PostgreSQL")]
    api -->|KPI·감사 로그 조회| db
```

## API 경로

| 메서드 | 경로 | 기능 |
|--------|------|-------------|
| GET | `/auth/me` | 현재 관리자 프로필·역할 조회 |
| GET | `/audit-logs` | 관리자 작업 감사 로그 조회 |
| GET/POST | `/datasources` | 데이터소스 카탈로그 관리 |
| POST | `/datasources/sync` | 데이터소스 동기화 |
| POST | `/datasources/{datasource_id}/sync` | 데이터소스 동기화 작업 생성 |
| GET | `/datasources/stats` | 지식베이스/데이터소스 통계 |
| GET | `/documents` | 문서+NL2SQL 데이터셋 통합 목록·검색 (`filter` 값은 `rag`, `nl2sql`, `datamart`) |
| POST | `/documents/datamart/validate` | 외부 데이터마트의 테이블·뷰와 컬럼 조회 |
| POST | `/documents/datamart` | 데이터마트 테이블·뷰의 카탈로그 등록 |
| GET | `/documents/stats` | 문서/청크 통계 |
| GET | `/documents/{document_id}` | 문서 상세 (NL2SQL 데이터셋도 포함 — `column_list`/`description` 필드) |
| PATCH | `/documents/{document_id}` | 메타데이터 부분 수정 (제목/문서유형/설명/컬럼설명) |
| PATCH | `/documents/{document_id}/access-scope` | 공개 범위 변경 (Qdrant 동기화 포함, NL2SQL 행은 스킵) |
| GET | `/documents/{document_id}/versions` | 문서 버전 목록 |
| POST | `/documents/{document_id}/versions/{version_id}/activate` | 특정 버전을 현재 검색 대상 버전으로 활성화 |
| DELETE | `/documents/{document_id}/versions/{version_id}` | 특정 버전 검색 제외(논리 삭제) |
| GET | `/documents/{document_id}/chunks` | 문서 청크 조회 |
| GET | `/documents/{document_id}/download-url` | RustFS presigned 원문 다운로드 URL |
| POST | `/documents/{document_id}/reindex` | RustFS 원본 기반 재색인 작업 등록 |
| DELETE | `/documents/{document_id}` | 문서 검색 제외(논리 삭제) |
| POST | `/documents/{document_id}/reconcile` | Postgres/Qdrant 문서 상태 정합성 동기화 |
| POST | `/documents/{document_id}/restore` | 검색 제외 문서 복구 |
| DELETE | `/documents/{document_id}/physical` | 영구 삭제 — RAG는 Qdrant/RustFS/Postgres(tombstone), NL2SQL은 RustFS 원본 삭제 후 물리 테이블 DROP+행삭제 |
| POST | `/documents/upload` | 단일 문서 ingest 작업 등록 (`.csv`/`.xlsx`는 NL2SQL 데이터셋 파이프라인으로 자동 라우팅, 둘 다 RustFS에 원본 보관) |
| POST | `/documents/batch` | multipart batch ingest 작업 등록 |
| POST | `/documents/batch/manifest` | object_key manifest batch ingest 작업 등록 |
| GET | `/documents/jobs/{job_id}` | 단일 ingest 작업 상태 조회 |
| GET | `/documents/batch/{job_id}` | batch ingest 작업 상태 조회 |
| POST | `/documents/debug/parse-preview` | 저장/색인 없는 parser preview 작업 등록 |
| GET | `/kpis/overview` | KPI 요약 |
| GET | `/kpis/users` | 고유 사용자 KPI |
| GET | `/kpis/settlement-info` | 정착지 정보 답변/추천 결과 설명 완료 KPI |
| GET | `/kpis/settlement-recommendations` | deprecated 정착지 KPI alias |
| GET | `/kpis/tourism` | 관광정보 답변/추천 설명 완료 KPI |
| GET | `/kpis/data-integrations` | LLM/RAG 공공데이터 연계 KPI |
| GET | `/kpis/public-data-integrations` | 공공데이터 연계 KPI alias |
| GET | `/kpis/export` | KPI 증빙 CSV 다운로드 |
| POST | `/kpis/events` | KPI 이벤트 수동 기록/보정 |
| GET | `/observability/links` | Langfuse/Grafana 외부 메뉴 링크 목록 |

관리자 화면은 `/documents/*`를 사용합니다. 기존 클라이언트에는 호환 경로 `/datasources/ingest/*`를 제공합니다.

## 인증과 권한

운영 환경에서는 `AUTH_ENABLED=true`와 중앙 SSO(OIDC, Authorization Code + PKCE) 설정(`SSO_ISSUER_URL`,
`SSO_CLIENT_ID`, `SSO_CLIENT_SECRET`, `SSO_AUDIENCE`)을 설정합니다. 로그인은 `GET /auth/login` → 중앙 SSO →
`GET /auth/callback` 순서이고, 토큰은 서버에서만 교환·검증하며 브라우저에는 HttpOnly 세션 쿠키만 내려갑니다. 관리자 계정은
포털이 관리하므로 로그인한 모든 사용자는 `admin` 권한과 `SSO_ORGANIZATION_CODES`의 기관 범위를 받습니다. 중앙 로그아웃 통지는
`POST /auth/backchannel-logout`으로 받습니다. 로컬 개발과 테스트는 기본값 `AUTH_ENABLED=false`로 개발 전용 `super_admin` 계정을 사용합니다.

문서 조회 API는 `viewer`, `member`, `admin`, `owner`, `super_admin` 권한을 허용합니다. 문서 업로드/재색인/삭제/복구/정합성
보정은 `admin`, `owner`, `super_admin` 권한이 필요합니다. `DELETE /documents/{document_id}/physical`(영구 삭제)도 동일한
권한 정책을 따르되, 복구 불가 작업이므로 요청 바디의 `reason`이 필수이며 감사 로그에 기록됩니다. 문서 변경 이력의
`requested_by`는 요청 바디가 아니라 로그인 세션의 관리자에서 기록합니다.

문서 업로드 요청, batch/manifest ingest 요청, parser preview 요청, 다운로드 URL 발급, 재색인, 검색 제외, 복구,
정합성 보정, 영구 삭제는 `admin.audit_logs`에도 함께 기록됩니다. 감사 로그 조회는 `admin` 또는 `super_admin`
권한이 필요합니다.

CSV·XLSX 업로드는 `data_source_type='nl2sql'`인 데이터셋을 생성합니다. 원본은 RustFS에 보관하고 앱이 생성한 데이터 테이블과 메타데이터를 연결합니다. 외부 데이터마트 테이블은 `data_source_type='datamart'`로 등록하며, 앱에는 테이블명·컬럼 설명·접근 범위가 저장됩니다. 서비스 키로 조회할 공개 승인 테이블은 `access_scope="open"`으로 등록합니다. [충북 데이터마트 연동 예시](../../examples/datamart/README.md)

`PATCH /documents/{document_id}`는 요청에 포함된 필드를 갱신합니다. `column_list`를 전달하면 컬럼 설명 전체가 교체됩니다. 데이터마트와 NL2SQL 항목은 PostgreSQL 메타데이터를 사용합니다.

영구 삭제 결과는 데이터 유형에 따라 다릅니다.

| 유형 | 처리 내용 |
| --- | --- |
| RAG 문서 | Qdrant·RustFS에서 데이터를 정리하고 PostgreSQL에 삭제 상태를 기록 |
| 업로드한 NL2SQL 데이터셋 | RustFS 원본, 앱에서 생성한 데이터 테이블, 카탈로그 항목을 삭제 |
| 외부 데이터마트 | 앱의 등록 항목을 삭제하며 원본 테이블은 데이터마트에서 계속 관리 |

운영 중 발생하는 LLM KPI 이벤트는 `chat-api`가 `common.kpi_events` helper로 `admin.kpi_events`에 직접
append합니다. `chat-api`는 admin-api를 HTTP로 호출하지 않으며, `POST /kpis/events`는 운영자 수동 보정과
테스트 용도로 남깁니다.

프롬프트와 RAG 실행 기록은 Langfuse에서, 인프라 지표는 Grafana에서 확인합니다. `/observability/links`에서 각 화면의 연결 주소를 조회합니다.

## 개발 환경 실행

서비스는 `llm/`에서 아래 순서로 시작합니다. `backend/admin-api/.env.example`를 같은 디렉터리의 `.env`로 복사하고 DB·Redis 접속 정보와 32자 이상의 JWT 키를 입력합니다.

```bash
cd backend/admin-api
uv sync
uv run uvicorn app.main:app --reload --port 8003
```
