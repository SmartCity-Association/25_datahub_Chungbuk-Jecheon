# 모델 서버 로드밸런서

GPU 서버 두 대에서 같은 모델을 제공할 때 WAS의 nginx가 모델 요청을 분산합니다. 명령의 기준은 `llm/`이며 이 디렉터리를 WAS의 `/opt/smartcity/app`에 배치한 구성을 예시로 사용합니다.

## 모델 요청 분산

```mermaid
flowchart LR
    worker["모델을 호출하는 서비스"] --> nginx["Nginx 모델 게이트웨이"]
    nginx -->|언어 모델| least["연결 수가 가장 적은 서버 선택"]
    nginx -->|임베딩·리랭킹·가드| rr["사용 가능한 서버를 순서대로 선택"]
    least --> pool["선택한 GPU 서버의 모델 포트"]
    rr --> pool
```

| 모델 | 포트 | 분산 방식 |
| --- | --- | --- |
| LLM | 8110 | `least_conn` (요청 길이 편차가 커서 연결이 적은 쪽으로) |
| 임베딩 | 8130 | round robin |
| 리랭커 | 8140 | round robin |
| 가드레일 | 8150 | round robin |

## 실행 (WAS 서버)

예시 주소 `model-gateway.example.invalid`, `gpu1.example.invalid`, `gpu2.example.invalid`를 설치 환경의 WAS·GPU 주소로 바꾼다.
템플릿 `etc/smartcity/model-lb/.env.production.example`을 `/etc/smartcity/model-lb/.env.production`으로
복사한 뒤 실행한다. `tenant.sh up`은 이 스택을 자동 기동하지 않는다.

```bash
cd /opt/smartcity/app
docker compose --env-file /etc/smartcity/model-lb/.env.production \
  -f docker-compose.model-lb.yml -f "$BUNDLE/compose/model-lb.yml" up -d --no-build --pull never
```

폐쇄망에서는 [전체 이미지 반입 절차](../scripts/OFFLINE.md)를 먼저 수행하고 `BUNDLE`을 실제 반입 디렉터리로 설정한다.
번들의 override가 모든 이미지 태그와 pull 금지를 고정한다. 개발 환경에서만 기본 Compose 단독 기동을 사용한다.

백엔드는 `OPENAI_LLM_BASE_URL=http://model-gateway.example.invalid:8110/v1`처럼 WAS 주소를 가리킨다.
호스트 포트가 겹치면 `MODEL_LB_LLM_PORT` 등으로 바꾸고 백엔드 URL도 같이 바꾼다.

처음에 GPU 1만 사용하려면 로드밸런서 환경파일의 `MODEL_GPU2_STATE=down`으로 설정한다.
GPU 1 배포 에이전트의 `DEPLOY_HOST_ID`, `DEPLOY_HOST_ORDER`는 둘 다 비운다.
GPU 2를 추가할 때는 두 서버의 모든 모델이 준비됐는지 확인하고 `MODEL_GPU2_STATE=`로 되돌린다.
에이전트는 각각 `DEPLOY_HOST_ID=gpu1` / `gpu2`, 공통 `DEPLOY_HOST_ORDER=gpu1,gpu2`로 설정한다.
환경파일 변경 후 위 Compose 명령으로 LB를 재생성하고, 에이전트는 재시작한다.

각 GPU의 모델 배치는 [엔진 실행 안내](../../engines/README.md)를 따른다.

## 동작과 한계

- 한쪽 GPU가 배포로 재시작 중이라 연결이 실패하거나 502/503이 오면 다른 쪽으로 한 번 재시도하고, 실패한 서버는 10초간 제외한다.
- nginx OSS에는 능동 헬스체크가 없다. 서버가 응답 없이 사라진 경우(전원 차단 등) 제외되기 전까지
  일부 요청이 연결 타임아웃(3초)만큼 지연될 수 있다. 재시작처럼 연결이 즉시 거절되는 경우는 지연이 거의 없다.
- 두 서버가 모두 응답하지 않으면 504/502가 반환된다.
- LLM은 SSE 스트리밍이라 버퍼링을 끄고 읽기 제한을 600초로 두었다.
- 라운드 로빈 때문에 서버별 prefix 캐시 적중률은 단일 서버보다 낮아질 수 있다.
- vLLM에는 인증이 없으므로 GPU 서버의 방화벽에서 WAS 서버만 접근하게 제한한다.

## 모델 배포·상태 확인과의 연동

- chat-api의 `MODEL_STATUS_LLM_HEALTH_URL`은 이 로드밸런서(`http://model-gateway.example.invalid:8110/health`)를 가리킨다. 한 대라도 응답하면 채팅이 유지된다.
- 순차 배포(서버별 `DEPLOY_HOST_ID`, 공통 `DEPLOY_HOST_ORDER`)는 [모델 운영 이관 절차](../../scripts/modelops/PRODUCTION.md)의 "GPU 서버가 여러 대일 때"를 따른다.
