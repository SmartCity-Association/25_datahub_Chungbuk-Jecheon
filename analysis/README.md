# 충북 분석 Docker 실행 코드

충북 스마트도시 시범솔루션의 분석 실행, 원천 데이터 연동, 결과 적재를 위한 Docker 구성입니다.

| 경로 | 내용 |
| --- | --- |
| `run_analysis.py`, `module/` | 모델 실행, 전처리 연결, 검증, DM·LLM 내보내기 및 적재 인터페이스 |
| `preprocessing/`, `config/` | 입력 변환, 모델 설정, 데이터 계약, API 연결 예시 |
| `operations/` | 서비스브로커·File ETL 수집, 변경분 반영, 월별 예약 실행, 결과 적재 |
| `sql/` | 모델용 SQL 및 빈 테이블 정의. 운영 스냅샷·변경 이력은 미포함 |
| `Dockerfile`, `docker/`, `scripts/` | Docker 빌드 및 점검 도구 |

지원 모델: `population_risk`(인구소멸위험), `settlement`(정주환경), `commercial`(상권활력), `elderly_welfare`(복지취약), `jecheon_poi`(제천 관광상권 별도 모델).

## 포함하지 않는 파일

- DB 스냅샷, 원천 데이터, 전처리 기준·매핑 파일, 캐시, 결과, Docker 이미지 아카이브, 운영 URL·토큰·키·비밀번호는 커밋하지 않습니다.
- 상권활력의 실제 T점수 기준 JSON은 올리지 않습니다. `config/tscore_base.example.json`에는 형식 확인용 합성 값만 있습니다.
- `config/api_endpoints.json`과 `operations/api_endpoints.json`은 로컬 설정입니다. Git과 Docker 빌드에 포함하지 않으며, 실행 설정에는 `operations/api_endpoints.example.json`을 복사해서 사용합니다.

## 라이선스

이 폴더의 분석 소스·SQL·예시 설정은 저장소 루트의 [Apache License 2.0](../LICENSE)을 따릅니다. 동봉된 분석 라이브러리와 별도 제공 자료의 재배포 조건은 각 제공처에 확인합니다.

## Docker 빌드 및 확인

필요한 Linux/amd64·CPython 3.13용 분석 라이브러리는 `native/`에 포함되어 있습니다. 저장소를 클론한 뒤 `analysis/`에서 아래 명령을 실행합니다. 별도 라이브러리를 받거나 컴파일할 필요는 없습니다.

```bash
docker buildx build --platform linux/amd64 --load -t cb-analysis-runtime:local . &&
  docker run --rm --pull=never --network none cb-analysis-runtime:local --list
```

처음 빌드할 때는 Python 베이스 이미지, 시스템 패키지와 Python 휠을 내려받을 수 있어야 합니다. 위 명령은 실행 가능한 모델 목록까지 확인하며, 실제 분석에는 별도의 입력 데이터와 설정이 필요합니다.

DB나 FILE ETL 없이 시연하려면 [분석용 오프라인 샘플 4종](../samples/analysis/offline/README.md)을 실행하세요.

## 실행 설정

```bash
cp operations/container.example.env operations/container.env
cp operations/operations.example.json operations/operations.json
cp operations/api_endpoints.example.json operations/api_endpoints.json
awk '$1 == "MemTotal:" { printf "Linux memory: %d MiB\n", $2 / 1024 }' /proc/meminfo
```

기본 설정으로 시작하려면 Linux 환경에 **최소 34 GiB(34,816 MiB)**의 메모리가 필요합니다. 시작 스크립트는 `CONTAINER_MEMORY_MB`(32,768 MiB)와 `HOST_RESERVED_MEMORY_MB`(2,048 MiB)의 합을 확인합니다.

메모리가 부족하고 소규모 시범 데이터로 실행하는 경우, 시작하기 전에 컨테이너 한도와 분석 한도를 함께 낮춥니다.

| 파일 | 소규모 시범 설정 예시 |
| --- | --- |
| `operations/container.env` | `CONTAINER_MEMORY_MB=12288`, `HOST_RESERVED_MEMORY_MB=2048` |
| `operations/runtime_resources.json` | `"memory_limit_mb": 8192`. 나머지는 기본값 유지 |

이 예시에는 14 GiB(14,336 MiB)의 메모리가 필요하며, 전체 데이터 실행을 보장하는 값은 아닙니다. 컨테이너 한도는 최소 4,096 MiB여야 합니다. 분석 한도(`memory_limit_mb`)는 컨테이너 한도에 `memory_fraction`을 곱한 값 이하여야 하고, 분석 한도와 `system_reserve_mb`를 더해도 컨테이너 한도를 넘으면 안 됩니다. 설정을 확인한 뒤 시작합니다.

```bash
bash operations/start_operations.sh
sudo docker exec cb-analysis-local python -B /ops/operate.py status
```

예시 설정은 네트워크, 자동 수집·분석 일정, 외부 API 보강, DB 쓰기가 모두 꺼져 있습니다. 위 명령은 데이터 없이도 상태를 확인하는 절차입니다. 실제 분석에는 초기 입력을 `/app/data` 볼륨에 준비하고, 전처리 기준 파일이 필요한 경우 `container.env`의 `REFERENCE_DIR`에 별도 경로를 지정하세요.

`operate.py status`에는 모델별 최신 분석과 최신 DB 반영이 따로 표시됩니다.

- `latest_analysis`: 결과 파일 검증을 끝낸 가장 최근 실행입니다. `--csv-only` 실행과 CSV 생성 후 DB 적재가 실패한 실행도 포함합니다. 기존 `latest` 필드는 이 값을 가리킵니다.
- `latest_database`: `operate.py run`으로 DB 적재에 성공한 가장 최근 실행입니다. 분석만 완료되었거나 적재가 실패하면 이전 성공 기록을 유지합니다. 기존 `latest` 기록은 `database_loaded: true`일 때만 이전 DB 반영 이력으로 사용합니다. 확인된 성공 기록이 없는 모델은 표시되지 않습니다.

수집을 연결할 때는 `operations/api_endpoints.json`에 승인된 브로커·File ETL 주소와 `SET_DATASET_*` 대신 실제 식별자를 넣습니다. 연결 환경에 따라 컨텍스트 설정도 확인하세요. 토큰·API 키·DB 암호는 로컬에서 관리합니다. `operate.py secret --name CB_SERVICE_BROKER_TOKEN`, `CB_FILE_ETL_API_KEY`, `MART_DB_PASSWORD`의 대화형 등록을 사용할 수 있습니다.

FILE ETL이 PostgreSQL `datasrc`에 적재하는 환경은 [주민인구 연결 예제](DATASRC.md#주민인구-연결-예제)에서 시작하세요. 파일 업로드, 데이터셋 ID 확인, DB 뷰 생성, 매핑 파일 적용과 연결 검사를 순서대로 안내합니다. 모든 모델 입력을 준비한 뒤 [결과 DB 설정](DATASRC.md#결과-db-설정)을 적용하면 분석 결과를 `datamart`에 적재할 수 있습니다. 기본 예시에서는 결과 쓰기와 테이블 자동 생성 모두 꺼져 있습니다.

## 상권활력 T점수 기준

상권활력 분석은 10개 세부지표별 **기준 평균(`mean`)과 기준 표준편차(`std`)를 외부 JSON에서 입력**받습니다. 각 지표값은 `50 + 10 * (지표값 - mean) / std`로 환산합니다. 기준값 자체는 분석 결과 CSV나 DB에 저장하지 않습니다.

시연에서 JSON 형식을 확인하려면 [합성 예시](config/tscore_base.example.json)를 사용합니다. 예시 값으로 산출한 점수는 운영 결과와 비교할 수 없습니다. 실사용에는 승인된 기준 JSON을 별도로 준비합니다.

```bash
cp config/tscore_base.example.json operations/tscore_base.local.json
```

`operations/operations.json`의 기존 `jobs.commercial` 항목에 `"tscore_base": "tscore_base.local.json"`을 추가하면, 컨테이너에서 `/ops/tscore_base.local.json`을 읽습니다. 경로를 지정하지 않으면 `/app/data/reference/tscore_base.json`을 사용합니다. 단독 실행에서는 `config/commercial.json`의 `paths.tscore_base`로 지정할 수 있습니다.

각 지표의 `mean`은 유한한 숫자, `std`는 0보다 큰 유한한 숫자여야 합니다. 생활인구밀도와 생활인프라 지표에는 각각 예시의 `basis` 값을 유지하세요. 필수 지표가 없거나 값이 잘못되면 임시 기준값을 계산하지 않고 중단합니다. 실제 기준 JSON과 `*.local.json`은 Git에 올리지 않습니다.
