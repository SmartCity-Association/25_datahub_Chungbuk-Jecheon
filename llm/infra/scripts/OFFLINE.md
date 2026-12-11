# WAS 폐쇄망 배포

외부 빌드 서버에서 이미지를 모두 준비해 반입하고, WAS에서는 `docker load` 후
`docker compose up -d`로 실행한다. 운영용 override에는 `build`가 없고 모든 서비스에
`pull_policy: never`가 적용된다. 이미지가 없으면 다운로드 대신 즉시 실패한다.
개발 환경은 기본 Compose의 빌드 설정을 사용한다.

아래 명령은 저장소의 `llm/`에서 실행한다. 예시는 `llm/`의 내용을 WAS의 `/opt/smartcity/app`에 배치한 경우이며, GPU 서버에는 각 서버의 모델·엔진 경로를 설정한다.

## 1. 외부 빌드 서버에서 전체 이미지 준비

먼저 WAS에서 `docker version --format '{{.Server.Os}}/{{.Server.Arch}}'`를 확인한다.
아래 `linux/amd64`는 WAS가 해당 플랫폼일 때 사용한다. 빌드 서버가 Mac이어도 운영 플랫폼을 지정한다.
빌드 서버에는 Python 3.9+, Docker BuildKit, Docker Compose 2.24.4+가 필요하다.
WAS에도 Docker Compose 2.24.4+와 Python 3.9+를 사전 설치한다.

WAS에 반입할 코드와 같은 소스에서 실행한다. 아래 명령은 실제 이미지를 빌드·다운로드하며
다운로드 가능한 외부망에서 실행해야 한다. 기존 번들을 덮어쓰지 않도록 비어 있는 출력 디렉터리를 지정한다.

```bash
bash infra/scripts/save-images.sh /tmp/smartcity-prod-20261110-1 linux/amd64 prod-20261110-1
```

포함 대상은 다음과 같다.

| 스택 | 포함 이미지 |
| --- | --- |
| tenant app | gateway, chatbot, admin-fe, chat-api, admin-api, rag-worker, ingest-worker, Flower |
| common-infra / app-infra | PostgreSQL, RustFS, Redis, Qdrant |
| model-lb | nginx |
| MLflow | MLflow UI/API, PostgreSQL |
| Langfuse | web/worker, ClickHouse, MinIO, Redis, PostgreSQL |
| o11y | Grafana, Prometheus, Loki, Alloy, OTel Collector, 각 exporter, 선택적 GPU DCGM exporter |

앱과 MLflow는 Dockerfile로 빌드하고 외부 이미지는 명시한 플랫폼으로 pull한다.
공통 의존 이미지는 한 번만 저장한다. 모든 이미지에 번들의 릴리스 태그를 붙여 고정하고,
실제 이미지 ID·플랫폼·원본 이미지 이름을 manifest에 기록한다.

chatbot/admin-fe는 충북·제천 각각 `NEXT_PUBLIC_TENANT_NAME`을 넣어 사전 빌드한다.
관리 UI의 API 경로는 `/api/admin`, 인증은 활성화된 프로필이다. 이와 다른 프런트엔드 빌드 설정을
사용하려면 빌드 프로필을 변경해 새 번들을 만든다. 브라우저용 `NEXT_PUBLIC_*` 설정은 운영에서
환경변수만 바꿔도 이미 빌드한 JS에 반영되지 않는다.

워커는 `OFFLINE_ASSETS=true`로 빌드한다. 현재 사용하는 `Qdrant/bm25` 파일을 두 워커에,
Docling의 PDF layout/table 모델을 ingest-worker에 포함한다. 빌드 과정에서 네트워크를 끈 별도
`RUN --network=none` 단계로 sparse encoding과 PDF 모델 초기화를 검사한다. 이 검사가 실패하면
번들 생성을 완료하지 않는다. 다른 sparse 모델이나 추가 문서 처리 모델을 활성화하면 그 파일도
사전 포함하도록 빌드 절차를 확장해야 한다.

번들 디렉터리 구조는 다음과 같다.

```text
smartcity-prod-20261110-1/
  images.tar
  images.env
  images.manifest.json
  SHA256SUMS
  compose/
    common-infra.yml
    app-infra.yml
    app-chungbuk.yml
    app-jecheon.yml
    mlflow.yml
    model-lb.yml
    langfuse.yml
    observability.yml
```

운영 비밀번호나 전체 Compose 환경을 번들에 저장하지 않는다. `images.env`에는 이미지 참조와
릴리스·플랫폼만 들어 있다. 실제 운영 환경파일은 별도로 준비한다. 번들은 큰 파일이므로
저장·반입·`docker load`용 디스크 공간을 확보한다.

## 2. 폐쇄망 WAS로 반입하고 load

코드와 `infra/` 설정 파일을 함께 반입한다. 이미지에 들어가지 않는 nginx 템플릿,
Prometheus/Grafana 설정, DB bootstrap SQL 등은 호스트에서 mount하므로 코드 체크아웃도 필요하다.
이미지와 코드가 같은 소스 버전인지 확인한다.

아래는 번들 전체를 `/opt/smartcity/app/infra/offline/prod-20261110-1`에 반입한 예시다.

```bash
cd /opt/smartcity/app
export BUNDLE=/opt/smartcity/app/infra/offline/prod-20261110-1
bash infra/scripts/offline-install.sh "$BUNDLE"
```

load는 체크섬·Docker 서버 플랫폼을 먼저 검사한 다음 이미지를 불러오고, 이미지 ID까지
검사한다. pull/build/컨테이너 시작/환경파일 생성은 하지 않는다. 기존 이미지를 다시 읽기만 하려면:

```bash
python3 infra/scripts/offline_bundle.py check "$BUNDLE"
```

## 3. 운영 환경파일 준비

[운영 이관 문서](../../scripts/modelops/PRODUCTION.md)의 환경파일 표를 따른다.
`/etc/smartcity/{common,chungbuk,jecheon,mlflow,model-lb,o11y,langfuse}/.env.production`을 준비하고,
운영 SSO·비밀번호·GPU 경로를 입력한다. Langfuse는 `.env.langfuse.example`에서 시작해 운영 값을 채운다.
GPU의 Python/vLLM, 모델 가중치와 MLflow 배포 에이전트는 [엔진 안내](../../engines/README.md)를 따른다.

`images.env`의 `MLFLOW_IMAGE`, `MLFLOW_POSTGRES_IMAGE`는 WAS의 MLflow 환경파일에,
`CHAT_API_IMAGE`는 tenant 환경파일에 병합한다. Compose override가 기동 이미지를 고정하며,
이 환경변수는 MLflow 모델 등록 같은 별도 도구가 같은 이미지를 사용하도록 맞추는 설정이다.
기존 운영 비밀번호를 번들의 이미지 설정으로 덮어쓰지 않는다.

최초 설치에서는 아래 네트워크를 한 번 준비한다. 이미 있는 경우 재생성하지 않는다.

```bash
for network in sc-common-net sc-chungbuk-net sc-jecheon-net; do
  if ! docker network inspect "$network" >/dev/null 2>&1; then
    docker network create "$network"
  fi
done
```

## 4. WAS에서 Compose up

항상 **기본 Compose 뒤에 해당 번들의 override**를 함께 지정한다. 아래 명령은
`/opt/smartcity/app`에서 실행하며 앞 단계의 `BUNDLE` 변수를 사용한다.
`--no-build --pull never`는 명령에서도 의도를 명시하는 추가 옵션이다.
override 자체가 빌드·pull을 막으므로 마지막을 `up -d`로만 써도 동일한 정책이 적용된다.

```bash
docker compose -p sc-common-infra --env-file /etc/smartcity/common/.env.production \
  -f docker-compose.common-infra.yml -f "$BUNDLE/compose/common-infra.yml" up -d --no-build --pull never

docker compose -p mlflow --env-file /etc/smartcity/mlflow/.env.production \
  -f docker-compose.mlflow.yml -f "$BUNDLE/compose/mlflow.yml" up -d --no-build --pull never

docker compose -p model-lb --env-file /etc/smartcity/model-lb/.env.production \
  -f docker-compose.model-lb.yml -f "$BUNDLE/compose/model-lb.yml" up -d --no-build --pull never

docker compose -p sc-langfuse --env-file /etc/smartcity/langfuse/.env.production \
  -f docker-compose.langfuse.yml -f "$BUNDLE/compose/langfuse.yml" up -d --no-build --pull never

docker compose -p sc-chungbuk-app-infra --env-file /etc/smartcity/chungbuk/.env.production \
  -f docker-compose.app-infra.yml -f "$BUNDLE/compose/app-infra.yml" up -d --no-build --pull never

docker compose -p sc-jecheon-app-infra --env-file /etc/smartcity/jecheon/.env.production \
  -f docker-compose.app-infra.yml -f "$BUNDLE/compose/app-infra.yml" up -d --no-build --pull never

docker compose -p sc-chungbuk-app \
  --env-file /etc/smartcity/common/.env.production --env-file /etc/smartcity/chungbuk/.env.production \
  -f docker-compose.app.yml -f "$BUNDLE/compose/app-chungbuk.yml" up -d --no-build --pull never

docker compose -p sc-jecheon-app \
  --env-file /etc/smartcity/common/.env.production --env-file /etc/smartcity/jecheon/.env.production \
  -f docker-compose.app.yml -f "$BUNDLE/compose/app-jecheon.yml" up -d --no-build --pull never

docker compose -p sc-o11y --env-file /etc/smartcity/o11y/.env.production \
  -f docker-compose.observability.yml -f "$BUNDLE/compose/observability.yml" up -d --no-build --pull never
```

운영 o11y에서 GPU profile은 활성화하지 않는다. DCGM exporter는 각 GPU 서버에서 별도 실행한다.
GPU 1만 먼저 쓰면 model-lb 환경파일의 `MODEL_GPU2_STATE=down`과 단일 서버 에이전트 설정을 적용한다.

기동 전 문법·이미지 목록만 확인할 때는 같은 명령에서 `up ...` 대신 `config --quiet` 또는
`config --images`를 사용한다. `config` 전체 출력에는 비밀번호가 포함될 수 있다.

최초 설치/스키마 변경 시 DB migration과 storage/Qdrant bootstrap은 별도로 필요하다.
이미지 빌드나 외부 다운로드는 필요 없으며, 앱과 같은 env/Compose override로 실행한다.
충북 예시는 다음과 같다. 제천은 project·env·override를 제천 것으로 바꾼다.

```bash
docker compose -p sc-chungbuk-app \
  --env-file /etc/smartcity/common/.env.production --env-file /etc/smartcity/chungbuk/.env.production \
  -f docker-compose.app.yml -f "$BUNDLE/compose/app-chungbuk.yml" \
  run --rm --no-deps --pull never chat-api alembic upgrade head

docker compose -p sc-chungbuk-app \
  --env-file /etc/smartcity/common/.env.production --env-file /etc/smartcity/chungbuk/.env.production \
  -f docker-compose.app.yml -f "$BUNDLE/compose/app-chungbuk.yml" \
  run --rm --no-deps --pull never admin-api alembic upgrade head

docker compose -p sc-chungbuk-app \
  --env-file /etc/smartcity/common/.env.production --env-file /etc/smartcity/chungbuk/.env.production \
  -f docker-compose.app.yml -f "$BUNDLE/compose/app-chungbuk.yml" \
  run --rm --no-deps --pull never ingest-worker python -m app.cli.bootstrap_storage

docker compose -p sc-chungbuk-app \
  --env-file /etc/smartcity/common/.env.production --env-file /etc/smartcity/chungbuk/.env.production \
  -f docker-compose.app.yml -f "$BUNDLE/compose/app-chungbuk.yml" \
  run --rm --no-deps --pull never ingest-worker python -m app.cli.bootstrap_qdrant
```

앱·인프라 재기동에도 동일한 override를 사용한다. 일반 `tenant.sh up`이나 기본 Compose만으로
기동하면 이 번들의 이미지 고정 설정이 적용되지 않는다. 코드 업데이트도 새 번들 준비 → 반입/load →
동일한 project name으로 새 override를 지정한 `up -d` 순서다. 데이터 볼륨을 삭제하지 않는다.

## 5. GPU 서버의 별도 반입 항목

이 번들은 WAS의 Docker 서비스를 준비한다. GPU 엔진은 현재 호스트의 `engines/*.sh`로 실행하므로
각 GPU 서버에는 Linux/Python/CUDA·vLLM 환경과 네 모델의 전체 가중치·tokenizer 파일을 별도로
반입해야 한다. 설치 경로를 확인한 후 `.env.gpu.production`에 입력한다. HF 토큰만 가져가거나
모델 ID만 지정하는 것으로는 폐쇄망에서 모델을 실행할 수 없다.

Docker 동작 기준: [Compose reset](https://docs.docker.com/reference/compose-file/merge/#reset-value),
[pull policy](https://docs.docker.com/reference/compose-file/services/#pull_policy).
Docling 모델 사전 준비 기준: [공식 offline 사용 안내](https://docling-project.github.io/docling/usage/advanced_options/).
