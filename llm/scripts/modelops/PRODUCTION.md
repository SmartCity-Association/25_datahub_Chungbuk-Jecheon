# MLflow·GPU 분리 운영 이관

관리 서버에는 MLflow·전용 PostgreSQL·chat-api를, GPU 서버에는 기존 vLLM·`llm-engine.sh`와 배포 에이전트를 둔다. 최초 이관은 실행 중인 LLM을 재시작하지 않는다. 개발 DB와 버전 이력은 복사하지 않고 빈 운영 Registry에 새로 등록한다.

## WAS 설치 경로

예시는 저장소의 `llm/` 내용을 WAS의 `/opt/smartcity/app`에 배치한 구성이다. WAS에서 다음 디렉터리로 이동한 뒤 명령을 실행한다.

```bash
cd /opt/smartcity/app
```

Compose 실행 스크립트는 자신의 위치에서 프로젝트 루트를 계산하므로 코드 경로를 별도로 하드코딩하지 않는다. 운영 환경파일의 기본 경로는 `/etc/smartcity/<구분>/.env.production`이다. 저장소 안에 환경파일을 준비하면 `/opt/smartcity/app/etc/smartcity/...`에 위치하며, 실행할 때 `--env-file`로 지정한다.

상대 데이터 경로의 기본값을 사용하면 공통 데이터는 `/opt/smartcity/app/infra/data/common`, 충북·제천 데이터는 각각 `/opt/smartcity/app/infra/data/chungbuk`, `/opt/smartcity/app/infra/data/jecheon`에 저장된다. `MLFLOW_DATA_ROOT` 등 별도로 지정한 영구 데이터 경로는 해당 설정을 따른다. 컨테이너 내부 경로는 Dockerfile과 volume 설정을 따른다.

이 경로는 WAS 코드 위치다. GPU 환경의 `MODEL_ROOT`, `MLFLOW_DEPLOYMENT_ENGINE_SCRIPT`, `VLLM_BIN`, `MODELOPS_RUNTIME_DIR`은 각 GPU 서버의 실제 경로로 설정한다. GPU 서버의 코드 위치는 해당 서버 배치에 맞춰 지정한다.

## 사전 입력과 네트워크

- `model-gateway.example.invalid`, `gpu1.example.invalid`, `gpu2.example.invalid`는 각각 WAS, GPU 1, GPU 2의 예시 호스트명이다. 앱은 WAS의 모델 로드밸런서를 호출하고, GPU 에이전트는 WAS의 MLflow(`http://model-gateway.example.invalid:15000`)를 호출한다.
- 운영 서버 아키텍처: `docker version --format '{{.Server.Os}}/{{.Server.Arch}}'`로 확인한다. 반입할 WAS의 플랫폼 값을 사용한다.
- GPU 서버의 모델 루트, 체크아웃과 엔진 절대 경로, 현재 서빙 계정, Python 3.9+와 vLLM 실행 경로, 포트, 기존 GPU/메모리/context 설정을 확인한다.
- GPU의 기존 PID 파일은 `/tmp/vllm-llm.pid`이며, 검사 도구는 Linux `/proc`와 기존 엔진에서도 사용하는 `lsof`를 이용한다. 반드시 기존 서빙 계정으로 실행한다.
- GPU → MLflow API, 관리 서버 chat-api → GPU의 기존 vLLM 포트, 내부망/VPN 브라우저 → MLflow UI 연결이 필요하다. 에이전트 수신 포트나 원격 SSH 제어 API는 추가하지 않는다.
- 에이전트 SQLite·상태·로그 경로는 체크아웃 교체 후에도 유지하고 서빙 계정이 쓸 수 있어야 한다.

### 운영 환경파일 준비

WAS에서 아래 템플릿을 실제 운영 환경파일로 준비한다. 이미 설정한 파일은 덮어쓰지 말고 변경 항목을 병합한다.

| 저장소 파일 | WAS의 실행 환경파일 |
| --- | --- |
| `etc/smartcity/common/.env.production.example` | `/etc/smartcity/common/.env.production` |
| `etc/smartcity/chungbuk/.env.production.example` | `/etc/smartcity/chungbuk/.env.production` |
| `etc/smartcity/jecheon/.env.production.example` | `/etc/smartcity/jecheon/.env.production` |
| `etc/smartcity/model-lb/.env.production.example` | `/etc/smartcity/model-lb/.env.production` |
| `etc/smartcity/mlflow/.env.management.production.example` | `/etc/smartcity/mlflow/.env.production` |
| `etc/smartcity/o11y/.env.production.example` | `/etc/smartcity/o11y/.env.production` |

운영 비밀번호·이미지 태그와 중앙 포털의 `ADMIN_API_SSO_ISSUER_URL`, `SSO_CLIENT_ID`, `SSO_CLIENT_SECRET`, `SSO_AUDIENCE`를 채운다. 인증은 중앙 포털 SSO를 유지한다. 운영 issuer가 비어 있으면 개발 issuer로 자동 대체하지 않으므로 포털 설정을 완료한 뒤 앱을 시작한다. Langfuse 환경파일도 별도로 준비하고 브라우저 공개 주소는 `LANGFUSE_BASE_URL=http://model-gateway.example.invalid:13000`으로 지정한다.

GPU 서버에는 `.env.gpu.production.example`을 각각 `/etc/smartcity/mlflow/.env.gpu.production`으로 준비한다. 빈 `MODEL_ROOT`, `MLFLOW_DEPLOYMENT_ENGINE_SCRIPT`, `VLLM_BIN`, `MODELOPS_RUNTIME_DIR`은 GPU의 실제 절대 경로를 확인한 후 입력한다. 같은 Registry 버전으로 두 서버에 배포하려면 두 서버에서 등록된 모델 절대 경로를 동일하게 사용할 수 있어야 한다. 경로가 다르면 먼저 같은 경로로 모델을 제공할 방법을 정해야 한다.

WAS의 모델 로드밸런서는 [실행 안내](../../infra/model-lb/README.md)에 따라 별도로 기동한다. 처음에 GPU 1만 쓰면 `MODEL_GPU2_STATE=down`을 지정하고 GPU 에이전트의 `DEPLOY_HOST_ID`, `DEPLOY_HOST_ORDER`를 모두 비운다. 두 서버를 쓰면 LB의 `MODEL_GPU2_STATE=`를 유지하고 각 GPU에 host ID와 공통 순서를 설정한다.

운영 o11y 템플릿은 `prometheus.production.yml`을 선택한다. 이 파일은 GPU 두 대의 vLLM 포트와 DCGM `11940`을 직접 수집한다. GPU의 DCGM exporter는 각 GPU 서버에서 별도로 준비하고 WAS 접근을 허용한다. WAS에서는 GPU 프로필을 활성화하지 않는다. GPU 2를 아직 띄우지 않았다면 해당 수집 대상은 DOWN으로 표시된다.

## 1. 폐쇄망용 전체 이미지 사전 빌드와 반입

네트워크가 되는 빌드 환경에서 실행한다. 아래 플랫폼과 릴리스는 예시이며 실제 운영 서버와 배포 식별자에 맞춘다.

```bash
bash infra/scripts/save-images.sh /tmp/smartcity-prod-20261110-1 linux/amd64 prod-20261110-1
```

MLflow뿐 아니라 tenant app, 공통·테넌트 인프라, 모델 LB, Langfuse, o11y의 전체 이미지를 저장한다. `images.env`, 이미지 ID·플랫폼 manifest, SHA256 체크섬과 스택별 Compose override를 생성한다. 완성된 번들과 같은 소스의 코드·설정을 관리 서버로 반입한 뒤 실행한다.

```bash
export BUNDLE=/opt/smartcity/app/infra/offline/prod-20261110-1
bash infra/scripts/offline-install.sh "$BUNDLE"
```

load는 체크섬·운영 Docker 플랫폼·반입 이미지 ID를 확인하며 pull, build, 서비스 기동을 하지 않는다. `images.env`의 이미지 이름을 아래 관리 서버 설정과 기존 chat-api 환경 파일에 반영한다. 운영에서는 반드시 번들의 Compose override를 함께 지정한다. override가 `build`를 제거하고 `pull_policy: never`를 적용하므로 `up -d`만으로도 외부 다운로드 없이 기동한다. 전체 스택의 명령은 [폐쇄망 배포 안내](../../infra/scripts/OFFLINE.md)를 따른다. `scripts/modelops/production_images.sh`는 이전 MLflow/chat-api 한정 도구이므로 전체 WAS 반입에는 사용하지 않는다.

## 2. 관리 서버의 빈 Registry 기동

`etc/smartcity/mlflow/.env.management.production.example`을 `/etc/smartcity/mlflow/.env.production`으로 복사하고 실제 주소·비밀번호·이미지 태그를 채운다. `MLFLOW_DATA_ROOT`는 개발 데이터와 분리된 빈 운영 디렉터리로 지정한다. Origin에는 브라우저의 scheme/host/port만 넣는다.

```bash
docker compose -p mlflow --env-file /etc/smartcity/mlflow/.env.production \
  -f docker-compose.mlflow.yml -f "$BUNDLE/compose/mlflow.yml" up -d --no-build --pull never
```

이 명령은 GPU 엔진을 제어하지 않는다. 운영 PostgreSQL과 artifact 저장소는 이후 업그레이드에서도 보존한다.

## 3. GPU의 현재 모델을 검사하고 manifest 생성

GPU 서버의 `/etc/smartcity/mlflow/.env.gpu.production`에 실제 경로와 접속 주소를 구성한다. 설정 원본은 `etc/smartcity/mlflow/.env.gpu.production.example`이다. 새 vLLM을 설치하거나 실행 중인 엔진을 중지하지 않는다. 현재 실행 환경의 옵션은 환경 파일에도 유지한다.

각 GPU 서버의 L40S 4장 운영 배치는 Gemma `LLM_GPU=0,1` / `LLM_TENSOR_PARALLEL_SIZE=2`, 가드 `SGUARD_GPU=2`, 임베딩 `EMBEDDING_GPU=3`, 리랭커 `RERANKER_GPU=3`이다. 임베딩과 리랭커는 GPU 3을 공유하며 각각 메모리 비율 `0.3`으로 시작한다. 모델별 GPU·메모리·컨텍스트 변수가 공통 변수보다 우선하며, 웹 배포 때도 에이전트 환경의 배치를 유지한다. 모델별 실행과 WAS 연결 설정은 [엔진 실행 안내](../../engines/README.md)를 따른다.

```bash
set -a
source /etc/smartcity/mlflow/.env.gpu.production
set +a
"${PYTHON_BIN:-python3}" scripts/modelops/connect_running_model.py inspect \
  --output /tmp/gpu-models.json
```

검사는 PID·계정·프로세스 명령·실제 모델 경로·포트 소유자·서빙 모델명과 health 응답을 확인한다. 설정이 실제 프로세스와 다르면 종료하며, start/stop/restart를 호출하지 않는다. 생성한 manifest를 관리 서버의 `/etc/smartcity/mlflow/gpu-models.json`으로 전달한다.

추가 모델은 manifest의 `versions`에 GPU 절대 경로로 선언할 수 있다. 없는 가중치도 참조로 등록할 수 있지만, 해당 버전의 실제 배포는 GPU 디렉터리가 준비되어야 가능하다. 관리 서버 경로를 GPU 경로로 사용하지 않는다.

## 4. 관리 서버에서 모델 참조 등록

```bash
scripts/modelops/mlflow_register_engine_models.sh --stage production \
  --env-file /etc/smartcity/mlflow/.env.production
```

`MLFLOW_REGISTRATION_REMOTE_MODELS=true`는 manifest 항목만 등록한다. 관리 서버의 모델 디렉터리 존재 검사·폴더 탐색·symlink 해석을 하지 않고 모델 가중치를 업로드하지 않는다. 절대 GPU 경로와 작은 참조 JSON을 저장한다. 원격 등록은 alias를 자동 지정하지 않으며, 같은 경로·양자화·runtime profile은 재사용한다.

## 5. GPU의 현재 프로세스를 운영 버전에 연결

GPU 서버의 위 환경변수가 로드된 셸에서 등록 결과의 실제 버전 번호로 실행한다. 아래 `1`은 빈 Registry의 첫 등록 예시다.

```bash
"${PYTHON_BIN:-python3}" scripts/modelops/connect_running_model.py connect --version 1
scripts/modelops/deployment-agent.sh start \
  --env-file /etc/smartcity/mlflow/.env.gpu.production
scripts/modelops/deployment-agent.sh status \
  --env-file /etc/smartcity/mlflow/.env.gpu.production
```

connect는 Registry의 경로·모델명·엔진·포트를 실제 프로세스와 비교하고 짧은 생성 응답 검사 후 `production`과 GPU 로컬 상태를 연결한다. 실행 전후 PID/프로세스 identity가 달라지면 실패한다. 다른 버전의 `production`이 이미 있으면 덮어쓰지 않는다. 반복 실행해도 엔진을 재시작하지 않는다.

에이전트 시작은 명시적 웹 요청을 처리할 준비를 하는 단계다. 이후 웹에서 **이 버전 배포 → 배포 요청**을 누르면 기존 엔진을 restart하여 전환한다. 모델 파일 누락·허용 루트 밖의 경로·잘못된 엔진/포트는 엔진을 건드리기 전에 거절한다.

## 6. chat-api 원격 readiness 적용

`etc/smartcity/mlflow/.env.chat-api.production.example`의 항목을 기존 테넌트/app 환경 파일에 병합한다. DB·인증·작업자 설정은 유지한다. `MODEL_STATUS_MLFLOW_URI`는 chat-api에서 접근하는 주소이며, 같은 common network라면 `http://mlflow-server:5000`을 사용한다. GPU가 사용하는 MLflow URI 및 브라우저 Origin과 구분한다.

기존 Compose와 해당 tenant의 번들 override(`$BUNDLE/compose/app-chungbuk.yml` 또는 `app-jecheon.yml`)를 함께 사용해 `up -d --no-deps --no-build --pull never chat-api`로 재생성한다. GPU 상태 파일 공유나 NFS mount는 필요 없다. 기존 file 모드와 API 응답 구조는 유지된다.

- 기본 3초마다 MLflow snapshot과 GPU health를 비동기로 확인하고 요청당 timeout은 2초다. 채팅 요청은 메모리 캐시만 읽는다.
- 60초 이내의 유효한 GPU snapshot에 배포 중/사용 불가가 기록되면 반영한다. ready snapshot도 실제 GPU health가 정상이어야 채팅을 허용한다.
- MLflow 연결 실패·heartbeat 만료 시 GPU health가 정상이면 채팅을 유지한다. 이때 확인되지 않은 version/alias/path는 비우고 관리 연결 장애는 로그로 구분한다.
- GPU도 응답하지 않으면 unavailable, 상태 확인 루프가 10초 넘게 갱신되지 않으면 unknown으로 차단한다.
- 단일 서버에서 가중치 전환에 실패하면 기존 production alias를 유지한다. 엔진 응답은 정상인데 alias/결과 기록만 실패하면 엔진 ready를 유지하고 요청 실패·동기화 필요 상태를 기록한다. 단일 서버는 자동 재시작·승격·롤백을 하지 않는다. 다중 서버 배포의 롤백은 아래 절차를 따른다.

## 운영 확인과 복구

최초 이관에서는 웹의 heartbeat 연결, chat readiness와 실제 채팅을 확인하고 LLM PID가 유지됐는지 확인한다. 실제 버전 전환은 별도 작업 시간에 시험한다. 실패 시 에이전트 로그와 버전 상세의 요청 결과를 확인한다.

```bash
scripts/modelops/deployment-agent.sh logs --env-file /etc/smartcity/mlflow/.env.gpu.production
scripts/modelops/deployment-agent.sh stop --env-file /etc/smartcity/mlflow/.env.gpu.production
```

에이전트는 systemd/자동 시작을 등록하지 않는다. 재부팅 후 수동 시작하며 SQLite 큐를 삭제하지 않는다. 수동 LLM 기동 시 `MODEL_NAME`을 마지막 성공 모델의 실제 경로로 명시해 기존 `llm-engine.sh start`를 실행하고, 엔진 준비 후 connect로 상태를 검증·갱신한다. 기본 스크립트의 고정 모델 경로가 Registry의 현재 모델과 같다고 가정하지 않는다.

관리 기능을 복구하는 동안 GPU 엔진이 정상이면 유지한다. chat-api 롤백 시 GPU 파일을 읽을 수 없는 관리 서버에서 무조건 file 모드로 바꾸지 말고, 이전 원격 대응 이미지/설정을 사용하거나 로컬 상태 파일을 제공하는 단일 서버 환경에서만 file 모드로 되돌린다. 운영 DB 초기화나 가중치 삭제는 이관·롤백 절차에 포함하지 않는다.

## GPU 서버가 여러 대일 때 (로드밸런서와 순차 배포)

같은 모델을 GPU 서버 여러 대에 띄우는 경우에만 적용한다. 서버 1대 구성은 위 절차와 설정이 그대로이며 아래 항목을 설정하지 않으면 동작이 달라지지 않는다.

1. **로드밸런서:** 관리 서버(WAS)에서 `docker-compose.model-lb.yml`을 실행해 GPU 서버를 하나의 주소로 묶는다(`infra/model-lb/README.md`). 백엔드의 모델 주소와 chat-api의 `MODEL_STATUS_LLM_HEALTH_URL`을 개별 GPU가 아니라 로드밸런서로 지정한다.
2. **서버별 에이전트:** 각 GPU 서버의 `.env.gpu.production`에 같은 `DEPLOY_HOST_ORDER`(예: `gpu1,gpu2`)와 서버마다 다른 `DEPLOY_HOST_ID`를 넣고 에이전트를 시작한다. 이 값이 있으면 하트비트와 결과 태그가 서버별(`smartcity.deploy.agent.<ID>`, `smartcity.deploy.status.<ID>`)로 분리된다.
3. **배포 동작:** 웹에서 배포를 요청하면 순서대로 한 대씩 엔진을 재시작한다. 앞 서버의 기동 확인이 성공해야 다음 서버가 시작하고, 앞 서버가 실패하면 뒤 서버는 재시작하지 않고 실패로 기록한다. 한 대가 재시작하는 동안 로드밸런서가 다른 서버로 요청을 보낸다. 요청 태그는 마지막 서버가 모든 결과를 확인한 뒤 지운다.
4. **웹 표시:** 모든 서버의 에이전트가 연결되어야 배포 버튼이 켜진다. 모든 서버가 끝나야 배포 완료/실패로 표시하고, 실패하면 서버 이름과 함께 원인을 보여 준다.
5. **chat-api 상태:** 서버별 하트비트를 모두 읽어 한 대라도 ready면 ready로 본다. 일부 서버만 배포 중이어도 로드밸런서 헬스가 정상이면 채팅을 유지하고, 모든 서버가 응답하지 않을 때만 전환 중/사용 불가로 차단한다.

### 알아둘 점
- **실패하면 모든 서버를 배포 전 버전으로 맞춘다(롤백).** 첫 서버가 배포를 시작하기 전에 운영 중이던 버전을 `smartcity.deploy.rollback` 태그에 적어 두고, 다음 순서로 되돌린다.
  1. 실패한 서버가 먼저 스스로 이전 버전으로 복구한다(나머지 정상 서버가 요청을 처리한다).
  2. 앞서 성공했던 서버가 이를 확인하고 이전 버전으로 롤백한다(뒤에서부터 한 대씩).
  3. 마지막으로 실패한 서버가 결과를 `failed`로 확정하고 `production` alias를 이전 버전으로 복원한다.
  웹에는 롤백하는 동안 "이전 버전으로 롤백 중", 끝나면 "배포 실패"와 서버별 원인(예: `gpu2: ... 이전 버전(v1)으로 복구했습니다`)이 표시된다.
- 롤백이 되지 않는 경우: (a) 첫 배포라 이전 운영 버전이 없을 때, (b) 실패한 서버가 이전 버전 복구에도 실패했을 때 — 이 경우 남은 서버가 유일한 서비스이므로 되돌리지 않고 새 버전을 유지한다. 두 경우 모두 서버별 결과에 원인이 남으므로 해당 서버를 점검한 뒤 다시 배포한다.
- 롤백은 `deploy_model.py --version <이전 버전> --no-promote-alias`로 실행한다. 롤백 중 에이전트가 재시작되면 다시 시도하지 않고 실패로 기록하니 서버별 모델 버전을 확인한다.
- 순서상 앞 서버의 에이전트가 멈춰 있으면 뒤 서버는 대기하다가 시간 초과로 실패한다(서버당 `load+smoke+180`초의 2배 + 300초 기준).
- 서버를 추가하거나 순서를 바꾸면 모든 서버의 `DEPLOY_HOST_ORDER`를 같은 값으로 바꾸고 에이전트를 재시작한다.
