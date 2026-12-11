# 충북 서비스와 데이터마트 LLM 연동 예시

아이브릭스는 충북 스마트시티 서비스에서 분석 결과를 자연어로 조회하는 LLM 연동 예시를 제공합니다. 디토닉 서비스 백엔드가 질문을 보내면 Chat API가 Redis 작업 큐를 통해 RAG 워커에 전달합니다. 워커는 질문에 해당하는 결과 테이블을 선택하고 PostgreSQL의 `datamart` 스키마를 조회해 답변합니다. 분석 결과 테이블은 에스피파트너스가 생성합니다. [분석 모듈](../../../analysis/)

## 테이블 등록과 자연어 질의

```mermaid
flowchart TB
    admin["관리자"] -->|테이블 검증 · 등록| adminApi["게이트웨이 경유 Admin API"]
    adminApi -->|테이블 · 컬럼 확인| mart[("외부 데이터마트")]
    adminApi -->|테이블 설명 · 접근 범위 저장| catalog[("앱 메타데이터 DB")]
    service["충북 서비스 백엔드"] -->|질문| chat["게이트웨이 경유 Chat API"]
    chat -->|작업 등록| queue["충북 Redis 질의 큐"]
    queue --> rag["RAG 워커"]
    rag -->|조회 가능한 테이블 선택| catalog
    rag -->|분석 결과 읽기| mart
```

관리자 등록 단계에서는 테이블의 구조와 접근 범위를 카탈로그에 기록합니다. 서비스 질의 단계에서는 워커가 등록된 정보로 조회 대상을 고르고 데이터마트의 값을 읽어 답변을 생성합니다.

## 구성과 준비물

| 구성 | 용도 |
| --- | --- |
| `../../backend/chat-api`, `../../backend/rag-worker`, `../../backend/common` | 질문 접수, 작업 큐, 자연어 질의와 응답 생성 |
| `../../backend/admin-api` | 권한 있는 관리자가 분석 결과 테이블의 이름, 컬럼 설명, 공개 범위를 LLM 카탈로그에 등록 |
| `compose.yaml`, `bootstrap/`, `gateway/` | API와 워커, 앱 메타데이터용 PostgreSQL, Redis, Qdrant와 HTTP 게이트웨이 구성 |
| 외부에서 연결할 시스템 | 분석팀의 PostgreSQL 데이터마트, OpenAI 호환 생성·임베딩 모델, 관리자용 포털 SSO |

저장소 루트에서 예시 디렉터리로 이동해 설치 환경 파일을 만듭니다. 이 문서의 명령은 해당 디렉터리에서 실행합니다.

```bash
cd llm/examples/datamart
cp .env.example .env
```

설치 환경의 키·주소·비밀번호를 `.env`에 입력합니다. 모델 가중치는 모델 제공자가 별도로 관리합니다.

- **데이터마트** — `DATAMART_HOST`에는 컨테이너에서 해석 가능한 DB 주소를 입력합니다. `DATAMART_DATABASE`는 실제 데이터베이스명이고 `DATAMART_SCHEMA`는 `datamart`입니다. 계정에는 대상 스키마의 USAGE와 승인된 결과 테이블의 SELECT 권한이 필요합니다. `DATAMART_SSLMODE`는 제공된 DB의 TLS 정책에 맞춥니다. 앱 카탈로그는 별도 DB인 `llm_metadata`에 저장됩니다.
- **모델** — 생성·임베딩 엔드포인트의 기본 URL과 모델 ID를 각각 입력하고 `EMBED_DIM`을 실제 임베딩 차원으로 지정합니다. `MODEL_STATUS_DIR`에는 모델 운영 도구가 `model-status.json`을 갱신하는 기존 디렉터리의 절대 경로를 지정합니다. Chat API는 파일의 `models.llm.status` 값이 `ready`일 때 질의를 접수합니다.
- **충북 프롬프트** — 승인된 파일을 `${SMARTCITY_PROMPT_HOST_DIR}/chungbuk-do/`에 배치합니다. 이 예시는 파일 방식으로 동작하며 RAG 워커가 해당 호스트 디렉터리를 읽기 전용으로 사용합니다. [프롬프트 파일 구성](../../docs/실행순서.md)
- **앱 인증** — 메타데이터 DB의 관리자·앱·카탈로그 비밀번호, Redis 비밀번호, JWT 키, 서비스 호출 키를 각각 생성합니다. 예를 들어 각 값에 대해 `openssl rand -hex 32`를 개별 실행할 수 있습니다. `RAG_QUERY_API_KEYS`에는 허용할 서비스 키를 쉼표로 구분해 입력하고, 서비스 백엔드에는 자신에게 발급된 키 하나를 설정합니다.
- **관리자 SSO** — 포털에서 관리자에게만 토큰을 발급하는 전용 클라이언트와 대상 식별자(audience)를 사용합니다. Admin API는 이 클라이언트에서 검증한 사용자를 관리자로 처리합니다. Keycloak 호환 발급자 주소(인증 경로 `/protocol/openid-connect`), 클라이언트 ID, 클라이언트 비밀번호, 대상 식별자와 허용 기관 코드를 설정합니다. 실제 외부 주소에 맞춰 콜백 `/api/admin/auth/callback`을 포털에 등록하고 로그인 후 돌아올 주소를 지정합니다. HTTPS에서 `AUTH_SESSION_COOKIE_SECURE=true`를 사용합니다.

설정이 준비된 설치 환경에서는 다음 명령을 사용합니다.

```bash
docker compose up -d --build
docker compose ps
```

기본 게이트웨이 주소는 `http://127.0.0.1:8180`입니다. 서비스가 다른 호스트에서 실행되는 경우 해당 서비스가 접근할 게이트웨이 주소와 바인딩 또는 리버스 프록시를 설정합니다. `GET /health`는 Chat API의 준비 상태를, `GET /api/chat/health/readiness`는 모델 상태를 반환합니다.

## 분석 결과 테이블 등록

분석팀이 전달한 테이블명·컬럼 의미·기준 집계값을 준비합니다. 관리자는 `/api/admin/auth/login`에서 로그인하고, 문서 쓰기 권한이 있는 관리자 세션으로 아래 두 API를 순서대로 호출합니다. 요청에는 세션 쿠키와 `admin_csrf` 쿠키의 값에 대응하는 `X-CSRF-Token` 헤더가 필요합니다.

| 메서드와 경로 | 요청과 결과 |
| --- | --- |
| `POST /api/admin/documents/datamart/validate` | `{"table_name":"<분석팀 제공 테이블명>"}`으로 조회 가능 여부와 컬럼을 확인합니다. 스키마는 환경설정에서 가져옵니다. |
| `POST /api/admin/documents/datamart` | 같은 `table_name`에 `document_title`, `description`, `access_scope`를 지정합니다. 필요하면 `column_list`에 업무 설명을 입력합니다. 성공 시 HTTP 201과 등록된 항목을 반환합니다. |

서비스 키로 조회할 수 있는 공개 승인 샘플 테이블에는 `access_scope: "open"`을 명시합니다. 등록 기본값은 `close`입니다. 등록 시에는 테이블의 메타데이터를 기록하며, 질의 시점에 데이터마트에서 실제 값을 읽습니다.

## 서비스 백엔드에서 질의

아래 명령의 `LLM_BASE_URL`은 서비스에서 접근할 게이트웨이 주소, `LLM_SERVICE_KEY`는 발급받은 단일 호출 키입니다. 질문은 등록한 데이터셋과 기준 집계에 맞게 바꿉니다.

```bash
curl --fail-with-body -sS "$LLM_BASE_URL/api/rag/query" \
  -H 'Content-Type: application/json' \
  -H "X-API-Key: $LLM_SERVICE_KEY" \
  --data '{"question":"등록한 데이터셋에서 기준 지역의 건수는 얼마인가요?","stream":false}'
```

응답의 `answer`에 답변이 담깁니다. 시범 검증 시 샘플 질문의 답변 수치를 분석팀의 기준 집계와 대조하고, `metadata.nl2sql.status`가 `success`, `metadata.nl2sql.data_source_type`이 `datamart`인지 확인합니다. 스트리밍 연동은 `POST /api/rag/query/stream`을 사용합니다.

Chat API에 포함된 한국어 PDF용 Noto Sans KR 글꼴에는 SIL Open Font License가 적용됩니다. [글꼴 라이선스](../../backend/chat-api/app/assets/fonts/OFL.txt)
