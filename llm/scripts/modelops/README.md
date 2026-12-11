# LLM 모델 등록·관리·배포

모델과 버전, 설명, tag는 기존 MLflow Model Registry 웹 화면에서 관리한다. 버전 상세의 **이 버전 배포** 버튼으로 서버 배포를 요청할 수 있다. 모델 서버에서 배포 에이전트를 한 번 시작하면, 이후에는 웹에서 버전을 선택하고 배포 결과를 확인한다. 실제 모델 파일은 모델 서버에 미리 준비한다.

## 모델 버전의 등록과 배포

```mermaid
flowchart TB
    model["모델 서버의 파일과 메타데이터"] --> reg["등록 스크립트"]
    reg --> registry["MLflow에 모델·버전 등록"]
    registry --> request["운영자가 언어 모델 버전을 선택해 배포 요청"]
    request --> agent["대상 서버의 에이전트가 요청 확인"]
    agent --> deploy["deploy_model.py로 선택 버전 적용"]
    deploy --> status["에이전트가 배포 상태를 MLflow에 기록"]
```

| 작업 | 실행 위치 |
| --- | --- |
| 모델·버전 조회 및 Registry 등록, 설명·tag 관리 | MLflow Registry 웹 화면 |
| 서버 모델 디렉터리와 배포용 metadata를 포함한 버전 등록 | 서버의 `register_engine_models.py` |
| 배포 대상과 metadata 확인 | MLflow Registry 또는 `resolve_model_alias.py` |
| 특정 버전 서비스 적용 | MLflow 버전 상세의 배포 버튼 → 서버 에이전트 → `deploy_model.py` |
| 특정 버전으로 복구 | 과거 버전의 배포 버튼 또는 서버의 `rollback_model.py` |

서비스는 `llm-model`이라는 고정된 API 모델명을 사용한다. Gemma, Qwen, Llama 등 서로 다른 LLM 가중치는 `llm-model`의 Model Version으로 등록하고, 배포할 버전을 선택한다. 실제 가중치는 모델 서버에 있어야 하며 MLflow에는 로컬 경로와 참조 artifact를 저장한다.

**MLflow·chat-api와 GPU가 서로 다른 서버인 운영 환경은 [분리 운영 이관 절차](PRODUCTION.md)를 따른다.** 관리 서버에서 모델 경로를 검사하지 않고 manifest의 GPU 경로를 등록하며, GPU 에이전트의 상태를 MLflow로 전달한다. 기존 단일 서버 방식은 기본값으로 유지한다.

## Registry 기동과 버전 등록

MLflow와 PostgreSQL 드라이버(`psycopg2`, `psycopg`)는 이미지 빌드 시 설치한다. 통합 기동 스크립트는 서버를 띄운 뒤 같은 이미지의 일회성 컨테이너에서 서버 준비를 기다리고 모델을 등록한다. 호스트에는 Docker Compose만 있으면 되며, Python·Conda 환경에 `mlflow`를 설치할 필요가 없다. 컨테이너 시작 시 패키지를 설치하지 않는다.

아래 명령은 모델 서버에 배치한 `llm/`에서 실행한다. 개발 환경 파일 `etc/smartcity/mlflow/.env.dev`는 같은 디렉터리의 `.env.dev.example`을 복사해 작성한다.

```bash
# 최초 준비 또는 의존성 변경 시
scripts/compose/mlflow.sh build --stage local --env-file etc/smartcity/mlflow/.env.dev mlflow-server

# 서버 기동/새 이미지 적용 → 서버 준비 대기 → 모델 등록
scripts/modelops/mlflow_up_with_engine_models.sh up \
  --stage local \
  --env-file etc/smartcity/mlflow/.env.dev
export MLFLOW_TRACKING_URI=http://localhost:15000
```

최초 실행 시 이미지가 없으면 Compose가 빌드한다. `infra/mlflow/requirements.txt` 등 이미지 구성을 변경했을 때는 위 `build` 명령을 다시 실행한다. `restart`만으로는 새 이미지가 적용되지 않는다. 이미 이미지가 준비되어 있으면 통합 기동 명령만 실행하면 된다.

등록 컨테이너는 Docker 네트워크의 `http://mlflow-server:5000`에 접속한다. 브라우저 접속 주소인 `MLFLOW_TRACKING_URI`와 별개이며, 등록 대상을 바꿔야 하면 `MLFLOW_REGISTRATION_TRACKING_URI`를 지정한다. 준비 대기 시간은 `MLFLOW_HEALTH_TIMEOUT_SECONDS`로 설정한다(기본 120초). 등록에 실패하면 통합 스크립트도 실패 코드로 종료하고, 서버는 유지한다. 등록 컨테이너는 실행 후 삭제된다.

MLflow 3.5+는 요청의 Host 헤더를 검사하므로 Compose의 `MLFLOW_SERVER_ALLOWED_HOSTS` 기본값에 내부 서비스 이름 `mlflow-server`가 포함된다. 이 환경변수를 직접 지정하면 `mlflow-server:5000`과 실제 브라우저 접속 호스트를 포함한다([공식 설정 문서](https://mlflow.org/docs/latest/self-hosting/security/network/)).

웹에서 버전 삭제·tag·설명·alias 변경을 하려면 브라우저 접속 주소의 Origin도 허용해야 한다. Compose는 `MLFLOW_SERVER_CORS_ALLOWED_ORIGINS`를 서버에 전달하며 기본값은 `http://localhost:${MLFLOW_PORT:-15000}`이다. 다른 IP·도메인·HTTPS로 접속하면 환경 파일에 정확한 `scheme://host:port`를 지정한다. 여러 주소는 쉼표로 구분하고, `/#/models` 같은 경로는 포함하지 않는다. localhost 접속은 MLflow의 기본 허용을 유지한다.

`Cross-origin request blocked`로 웹 삭제·수정이 실패하면 이 값을 확인하고, 변경 후 아래 명령으로 서버 컨테이너를 재생성한다. 이미지 재빌드는 필요하지 않으며, `restart`만으로는 변경한 환경변수가 반영되지 않는다.

```bash
scripts/compose/mlflow.sh up --stage local --env-file etc/smartcity/mlflow/.env.dev mlflow-server
```

프로젝트와 `MODEL_ROOT`를 컨테이너에 읽기 전용으로 mount하고 호스트의 절대 경로를 유지한다. 따라서 MLflow의 `artifact_path`에는 실제 모델 서버 경로가 기록된다. 외부 모델 디렉터리는 환경 파일에 `MODEL_ROOT=/srv/models`처럼 지정한다. manifest에서 참조하는 모델도 프로젝트 또는 `MODEL_ROOT` 아래에 두어야 한다. `MLFLOW_MODEL_VERSIONS_MANIFEST`로 지정한 manifest 파일은 별도로 mount하므로 프로젝트 밖에 둘 수 있다. 모델 가중치는 복사하거나 업로드하지 않고 작은 참조 artifact와 metadata만 저장한다.

재실행 시 같은 경로·양자화·runtime profile이면 기존 버전을 재사용한다. `MLFLOW_ENGINE_MODEL_FORCE_NEW_VERSION=true`이면 매번 새 버전을 만든다. 기본 로컬 모드는 폴더가 없으면 모델 이름만 등록하고 버전 등록을 건너뛴다. `MLFLOW_ENGINE_MODEL_FAIL_ON_MISSING=true`는 이 경우 오류로 종료한다. 파일을 준비하기 전에 참조 버전부터 등록하려면 `MLFLOW_ENGINE_MODEL_ALLOW_MISSING=true` 또는 Python의 `--allow-missing-artifacts`를 사용한다. 배포 시 GPU의 실제 디렉터리 검사는 유지한다. 서버만 기동하려면 기존 `scripts/compose/mlflow.sh up ...`을 사용한다.

이미 실행 중인 서버에 등록만 다시 수행할 수도 있다. 서버 재기동과 LLM 재시작은 하지 않는다. 이미지가 이미 준비되어 있어야 하며, 실행 시 빌드나 pull을 하지 않는다.

```bash
scripts/modelops/mlflow_register_engine_models.sh \
  --stage local --env-file etc/smartcity/mlflow/.env.dev
```

### Models 전용 화면

`production` alias가 이미 있으면 기동/재등록 과정에서 유지한다. 최초 등록 시 alias가 없을 때만 기본 서빙 버전에 자동 지정한다. manifest에 `production`이 명시되어 있어도 기존 운영 alias를 덮어쓰지 않는다. 운영 버전 전환은 배포 버튼 또는 배포 CLI로 수행한다.

MLflow 버전은 `3.18.0`으로 고정한다. 이미지 빌드 시 `infra/mlflow/models-only-ui`의 작은 UI 패치를 적용하며, 기존 모델 목록·모델 상세·버전 상세·버전 비교·설명·tag·alias 관리 화면은 유지한다.

- 접속 주소: `http://localhost:15000/#/models`. 루트 주소로 접속해도 이 화면으로 이동한다.
- 사이드바에는 Models만 표시한다. Home, Experiments, AI Registry/Prompts, AI Gateway, Settings, workflow 전환 메뉴와 Assistant 패널은 노출하지 않는다.
- 다른 UI 주소로 직접 접속하거나 브라우저 뒤로 가기로 이동해도 Models로 돌아온다. 버전 상세의 source Run ID는 텍스트로 유지하고 다른 화면으로 연결하지 않는다.
- 모델 등록에 사용하는 Tracking·Registry·artifact API와 기존 저장 데이터는 유지한다.

최초 적용에는 이미지 재빌드와 컨테이너 재생성이 필요하다.

```bash
scripts/compose/mlflow.sh build --stage local --env-file etc/smartcity/mlflow/.env.dev mlflow-server
scripts/compose/mlflow.sh up --stage local --env-file etc/smartcity/mlflow/.env.dev
```

기본값은 `MLFLOW_MODELS_ONLY_UI=true`다. 원래 MLflow UI를 복원하려면 환경 파일에 `MLFLOW_MODELS_ONLY_UI=false`를 지정하고 위 두 명령을 다시 실행한다. 이 값은 빌드 옵션이므로 `restart`만으로 변경되지 않는다. MLflow 버전을 올릴 때는 UI 패치와 Models 화면의 호환성을 함께 확인해야 하며, 설치 스크립트는 지원하지 않는 버전에서 빌드를 중단한다.

`infra/modelops/model-versions.example.json`을 참고해 서버에서 manifest를 준비한다. 예를 들어 다음 두 모델을 서로 다른 버전으로 관리할 수 있다. 경로와 모델명은 실제 준비한 파일에 맞춘다.

```json
{
  "versions": [
    {
      "model_kind": "llm",
      "registered_model_name": "llm-model",
      "artifact_path": "/srv/models/llm/gemma-model",
      "model_family": "gemma",
      "model_name": "gemma-model",
      "quantization": "FP16"
    },
    {
      "model_kind": "llm",
      "registered_model_name": "llm-model",
      "artifact_path": "/srv/models/llm/qwen-model",
      "model_family": "qwen",
      "model_name": "qwen-model",
      "quantization": "FP16"
    }
  ]
}
```

```bash
# 수동 Python 명령은 scripts/modelops/requirements.txt가 설치된 환경에서 실행
python3 scripts/modelops/register_engine_models.py \
  --model-root /srv/models \
  --versions-manifest /srv/config/model-versions.json \
  --no-discover-model-versions \
  --no-alias
```

`--no-alias`는 등록 과정에서 현재 운영 대상을 바꾸지 않도록 한다. 같은 경로·양자화·runtime profile의 버전이 이미 있으면 기존 metadata를 갱신하며, 별도 버전이 필요하면 `--force-new-version`을 사용한다. 실제 생성된 version 번호는 등록 결과와 MLflow Registry에서 확인한다.

배포용 주요 metadata는 다음과 같다. 웹에서 직접 등록한 버전도 배포 전에 필수 tag와 실제 서버 경로를 확인한다.

| 위치 | 필드 | 용도 |
| --- | --- | --- |
| Model Version tag | `artifact_path` | 배포할 서버의 실제 모델 디렉터리. 배포 시 필수 |
| Model 또는 Version tag | `model_kind=llm` | LLM 배포 대상 구분 |
| Model tag | `engine_script` | 기본 서빙 스크립트. 보통 `engines/llm-engine.sh` |
| Model tag | `default_port` | 기본 서비스 포트 |
| Version tag | `model_name`, `model_family`, `quantization`, `context_window` | 모델 식별 및 사양 관리 |
| Version tag | `registered_at`, `git_sha` | 등록 시각과 코드 이력 |
| Version tag | `override_engine_script`, `override_port` | 특정 버전의 스크립트·포트 예외 지정 |

`context_window`와 `quantization` 등의 사양 tag는 관리용 metadata다. 배포 스크립트는 모델 경로와 포트를 엔진에 전달하며, 나머지 실행 옵션은 `engines/llm-engine.sh`의 환경변수로 설정한다. 관리용 tag만 수정해서 엔진 옵션이 자동 변경되지는 않는다.

## 웹에서 배포

모델 서버에서 먼저 UI 이미지를 빌드하고 배포 에이전트를 시작한다. 에이전트는 Python 3.9 이상의 기본 라이브러리와 MLflow REST API를 사용하므로 호스트에 MLflow SDK를 설치할 필요가 없다. vLLM을 실행할 수 있는 기존 서빙 환경에서 시작하거나, 환경 파일에 `VLLM_BIN`의 절대 경로를 지정한다.

```bash
scripts/compose/mlflow.sh build --stage local --env-file etc/smartcity/mlflow/.env.dev mlflow-server
scripts/compose/mlflow.sh up --stage local --env-file etc/smartcity/mlflow/.env.dev mlflow-server

# 모델 파일과 vLLM이 있는 모델 서버에서 한 번 시작
scripts/modelops/deployment-agent.sh start --env-file etc/smartcity/mlflow/.env.dev
```

1. MLflow의 Models에서 `llm-model`과 배포할 버전을 연다.
2. 상단 배포 영역의 현재 운영 버전과 서비스 연결 상태를 확인한다.
3. **이 버전 배포 → 배포 요청**을 선택한다. 모델을 다시 불러오는 동안 서비스는 일시 중단된다.
4. 화면에 요청 대기 → 모델 전환 중 → 배포 완료/실패가 표시된다. 기동 확인에 성공한 뒤에만 `production` alias가 변경된다.

이전 버전을 다시 배포하면 해당 버전으로 복구한다. 실패 후에는 상태의 실패 원인을 확인하고 새 요청으로 다시 시도한다. 에이전트가 연결되지 않았거나 같은 버전의 요청이 대기/실행 중이면 배포 버튼이 비활성화된다. 기본 polling 주기는 3초다.

배포 요청은 MLflow 버전의 `smartcity.deploy.request.<UUID>` tag로 전달한다. 에이전트는 로컬 SQLite 큐에 요청을 기록하고 기존 배포 CLI를 REST client 모드로 실행한다. Webhook 수신 포트 없이 서버에서 MLflow로만 접속한다. `smartcity.deploy.agent`, `smartcity.deploy.status`와 요청 tag는 예약된 내부 정보이며, 기본 tag 표에서는 숨기고 배포 영역에 상태를 표시한다. 이 tag들을 직접 수정하지 않는다.

동일 요청 ID는 재실행하지 않으며, 결과 전송 실패 시에는 결과와 요청 tag 정리만 재시도한다. 재시작 중이던 요청은 로컬 배포 상태와 request ID로 완료 여부를 복구하고, 확인할 수 없으면 실패로 기록한다. 실패한 배포를 자동 재시도하거나 자동 롤백하지 않는다. 가중치 기동 실패 시 서비스 상태는 `unavailable`로 남으므로 기존 버전 재배포로 복구한다.

에이전트의 모델 경로는 `MODEL_ROOT`(기본 `llm/models/`) 내부 디렉터리로 제한한다. 엔진 스크립트는 `engines/llm-engine.sh`, 포트는 `MLFLOW_DEPLOYMENT_PORT`(기본 8110)로 고정하고 Registry metadata로 이를 우회할 수 없다. CLI 배포·롤백과 웹 배포는 같은 엔진 잠금을 사용한다. 운영 모델마다 실제 서빙 호스트에서 에이전트 하나만 실행한다.

```bash
scripts/modelops/deployment-agent.sh status --env-file etc/smartcity/mlflow/.env.dev
scripts/modelops/deployment-agent.sh logs --env-file etc/smartcity/mlflow/.env.dev
scripts/modelops/deployment-agent.sh stop --env-file etc/smartcity/mlflow/.env.dev
```

백그라운드 시작은 재부팅 후 자동 시작을 등록하지 않는다. 상시 운영은 같은 `deployment-agent.sh run --env-file ...` 명령을 해당 서빙 계정의 서비스 관리 도구로 관리한다. 중지 요청을 받으면 진행 중인 배포를 완료한 뒤 종료한다.

`infra/modelops/deployments.sqlite3`와 `deployment-logs/`는 커밋하지 않는 서버 실행 데이터다. DB는 요청 중복 실행 방지에 사용하므로 유지한다. `model-status.json`의 디렉터리는 agent·CLI·chat-api가 같은 경로를 사용해야 한다. 직접 실행할 때는 `model_deployment_agent.py --help`에서 경로·포트·시간 제한 옵션을 확인할 수 있다.

## 서버에서 수동 배포

모델 파일이 있고 vLLM을 실행할 수 있는 서버의 checkout에서 실행한다. 모델 엔진과 `rag-worker`가 사용하는 endpoint 및 API 모델명이 일치해야 한다.

```bash
python3 scripts/modelops/resolve_model_alias.py --name llm-model --version 3 --pretty
python3 scripts/modelops/deploy_model.py --name llm-model --version 3 --dry-run
python3 scripts/modelops/deploy_model.py --name llm-model --version 3
```

배포 스크립트는 모델 경로를 확인한 뒤 엔진을 재시작하고 `/v1/chat/completions`에 `ping` 요청으로 기동을 확인한다. 성공하면 `production` alias를 배포한 버전으로 변경한다. 엔진 재시작 또는 기동 확인이 실패하면 alias는 변경하지 않고 서비스 상태를 `unavailable`로 기록한다.

현재 `production` alias가 가리키는 버전을 다시 적용할 수도 있다.

```bash
python3 scripts/modelops/deploy_model.py --name llm-model --alias production
```

웹에서 metadata나 alias를 직접 수정하면 Registry 정보만 바뀐다. 실제 엔진 전환은 배포 버튼으로 요청하거나 위 수동 배포 명령으로 수행한다. 기본 **Promote model** 버튼은 등록 모델 간 버전 복사 기능이며 실제 vLLM 배포는 **이 버전 배포** 버튼을 사용한다.

## 서버에서 롤백

```bash
python3 scripts/modelops/rollback_model.py --name llm-model --version 1 --dry-run
python3 scripts/modelops/rollback_model.py --name llm-model --version 1 --reason incident
```

롤백도 지정한 모델 경로로 엔진을 재시작하고 기동을 확인한다. 성공한 후 `production` alias와 롤백 이력을 갱신한다.

배포와 롤백 중에는 `infra/modelops/model-status.json`을 갱신한다. chat-api가 같은 파일을 읽도록 mount되어 있어야 `/api/chat/health/readiness`에 상태가 반영된다. 별도 `--status-path`를 사용하면 chat-api의 `MODEL_STATUS_PATH`와 같은 파일을 지정한다.

기본 load timeout은 900초, 기동 확인 timeout은 600초다. 배포·롤백 모두 `--load-timeout-seconds`, `--smoke-timeout-seconds`로 조정할 수 있다. 운영 명령은 실제 서비스에 적용되므로 `--dry-run`으로 대상과 경로를 먼저 확인한다.
