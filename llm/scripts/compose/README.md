# Docker Compose 운영 스크립트

이 문서의 경로와 명령은 저장소의 `llm/`를 기준으로 합니다. 각 스크립트는 공통 서비스 또는 특정 테넌트의 Docker Compose 프로젝트를 관리합니다.

공통 인프라는 한 번 기동하고 앱 인프라와 애플리케이션은 테넌트별로 기동합니다. 명령의 `--env-file`로 해당 환경의 설정을 지정합니다.

## 테넌트 기동 순서

```mermaid
flowchart TB
    common["공통 PostgreSQL·RustFS 기동"] --> cb["충북 환경 파일 선택"]
    common --> jc["제천 환경 파일 선택"]
    cb --> bootstrap["tenant.sh bootstrap"]
    jc --> bootstrap
    bootstrap --> storage["해당 지역의 Redis·Qdrant 기동 및 버킷·컬렉션 준비"]
    storage --> migrate["tenant.sh migrate · 앱 DB 스키마 적용"]
    migrate --> up["tenant.sh up · 게이트웨이·웹·API·워커 기동"]
```

`bootstrap`, `migrate`, `up`은 선택한 테넌트마다 순서대로 호출하는 명령입니다.

## 운영 스크립트

| 스크립트 | Compose 파일 | 프로젝트 이름 | 용도 |
| --- | --- | --- | --- |
| `common-infra.sh` | `docker-compose.common-infra.yml` | `sc-common-infra` | 공통 Postgres, RustFS |
| `langfuse.sh` | `docker-compose.langfuse.yml` | `sc-langfuse` | Langfuse web/worker와 backing services |
| `o11y.sh` | `docker-compose.observability.yml` | `sc-o11y` | Prometheus, Grafana, Loki, exporters |
| `langfuse-tenant-bootstrap.py` | n/a | n/a | Shared Langfuse 안에 tenant별 project/API key bootstrap |
| `tenant.sh` | `docker-compose.app-infra.yml` | `sc-<tenant>-app-infra` | Tenant별 Redis, Qdrant |
| `tenant.sh` | `docker-compose.app.yml` | `sc-<tenant>-app` | Tenant별 gateway, admin-ui, APIs, workers |
| `mlflow.sh` | `docker-compose.mlflow.yml` | `mlflow` | MLflow Model Registry와 metadata 관리 |
| `app.sh` | `docker-compose.app.yml` | `app` | 구형 단일 app wrapper. 신규 tenant 배포에서는 `tenant.sh` 사용 |

## 환경 파일

테넌트와 공통 인프라의 환경 파일 예시는 `etc/smartcity/` 아래에 있습니다.

| 구분 | 로컬 | 개발 | 운영 |
| --- | --- | --- | --- |
| common | `etc/smartcity/common/.env.local` | `etc/smartcity/common/.env.dev` | `etc/smartcity/common/.env.production` |
| chungbuk | `etc/smartcity/chungbuk/.env.local` | `etc/smartcity/chungbuk/.env.dev` | `etc/smartcity/chungbuk/.env.production` |
| jecheon | `etc/smartcity/jecheon/.env.local` | `etc/smartcity/jecheon/.env.dev` | `etc/smartcity/jecheon/.env.production` |

공개본에는 환경 예시만 포함합니다. 개발 또는 운영에 필요한 설정 파일은 해당 환경의 예시를 복사해 별도로 작성합니다.

운영에서 `--env-file`을 생략하면 `/etc/smartcity/<구분>/.env.production`을 읽습니다. 저장소 안의 파일을 바로 쓰려면 `--env-file etc/smartcity/<구분>/.env.production`을 명시합니다. 스크립트는 자신의 위치에서 프로젝트 루트를 계산하므로 기존 개발자 홈 경로로 변경할 필요가 없습니다. 컨테이너 내부 `/app` 경로도 유지합니다.

모델 로드밸런서는 `docker-compose.model-lb.yml`로 별도 기동합니다. [로드밸런서 안내](../../infra/model-lb/README.md)와 [MLflow·GPU 운영 이관](../modelops/PRODUCTION.md)에 환경파일, 필수 입력값과 실행 순서가 있습니다.

폐쇄망 운영에서는 [전체 이미지 빌드·반입 안내](../../infra/scripts/OFFLINE.md)를 따릅니다. 외부에서 전체 스택을 빌드·저장하고 운영에서는 load 후 스택별 번들 override를 지정해 `docker compose up -d`로 실행합니다. 기본 wrapper의 `up`만 사용하면 이 이미지 고정 설정이 적용되지 않습니다.

Langfuse/o11y를 사용할 때는 해당 루트 예시를 로컬 파일로 복사한 후 필수 자격 증명을 설정합니다. 별도 stage env를 분리하려면 `etc/smartcity/langfuse/.env.local`, `etc/smartcity/o11y/.env.local` 같은 파일을 만들고 `--env-file`로 명시합니다.

운영 o11y는 `etc/smartcity/o11y/.env.production.example`을 `/etc/smartcity/o11y/.env.production`으로 준비합니다. 이 템플릿의 `PROMETHEUS_CONFIG_FILE`은 운영 GPU 두 대를 수집하는 별도 설정을 선택하며, 기본 개발 Prometheus 설정은 유지됩니다.

## 충북 테넌트 로컬 기동

전체 준비물과 프롬프트 배치 절차는 [실행 순서](../../docs/실행순서.md)에 있습니다. 다음 명령은 충북 환경 파일을 사용하는 예시입니다.

```bash
scripts/compose/common-infra.sh up --stage local --env-file etc/smartcity/common/.env.local
scripts/compose/langfuse.sh up --stage local
scripts/compose/o11y.sh up --stage local

scripts/compose/tenant.sh bootstrap chungbuk --stage local --env-file etc/smartcity/chungbuk/.env.local
scripts/compose/tenant.sh migrate chungbuk --stage local --env-file etc/smartcity/chungbuk/.env.local
scripts/compose/tenant.sh up chungbuk --stage local --env-file etc/smartcity/chungbuk/.env.local
```

제천 tenant는 같은 순서에서 `chungbuk`을 `jecheon`으로 바꾸고 env 파일을 `etc/smartcity/jecheon/.env.local`로 지정합니다.

## 공통 인프라

```bash
scripts/compose/common-infra.sh up --stage local --env-file etc/smartcity/common/.env.local
scripts/compose/common-infra.sh config --stage local --env-file etc/smartcity/common/.env.local
scripts/compose/common-infra.sh validate-env --stage production --env-file etc/smartcity/common/.env.production
scripts/compose/common-infra.sh logs postgres
```

관리자 로그인은 충북 중앙 SSO(OIDC)를 사용하므로 Keycloak을 띄우지 않습니다. tenant env의 `ADMIN_API_SSO_ISSUER_URL`, `SSO_CLIENT_ID`, `SSO_CLIENT_SECRET`, `SSO_AUDIENCE`를 포털이 발급한 값으로 채웁니다. client secret은 파일에 두지 않고 배포 환경에서 주입합니다.

IP 기반 설치에서는 테넌트 환경의 `PUBLIC_SERVER_HOST`, `ADMIN_UI_PUBLIC_ORIGIN`으로 redirect URL을 정합니다. 관리자 웹의 주소 예시로 충북은 `http://model-gateway.example.invalid:3001`, 제천은 `http://model-gateway.example.invalid:3101`을 사용합니다. 이 redirect URL(callback, backchannel logout)은 포털에 미리 등록되어 있어야 합니다.

## 테넌트 애플리케이션

```bash
scripts/compose/tenant.sh up chungbuk --stage local --env-file etc/smartcity/chungbuk/.env.local
scripts/compose/tenant.sh config chungbuk --stage local --env-file etc/smartcity/chungbuk/.env.local
scripts/compose/tenant.sh migrate chungbuk --stage local --env-file etc/smartcity/chungbuk/.env.local
scripts/compose/tenant.sh bootstrap chungbuk --stage local --env-file etc/smartcity/chungbuk/.env.local
scripts/compose/tenant.sh health chungbuk --stage local --env-file etc/smartcity/chungbuk/.env.local
scripts/compose/tenant.sh logs chungbuk rag-worker
```

`tenant.sh up`은 tenant app-infra를 먼저 올리고 Redis/Qdrant healthcheck 통과를 최대 120초 기다린 뒤 app을 올립니다. `tenant.sh down`은 app을 먼저 내리고 app-infra를 내립니다.

`tenant.sh bootstrap`도 tenant app-infra를 먼저 기동하고 healthcheck 통과를 기다린 뒤, tenant object storage bucket과 Qdrant collection을 idempotent하게 준비합니다. object storage는 tenant prefix 아래 `.bootstrap/storage-check.txt`를 write/read/delete 하여 bucket 권한과 prefix 접근을 함께 검증합니다.

app과 app-infra는 별도 Compose 프로젝트이므로 `run ingest-worker`만으로 Redis/Qdrant가 시작되지 않습니다. 버킷 검증이 성공해도 tenant 네트워크의 `qdrant` DNS가 준비됐다는 뜻은 아닙니다. 인프라 준비가 실패하면 bootstrap/app 기동을 중단하고 Redis/Qdrant 상태와 최근 로그를 출력합니다.

`tenant.sh health`는 컨테이너 상태와 게이트웨이·Chat API·Admin API의 HTTP 상태를 확인합니다.

### SGuard 외부 API

`rag-worker`는 사용자 질문을 메인 LLM에 전달하기 전에 SGuard JailbreakFilter의 `safe` / `unsafe` 판정을 확인할 수 있습니다. 사용하는 tenant env 파일에 다음 설정을 넣습니다.

```dotenv
SGUARD_ENABLED=true
SGUARD_BASE_URL=http://guard.example.invalid:18204/v1
SGUARD_MODEL=jailbreak-model
SGUARD_TIMEOUT=10
SGUARD_UNSAFE_THRESHOLD=0.6
SGUARD_FAIL_OPEN=true
```

`SGUARD_BASE_URL`은 `/v1`까지 지정합니다. worker는 여기에 `/chat/completions`를 붙여 호출합니다. `SGUARD_MODEL`은 서버의 `/v1/models`가 반환하는 모델 `id`와 같아야 합니다. 현재 provider는 인증 없이 호출하며, SGuard의 `safe` / `unsafe` 출력과 선택적인 logprobs를 처리합니다.

```bash
curl --connect-timeout 5 --max-time 10 http://guard.example.invalid:18204/v1/models
```

앱 실행 호스트와 rag-worker 컨테이너에서 모두 서버에 접근할 수 있어야 합니다. `SGUARD_FAIL_OPEN=true`는 API 오류나 시간 초과 시 질문을 통과시키고 경고를 기록합니다. 오류 시 차단하려면 `false`로 지정합니다. 답변의 개인정보 마스킹은 별도 `PII_FILTER_ENABLED` 설정을 사용합니다.

환경변수 변경은 컨테이너 재생성으로 적용합니다. 충북 로컬 예시는 다음과 같습니다. `restart`만으로는 변경한 환경변수가 반영되지 않습니다.

```bash
docker compose --project-name sc-chungbuk-app \
  --env-file etc/smartcity/common/.env.local \
  --env-file etc/smartcity/chungbuk/.env.local \
  -f docker-compose.app.yml \
  up -d --no-deps --force-recreate rag-worker
```

제천은 project name을 `sc-jecheon-app`, tenant env 파일을 `etc/smartcity/jecheon/.env.local`로 변경합니다. 별도 Compose override를 사용하는 설치라면 해당 `-f` 파일도 함께 지정합니다.

### 문서 스키마 전환

`reset-documents`는 문서 스키마 전환 때만 사용하는 일회성 도구입니다. 기본 실행은 PostgreSQL 문서·청크, Qdrant point, RustFS object, Redis/Celery 잔여 상태의 수량만 출력합니다.

```bash
scripts/compose/tenant.sh reset-documents chungbuk \
  --stage local \
  --env-file etc/smartcity/chungbuk/.env.dev
```

실제 삭제 전에는 `admin-api`, `chat-api`, `ingest-worker`, `rag-worker`를 중지해야 합니다. `--apply`는 대상 host와 삭제 직전 수량을 모두 다시 비교하며, 하나라도 다르면 중단합니다.

```bash
scripts/compose/tenant.sh reset-documents chungbuk \
  --stage local \
  --env-file etc/smartcity/chungbuk/.env.dev \
  --apply \
  --expected-host "${EXPECTED_HOST:?점검 대상 호스트명}" \
  --expected-documents "${EXPECTED_DOCUMENTS:?사전 집계값}" \
  --expected-chunks "${EXPECTED_CHUNKS:?사전 집계값}" \
  --expected-qdrant-points "${EXPECTED_QDRANT_POINTS:?사전 집계값}" \
  --expected-rustfs-objects "${EXPECTED_RUSTFS_OBJECTS:?사전 집계값}" \
  --confirm DELETE-chungbuk-do-DOCUMENTS \
  --no-backup-acknowledged
```

이 도구는 백업을 만들지 않는다. 원본 복구가 필요하면 별도로 백업한 뒤 실행한다. 삭제 범위는 해당 tenant의 `ingest.documents`·`ingest.chunks`, 연결이 끊기는 메시지의 첨부 참조, 연결된 data source의 문서 수, 전용 Qdrant collection, RustFS bucket/prefix object, 대화 첨부 job binding과 전용 ingest queue다. 작업 종류를 구분할 수 없는 전역 `task:progress:*`, `celery-task-meta-*`는 다른 RAG 상태를 지우지 않기 위해 유지한다. Keycloak, 관리자·조직, 대화 본문, 감사·운영 설정은 삭제하지 않는다.

## 환경변수 옵션

공통 네트워크 이름은 `COMMON_NETWORK_NAME`으로 설정합니다.

```bash
COMMON_NETWORK_NAME=sc-common-net scripts/compose/tenant.sh up chungbuk --stage local --env-file etc/smartcity/chungbuk/.env.local
```

출력할 로그 줄 수는 `TAIL`로 설정합니다.

```bash
TAIL=300 scripts/compose/tenant.sh logs chungbuk chat-api
```
