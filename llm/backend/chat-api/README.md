# 대화 API (Chat API)

Chat API는 대화 세션, 메시지, 피드백, 대화 내보내기를 제공합니다. 서비스 기본 포트는 8001입니다.

## 대화 메시지가 스트리밍되는 과정

대화 세션에서 스트리밍을 요청하면 Chat API는 먼저 질문을 저장하고 테넌트의 질의 큐에 작업을 등록합니다. 워커가 생성한 이벤트는 Redis Streams에 기록되며, 클라이언트가 다시 연결하면 마지막으로 받은 이벤트 이후부터 이어받습니다.

```mermaid
sequenceDiagram
    participant UI as 챗봇 화면
    participant API as 대화 API
    participant DB as 테넌트 PostgreSQL
    participant Queue as Redis 질의 큐
    participant Worker as 질의 워커
    participant Events as Redis Streams
    UI->>API: 대화 세션에 질문 전송
    API->>DB: 사용자 메시지 저장
    API->>Queue: 스트리밍 질의 작업 등록
    Queue-->>Worker: 질의 작업 전달
    loop 답변 생성 중
        Worker->>Events: 진행 상태와 응답 토큰 기록
        API->>Events: 새 이벤트 읽기
        API-->>UI: SSE 이벤트 전송
    end
```

## 개발 환경 구성

공통 인프라와 충북 테넌트의 PostgreSQL·Redis 설정은 [LLM 실행 순서](../../docs/실행순서.md)를 따릅니다. 아래 명령은 `llm/`에서 시작합니다. 로컬 개발에는 Python 3.11 이상과 [uv](https://docs.astral.sh/uv/)를 사용합니다.

```bash
cd backend/chat-api
cp -n .env.example .env
```

`.env`에 PostgreSQL·Redis 접속 정보와 32자 이상의 `JWT_SECRET_KEY`를 설정한 뒤 개발 서버를 시작합니다.

```bash
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
```

`/health`에서 프로세스 상태를, `/health/ready`에서 DB·Redis 연결을 확인합니다. API 명세는 `/docs`, Prometheus 지표는 `/metrics`에서 제공합니다.

테넌트 전체를 Docker Compose로 실행할 때는 `llm/`에서 [Compose 스크립트 안내](../../scripts/compose/README.md)를 따릅니다. 린트 명령은 `llm/backend/chat-api/`에서 실행합니다.

## 린트

```bash
uv run ruff check app/
uv run ruff format app/
```

## API 경로

| 메서드 | 경로 | 인증 | 설명 |
|--------|------|------|------|
| GET | `/health` | 없음 | 프로세스 상태 |
| GET | `/health/ready` | 없음 | DB·Redis 준비 상태 |
| GET | `/metrics` | 없음 | Prometheus 지표 (`chat_api_*`) |
| POST | `/auth/anonymous` | 없음 | 익명 JWT 발급 |
| POST | `/auth/token` | 개발 전용 | 임의 user_id/role 토큰 발급 |
| - | `/conversations/*` | 필요 | 대화 세션 CRUD (본인 소유만) |
| - | `/messages/*` | 필요 | 메시지 전송/조회 |
| - | `/feedback/*` | 필요 | 피드백 UPSERT; 선택 필드 `langfuse_trace_id` 로 Langfuse 점수 전송 |
| - | `/export/*` | 필요 | 대화 내보내기 |
| - | `/rag/*` | 필요 | RAG 워커 질의 전달 |

대화·메시지·피드백 경로는 사용자 JWT를 검증합니다. `/rag/query`와 `/rag/query/stream`은 사용자 JWT 또는 서버 간 호출용 `X-API-Key`를 받습니다.

### 익명 사용자

`POST /auth/anonymous`는 새 사용자 ID에 연결된 익명 토큰을 발급합니다. 기본 유효 기간은 24시간이며 `ANON_JWT_EXPIRE_HOURS`로 설정합니다. 같은 토큰을 보관한 클라이언트는 해당 사용자의 대화 내역을 조회할 수 있습니다.

```bash
TOKEN=$(curl -sX POST http://localhost:8001/auth/anonymous | jq -r .access_token)
curl -H "Authorization: Bearer $TOKEN" http://localhost:8001/conversations
```

### 대화 소유권

일반 사용자의 대화는 사용자 ID와 테넌트를 기준으로 조회합니다. 관리자 대화는 검증된 관리자 ID와 테넌트를 기준으로 조회합니다. 다른 사용자의 대화와 존재하지 않는 대화에는 HTTP 404를 반환합니다.

### 포털 관리자 문서 검색 범위 (`X-SSO-Access-Token`)

관리자가 챗봇에 질문하면 공개(open)·비공개(close) 문서를 모두 검색하고, 일반 사용자는 공개 문서만 검색한다.
포털이 검증한 토큰에서 관리자 권한을 확인한다.

```bash
curl -X POST http://localhost:8001/rag/query \
  -H "Authorization: Bearer $TOKEN" \
  -H "X-SSO-Access-Token: $PORTAL_ADMIN_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"question":"...","stream":false}'
```

- 헤더에는 관리자용 포털 클라이언트의 액세스 토큰을 전달한다.
- 적용 경로: `POST /messages/{id}`, `POST /rag/query`, `POST /rag/query/stream`.
  `admin`은 문서 검색 범위에만 쓰고, 대화 소유권 같은 다른 권한은 바꾸지 않는다.
- chat-api는 `PORTAL_ADMIN_VERIFY_URL`(`POST`, `Authorization: Bearer <토큰>`)로 토큰을 검증한다.
  응답이 `200`이고 `active=true`이며 `permissions`에 `admin.access`(`PORTAL_ADMIN_REQUIRED_PERMISSION`)가
  있어야 관리자다.

| 요청 | 결과 |
|------|------|
| 헤더 없음 | 일반 사용자. 포털을 호출하지 않는다 |
| 검증 성공 | 관리자. 30초 캐시(포털이 알려 준 토큰 `exp`를 넘기지 않음) |
| 포털이 `401`/`403`이거나 `200`이어도 관리자 권한 없음 | `401`. 5초 캐시 |
| 포털 응답 없음, 시간 초과, 5xx, 429, 계약과 다른 응답 | `503`. 일반 사용자로 내리지 않고 캐시하지 않는다 |

- `PORTAL_ADMIN_VERIFY_URL`이 비어 있으면 기능이 꺼져서 헤더를 무시한다(모두 일반 사용자).
- 포털 호출은 연결 2초, 전체 3초, 재시도 없음이다(`PORTAL_ADMIN_VERIFY_*_TIMEOUT_SEC`).
- 토큰 원문은 캐시 키와 로그에 남기지 않고 SHA-256 해시만 쓴다.

### SSE 스트리밍

`POST /messages/{conversation_id}` 에서 `{"stream": true}` 로 호출하면 SSE를 반환합니다.

- 첫 프레임: `event: stream` + `data: {"stream_id":"<uuid>","run_id":"<uuid>"}` (`stream_id` 재연결, `run_id` 상관관계)
- 일반 프레임: `id: <redis-stream-id>` + `data: {"type":"token|...","data":...}`
- 종료 프레임: `event: error|done` + `data: ...` (`id:` 라인은 항상 포함)
- heartbeat: 유휴 구간에 `:keepalive` comment 라인 전송

재연결은 `GET /messages/{conversation_id}/stream/{stream_id}` 와 `Last-Event-ID` 헤더를 사용합니다.

```bash
# 마지막으로 받은 id 이후부터 이어받기
curl -N \
  -H "Authorization: Bearer $TOKEN" \
  -H "Last-Event-ID: 1712345678901-0" \
  "http://localhost:8001/messages/$CID/stream/$STREAM_ID"
```

- stream TTL 만료 후 재연결 시 `410 Gone` (`StreamGoneError`) 반환
- malformed `Last-Event-ID` 는 안전하게 `0-0`(처음부터)로 fallback

## 환경 변수

| 변수 | 기본값 | 설명 |
|------|--------|------|
| `DEBUG` | `false` | true면 debug 로깅과 /redoc 활성화 |
| `SWAGGER_UI_ENABLED` | `true` | true면 DEBUG=false여도 /docs 활성화 |
| `POSTGRES_HOST` | `localhost` | PostgreSQL 호스트 |
| `POSTGRES_PORT` | `5432` | PostgreSQL 포트 |
| `POSTGRES_DB` | `llm_rag` | 데이터베이스 이름 |
| `POSTGRES_USER` | `llm_user` | DB 사용자 |
| `POSTGRES_PASSWORD` | 직접 설정 | DB 비밀번호 |
| `REDIS_HOST` | `localhost` | Redis 호스트 |
| `REDIS_PORT` | `6379` | Redis 포트 |
| `REDIS_PASSWORD` | (빈 값) | Redis 비밀번호 |
| `STREAM_HEARTBEAT_SEC` | `15` | SSE heartbeat 간격(초), 유휴 시 `:keepalive` 전송 |
| `STREAM_BLOCK_MS` | `14000` | Redis `XREAD BLOCK` 대기(ms) |
| `STREAM_QUEUE_MAXSIZE` | `256` | SSE writer 백프레셔 큐 크기 |
| `STREAM_MAXLEN` | `2000` | Redis Streams `XADD MAXLEN ~` 상한 |
| `STREAM_TTL_SEC` | `300` | 완료된 stream key 보관 TTL(초) |
| `STREAM_REPLAY_WINDOW_SEC` | `300` | 재연결 replay 허용 윈도우(초) |
| `STREAM_TIMEOUT_SEC` | `300` | stream 완료 대기 timeout(초) |
| `LANGFUSE_BASE_URL` | (빈 값) | Langfuse SDK endpoint (`http://langfuse-web:3000`) |
| `LANGFUSE_HOST` | (빈 값) | `LANGFUSE_BASE_URL`이 없을 때 쓰는 legacy alias |
| `LANGFUSE_PUBLIC_KEY` | (빈 값) | Langfuse 프로젝트 public key |
| `LANGFUSE_SECRET_KEY` | (빈 값) | Langfuse 프로젝트 secret key |
| `JWT_SECRET_KEY` | 32자 이상 직접 설정 | JWT HMAC 서명 키 |
| `JWT_ALGORITHM` | `HS256` | JWT 알고리즘 |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | 일반 user 토큰 TTL |
| `ANON_JWT_EXPIRE_HOURS` | `24` | 익명 토큰 TTL |
| `AUTH_ENABLED` | `true` | **운영에서는 절대 false 금지.** false 면 모든 요청을 sentinel dev-user 로 처리하고 startup/per-request 경고 로그 출력 |
