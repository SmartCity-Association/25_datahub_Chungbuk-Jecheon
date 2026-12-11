# 충북 스마트시티 LLM

아이브릭스는 충북 스마트시티의 챗봇, 관리자 웹, 문서 검색 및 데이터마트 자연어 질의를 제공합니다. 이 디렉터리에는 충북도와 제천시 애플리케이션, 문서 적재·질의 워커, 모델 서빙과 운영 도구를 함께 담았습니다.

| 목적 | 문서 |
| --- | --- |
| 컨소시엄 서비스에서 충북 분석 결과 조회 | [데이터마트 연동 예시](examples/datamart/README.md) |
| 충북도·제천시 웹, API, 워커 기동 또는 로컬 문서 처리 | [실행 순서](docs/실행순서.md) |
| 샘플 전달, 데이터마트 등록, 서비스 API, 관리자 SSO 연결 | [컨소시엄 연동](docs/컨소시엄-연동.md) |

## Docker 실행 순서

Docker Engine, Docker Compose, Bash, curl을 준비합니다. 아래 두 절차는 각각 저장소 루트에서 시작합니다. GitHub 웹 업로드본을 처음 설치할 때는 먼저 [셸 스크립트 실행 권한](docs/실행순서.md)을 복구합니다.

### 1. 충북 챗봇·관리자 웹 전체 기동

1. `llm/`에서 공통 인프라와 충북 테넌트의 환경 파일을 준비합니다.

   ```bash
   cd llm
   umask 077
   cp -n .env.common.example .env.common.local
   cp -n .env.chungbuk.example .env.chungbuk.local
   ```

   두 파일의 PostgreSQL·RustFS 접속 값을 일치시키고, 충북 환경 파일에 Redis 비밀번호, JWT·서비스 키, 생성·임베딩 모델 주소와 모델명을 입력합니다. 승인된 충북 프롬프트는 `SMARTCITY_PROMPT_HOST_DIR/chungbuk-do/` 아래에 배치합니다. 관리자 로그인에는 포털 SSO 설정이 필요합니다. [환경값과 프롬프트 준비](docs/실행순서.md)

2. 공통 PostgreSQL과 RustFS를 기동합니다. 두 서비스가 `healthy`이고 마지막 명령이 초기화 컨테이너의 종료 코드 `0`을 출력하면 다음 단계로 진행합니다.

   ```bash
   bash scripts/compose/common-infra.sh up
   bash scripts/compose/common-infra.sh ps
   docker wait sc-common-infra-postgres-init-1
   ```

3. 충북 저장소 초기화 → 앱 DB 마이그레이션 → 웹·API·워커 기동 → 상태 확인 순서로 실행합니다.

   ```bash
   bash scripts/compose/tenant.sh bootstrap chungbuk
   bash scripts/compose/tenant.sh migrate chungbuk
   bash scripts/compose/tenant.sh up chungbuk
   bash scripts/compose/tenant.sh health chungbuk
   ```

   기본 접속 주소는 챗봇 게이트웨이 `http://localhost:8180`, 관리자 웹 `http://localhost:3001/login`입니다. `health`에서 게이트웨이, Chat API, Admin API 경로가 모두 HTTP 200인지 확인합니다.

### 2. 충북 데이터마트 연동 예시 기동

1. 서비스 백엔드가 분석 결과를 자연어로 조회하는 예시는 전용 Compose 디렉터리에서 실행합니다.

   ```bash
   cd llm/examples/datamart
   umask 077
   cp -n .env.example .env
   ```

2. `.env`에 앱 DB·Redis 비밀번호와 인증 키, 외부 데이터마트의 읽기 전용 접속 정보, 생성·임베딩 모델 주소와 이름, 관리자 SSO 설정을 입력합니다. `MODEL_STATUS_DIR`에는 모델 운영 도구가 `model-status.json`을 기록하는 디렉터리, `SMARTCITY_PROMPT_HOST_DIR`에는 충북 프롬프트의 상위 디렉터리를 지정합니다. 1번과 동시에 실행하면 두 게이트웨이의 기본 포트가 겹치므로 예시의 `LLM_PORT`와 로그인 콜백·복귀 주소를 함께 변경합니다. [데이터마트 환경 설정](examples/datamart/README.md)

3. 이미지를 빌드해 기동하고 게이트웨이를 통해 API 준비 상태를 확인합니다. 아래 주소는 기본 포트 기준입니다.

   ```bash
   docker compose up -d --build
   docker compose ps -a
   curl -fsS http://127.0.0.1:8180/health
   ```

   `admin-migrate`, `catalog-grant`, `qdrant-init`은 초기화 후 종료 코드 `0`이면 정상입니다. 실제 답변은 관리자가 분석 결과 테이블을 등록한 뒤 서비스 키로 `POST /api/rag/query`를 호출해 확인합니다. [테이블 등록과 질의 예시](examples/datamart/README.md)

## 시스템 구조

충북도와 제천시는 아래 구성을 각각 운영합니다. 사용자의 질문은 질의 큐로, 관리자가 등록한 문서는 적재 큐로 전달됩니다. 두 워커는 같은 테넌트의 문서 색인을 사용합니다.

```mermaid
flowchart TB
    chat["챗봇 웹"] --> gateway["게이트웨이"]
    gateway --> chatApi["대화 API"]
    admin["관리자 웹"] --> adminApi["관리자 API"]
    chatApi --> queryQueue["Redis · 질의 큐"]
    adminApi --> ingestQueue["Redis · 적재 큐"]
    queryQueue --> rag["질의 워커 · rag-worker"]
    ingestQueue --> ingest["문서 적재 워커 · ingest-worker"]

    rag -->|문서 검색| index[("Qdrant · 문서 색인")]
    ingest -->|검색 벡터 저장| index
    ingest -->|원본 저장| files[("RustFS · 테넌트 버킷")]
    ingest -->|문서·청크 정보 저장| appDb[("PostgreSQL · 테넌트 DB")]
    rag -->|답변 생성| model["언어 모델"]
    rag -->|충북 분석 결과 조회| mart[("컨소시엄 데이터마트")]
```

질의 워커는 테넌트 ID에 따라 충북도 또는 제천시의 질의 흐름을 선택합니다. 충북도는 관리자가 등록한 데이터마트 테이블도 읽을 수 있습니다. [충북도 질의 흐름](backend/rag-worker/app/graphs/chungbuk_do.py) · [제천시 질의 흐름](backend/rag-worker/app/graphs/jecheon_si.py)

## 폴더 구조

저장소의 `llm/` 아래에 웹 화면, API와 워커, 테넌트 환경 설정, 배포·운영 도구가 있습니다.

```text
llm/
├── frontend/
│   ├── apps/
│   │   ├── chatbot/          사용자 챗봇 웹
│   │   └── admin/            관리자 웹
│   └── packages/chat-sdk/    웹에서 사용하는 대화 API 클라이언트
├── gateway/                  웹·API 요청을 전달하는 Nginx 설정
├── backend/
│   ├── chat-api/             대화·질의 API
│   ├── admin-api/            관리자 인증, 문서·데이터소스 등록
│   ├── rag-worker/
│   │   └── app/graphs/       충북도·제천시 질의 흐름
│   ├── ingest-worker/        문서 파싱·청크 생성·색인 적재
│   └── common/               공통 스키마, 인증, 작업 큐
├── etc/smartcity/
│   ├── common/               공통 인프라 환경 파일 예시
│   ├── chungbuk/             충북도 개발·운영 환경 파일 예시
│   └── jecheon/              제천시 개발·운영 환경 파일 예시
├── engines/                  모델 서버 기동 스크립트
├── models/                   모델 종류별 배치 경로
├── infra/                    저장소 초기화, 모델 서빙·모니터링 설정
├── monitoring/               Alertmanager 경보 설정과 알림 양식
├── scripts/
│   ├── compose/              공통 인프라·테넌트별 기동 스크립트
│   └── modelops/             모델 등록·배포·롤백 도구
├── docker-compose*.yml       앱, 저장소, 모델 게이트웨이 등 스택별 구성
├── examples/datamart/        컨소시엄 데이터마트 연동 예시
└── docs/                     실행 순서와 컨소시엄 연동 안내
```

## 서비스 구성

| 경로 | 역할 |
| --- | --- |
| `frontend/apps/chatbot`, `frontend/apps/admin` | 사용자 대화 화면과 관리자 웹. 관리자는 문서·데이터소스와 데이터마트 조회 대상을 등록합니다. |
| `gateway/`, `backend/chat-api/`, `backend/admin-api/` | 요청 라우팅, 대화·질의 API, 관리자 인증과 등록 API를 제공합니다. |
| `backend/ingest-worker/` | 문서를 파싱·정제하고 청크를 생성합니다. 적재 시 원본을 RustFS에, 문서 메타데이터를 PostgreSQL에, 검색 벡터를 Qdrant에 저장합니다. CSV·XLSX는 별도의 정형 데이터 적재 작업이 처리합니다. |
| `backend/rag-worker/`, `backend/common/` | 테넌트별 질의 워크플로와 프롬프트 공급 연동, 검색 증강 생성(RAG), 자연어 데이터마트 질의(NL2SQL), 공통 스키마·인증·작업 큐 코드를 제공합니다. |
| `engines/`, `models/`, `infra/model-lb/` | 생성·임베딩·리랭킹·가드 모델의 서빙 도구, 모델 배치 경로와 모델 게이트웨이 설정입니다. 가중치와 토크나이저는 공급처의 배포 조건에 따라 별도로 준비합니다. |
| `infra/`, `monitoring/`, `scripts/compose/` | 저장소 초기화, Langfuse 프롬프트·트레이스 관리, MLflow 모델 관리, Prometheus·Grafana·Loki 관측과 스택별 실행을 지원합니다. |

### 구성요소별 구조도

| 구분 | 상세 문서 |
| --- | --- |
| API와 공통 모듈 | [대화 API](backend/chat-api/README.md) · [관리자 API](backend/admin-api/README.md) · [공통 모듈](backend/common/README.md) |
| 질의와 적재 | [질의 워커](backend/rag-worker/README.md) · [문서 적재 워커](backend/ingest-worker/README.md) · [데이터마트 연동 예시](examples/datamart/README.md) |
| 웹과 게이트웨이 | [챗봇 웹](frontend/apps/chatbot/README.md) · [관리자 웹](frontend/apps/admin/README.md) · [대화 SDK](frontend/packages/chat-sdk/README.md) · [게이트웨이](gateway/README.md) |
| 모델 서빙 | [모델 파일](models/README.md) · [GPU 엔진](engines/README.md) · [모델 요청 분산](infra/model-lb/README.md) |
| 구성과 운영 | [테넌트 기동](scripts/compose/README.md) · [MLflow 레지스트리](infra/mlflow/README.md) · [모델 등록·배포](scripts/modelops/README.md) · [Langfuse 실행 기록](infra/langfuse/README.md) · [서비스 지표와 로그](infra/observability/README.md) |

## 충북도와 제천시

전체 구성에서 두 테넌트는 공통 PostgreSQL 서버와 RustFS를 사용합니다. PostgreSQL 데이터베이스, RustFS 버킷과 객체 키 접두사, 애플리케이션 네트워크는 테넌트별로 구분합니다. 각 테넌트의 Redis와 Qdrant는 별도 인스턴스이며, API와 워커는 같은 테넌트의 큐를 사용합니다.

| 환경 예시 | 충북도 | 제천시 |
| --- | --- | --- |
| 테넌트 ID | `chungbuk-do` | `jecheon-si` |
| 앱 데이터베이스 | `sc_chungbuk_db` | `sc_jecheon_db` |
| 앱 네트워크 | `sc-chungbuk-net` | `sc-jecheon-net` |
| RustFS 버킷 / 접두사 | `sc-chungbuk-documents` / `chungbuk-do/` | `sc-jecheon-documents` / `jecheon-si/` |
| 질의 큐 / 적재 큐 | `rag.chungbuk-do` / `ingest.chungbuk-do` | `rag.jecheon-si` / `ingest.jecheon-si` |
| 로컬 게이트웨이 / 관리자 웹 포트 | `8180` / `3001` | `9180` / `3101` |

컨소시엄의 PostgreSQL `datamart`에는 분석 결과가 있습니다. LLM의 앱 데이터베이스에는 테넌트의 세션·문서 및 조회 대상 카탈로그가 있습니다. 결과 테이블을 등록하면 RAG 워커가 질문에 맞는 테이블을 선택해 데이터마트에서 직접 읽습니다. [데이터마트 등록과 질의](docs/컨소시엄-연동.md)

## 소스 및 배포 범위

공유 코드에는 [저장소 라이선스](../LICENSE)가 적용됩니다. 동봉 글꼴에는 [SIL Open Font License](backend/chat-api/app/assets/fonts/OFL.txt)가 적용됩니다. 전체 서비스의 애플리케이션·엔진·배포·운영 소스를 제공합니다. 운영 프롬프트 본문, 모델 파일, 운영 데이터와 인증정보는 설치 환경에서 별도로 공급합니다. 내부 시험 코드와 자동 검증 시나리오는 제공 범위에서 제외합니다. 재배포 가능한 입력 예제와 출처는 저장소 루트의 [샘플 데이터](../samples/)에서 관리합니다.

### 외부 프롬프트와 셸 실행 권한

충북도와 제천시는 각 테넌트에 승인된 프롬프트를 사용합니다. 파일 배치, Langfuse 연결, GitHub 웹 업로드 후 실행 파일의 권한 복구 절차는 [실행 순서](docs/실행순서.md)에 있습니다.
