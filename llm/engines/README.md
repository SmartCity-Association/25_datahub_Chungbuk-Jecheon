# GPU 모델 엔진 실행

두 GPU 서버에 같은 모델을 배치하고 WAS의 nginx에서 요청을 분산하는 구성입니다. 아래 표는 각 서버에 NVIDIA L40S 48 GB급 장치 4개를 사용하는 배치 예시입니다. 명령과 상대 경로의 기준은 저장소의 `llm/`입니다.

## 모델 엔진 기동 흐름

```mermaid
flowchart LR
    files["모델 디렉터리"] --> script["모델별 기동 스크립트"]
    gpu["사용할 GPU 지정"] --> script
    script --> llm["언어 모델 엔진"]
    script --> emb["임베딩 엔진"]
    script --> rank["리랭킹 엔진"]
    script --> guard["입력 가드 엔진"]
```

아래 표는 엔진 4종의 GPU 배치 예시입니다.

| 장치 | 모델 | 실행 스크립트 | 포트 | 장치 환경변수 |
|---|---|---|---|---|
| 0, 1 | Gemma-4-26B-A4B-it-AWQ-4bit | `llm-engine.sh` | 8110 | `LLM_GPU` |
| 2 | SGuard-JailbreakFilter-2B-v1 | `jailbreak-engine.sh` | 8150 | `SGUARD_GPU` |
| 3 (공유) | KURE-v1 임베딩 | `embedding-engine.sh` | 8130 | `EMBEDDING_GPU` |
| 3 (공유) | bge-reranker-v2-m3 | `reranker-engine.sh` | 8140 | `RERANKER_GPU` |

각 프로세스에 `CUDA_DEVICE_ORDER=PCI_BUS_ID`와 선택한 `CUDA_VISIBLE_DEVICES`를 전달하고
Gemma는 `--tensor-parallel-size 2`, 나머지는 `1`로 실행한다. 프로세스 내부에 장치가 `cuda:0`으로 보이더라도
실제 호스트에서는 위 표의 장치에 연결된다. `nvidia-smi`에서 PID와 장치 번호를 함께 확인한다.

## 환경설정과 시작

GPU 서버의 `/etc/smartcity/mlflow/.env.gpu.production`에 실제 모델 루트와 vLLM 실행 경로,
아래 모델별 설정을 반영한다. 템플릿은
`etc/smartcity/mlflow/.env.gpu.production.example`이다. GPU 환경별로
`MODEL_ROOT`, `MLFLOW_DEPLOYMENT_ENGINE_SCRIPT`, `VLLM_BIN`, `MODELOPS_RUNTIME_DIR`을 실제 절대 경로로 채운다.
WAS의 `/opt/smartcity/app`을 GPU 경로로 사용하지 않는다. `MODEL_ROOT` 아래에는
`llm/`, `guard/`, `embedding/`, `reranker/` 모델 디렉터리가 있어야 한다.

```dotenv
LLM_GPU=0,1
LLM_TENSOR_PARALLEL_SIZE=2
SGUARD_GPU=2
EMBEDDING_GPU=3
RERANKER_GPU=3

LLM_GPU_MEMORY_UTILIZATION=0.75
SGUARD_GPU_MEMORY_UTILIZATION=0.8
EMBEDDING_GPU_MEMORY_UTILIZATION=0.3
RERANKER_GPU_MEMORY_UTILIZATION=0.3

LLM_MAX_MODEL_LEN=131072
EMBEDDING_MAX_MODEL_LEN=8192
RERANKER_MAX_MODEL_LEN=8192
SGUARD_MAX_MODEL_LEN=4096
```

메모리 한도와 컨텍스트 길이는 기동을 위한 초기 설정이다. GPU 3을 공유하는 두 모델은 각각 30%를
사용하도록 설정했다. 실제 동시 요청 부하와 메모리 사용량은 운영 GPU에서 확인한다.
특히 Gemma의 131,072 토큰 기동이 실패하면 vLLM 로그의
필요 메모리와 지원 길이를 확인해 `LLM_GPU_MEMORY_UTILIZATION`, `LLM_MAX_MODEL_LEN`을 조정한다.
FP16 31B 등 다른 Gemma 가중치로 교체할 때도 같은 설정으로 기동 가능하다고 가정하지 않는다.

모델별 설정은 공통 `GPU`, `GPU_MEMORY_UTILIZATION`, `MAX_MODEL_LEN`보다 우선한다.
임베딩·리랭커 컨텍스트는 각각 `EMBEDDING_MAX_MODEL_LEN`, `RERANKER_MAX_MODEL_LEN`으로만 바꾼다.
단일 GPU 개발 서버에서는 모델별 장치 변수를 해제하고 `GPU=0`을 사용한다.
`LLM_TENSOR_PARALLEL_SIZE`도 해제하면 보이는 장치 수에 맞춰 자동으로 1이 된다.
명시한 TP가 장치 수보다 크거나 양의 정수가 아니면 start/restart 전에 종료한다.

GPU 서버에 배치한 `llm/`에서 실행한다. 이미 실행 중인 Gemma를 MLflow에 연결할 때는
기존 프로세스를 유지하고 [분리 운영 이관 절차](../scripts/modelops/PRODUCTION.md)를 따른다.

```bash
set -a
source /etc/smartcity/mlflow/.env.gpu.production
set +a

# 엔진이 아직 실행되지 않은 최초 설치 때 실행한다.
engines/llm-engine.sh start
engines/embedding-engine.sh start
engines/reranker-engine.sh start
engines/jailbreak-engine.sh start
```

MLflow 배포 에이전트도 같은 환경파일을 읽어 `LLM_GPU` 배치를 유지한다.
`MODEL_NAME`, `MODEL_BASE`, `PORT`, `SERVED_MODEL_NAME`, `VLLM_EXTRA_ARGS` 같은 단일 엔진용
재정의 값은 필요한 명령에만 지정한다.

## WAS 연결과 검증

WAS의 테넌트 환경파일은 [모델 로드밸런서](../infra/model-lb/README.md)를 가리킨다.
`tenant.sh up`은 모델 로드밸런서를 자동으로 시작하지 않으므로 별도 기동한다.

```dotenv
OPENAI_LLM_BASE_URL=http://model-gateway.example.invalid:8110/v1
OPENAI_EMBED_BASE_URL=http://model-gateway.example.invalid:8130/v1
RERANKER_URL=http://model-gateway.example.invalid:8140
SGUARD_ENABLED=true
SGUARD_BASE_URL=http://model-gateway.example.invalid:8150/v1
SGUARD_MODEL=jailbreak-model
```

각 엔진의 `/health`, `/v1/models`와 `nvidia-smi`의 PID·장치 배치를 확인한 뒤 임베딩,
리랭킹, 가드 판정, Gemma 생성 요청을 실행한다. 시작 스크립트의 `Started` 출력은 프로세스
존재 확인이므로 모델 로딩 완료 확인은 `/health` 응답으로 한다.

설정 참고: [CUDA 장치 환경변수](https://docs.nvidia.com/cuda/cuda-programming-guide/05-appendices/environment-variables.html),
[vLLM 메모리·컨텍스트 설정](https://docs.vllm.ai/en/stable/configuration/engine_args/).
