# 시범 PostgreSQL datasrc 연결

FILE ETL에서 적재를 마치면 분석 컨테이너가 PostgreSQL의 지정한 원천 스키마(기본값 `datasrc`)만 읽습니다. 읽은 행은 기존 수신 버전 관리와 전처리 흐름에 전달합니다. 원천 DB와 결과 DB 연결은 별도로 설정합니다.

## 주민인구 연결 예제

FILE ETL과 PostgreSQL을 [실행 안내](../file-etl/README.md)에 따라 시작한 뒤, 아래 예제로 **파일 업로드부터 분석기의 DB 조회까지** 확인할 수 있습니다. 저장소 루트에서 명령을 실행합니다.

1. FILE ETL 관리자 화면에서 [주민인구 샘플 CSV](../samples/analysis/resident_age.csv)를 업로드합니다. 헤더 행은 `1`, 데이터셋명은 `resident_age_demo`, 엔티티 유형은 `ResidentAge`로 지정합니다. 표준 컬럼명은 CSV 헤더와 동일하게 두고, `age_no`와 `popltn_cnt`는 정수, 나머지는 문자열로 매핑합니다. 좌표는 설정하지 않습니다.
2. **데이터 관리**에서 적재가 완료됐는지 확인한 후, 데이터셋을 열어 주소에서 `#/datasets/` 뒤의 **데이터셋 ID**를 확인합니다. 파일명이나 데이터셋명이 아닌 ID를 사용합니다.
3. 아래 명령에서 `실제_데이터셋_ID`를 확인한 값으로 바꿔 실행합니다. DB 초기화와 같은 `file-etl/.env`를 사용하며, 뷰는 FILE ETL DB 계정(기본값 `etl_writer`)으로 생성합니다.

```bash
DATASET_ID='실제_데이터셋_ID'
docker compose --env-file file-etl/.env -f file-etl/compose.yaml exec -T db bash -c '
  export PGPASSWORD="$ETL_DB_PASSWORD"
  exec psql -X -h 127.0.0.1 -U "$ETL_DB_USER" -d "$POSTGRES_DB" -v "dataset_id=$1"
' bash "$DATASET_ID" < analysis/sql/datasrc/file_etl_resident_age.sql
```

[뷰 SQL](sql/datasrc/file_etl_resident_age.sql)은 지정한 데이터셋의 행만 골라 `properties`의 값을 컬럼으로 읽을 수 있게 합니다. 원본 테이블은 변경하지 않고 기존 뷰도 덮어쓰지 않습니다. 샘플로 실행하면 `checked_rows`가 `2`입니다. 다른 데이터셋에도 적용할 때는 실제 표준 컬럼명에 맞게 SQL에서 `properties`의 키를 바꿉니다. 새 뷰 이름으로 생성했다면 아래 JSON의 `relation`도 함께 바꿉니다.

4. 아래와 같이 매핑을 복사합니다. `file-etl/.env`에서 DB 이름이나 분석 계정 이름을 바꿨다면 JSON의 `database`, `user`를 해당 값으로 바꿉니다. 기본 예제는 **같은 호스트의 Docker 네트워크**에서만 사용합니다.

```bash
cp analysis/operations/datasrc.file-etl.example.json analysis/operations/datasrc.local.json
```

5. [분석 Docker 실행 안내](README.md#docker-빌드-및-확인)에 따라 이미지를 빌드하고 실행 설정을 준비합니다. `analysis/operations/container.env`의 `NETWORK`를 `file-etl_default`로 지정하고, `analysis/operations/operations.json`의 `receive`에는 [아래 설정](#로컬-설정)을 적용합니다. `analysis/`에서 `bash operations/start_operations.sh`로 컨테이너를 시작한 다음, 다음 두 명령을 실행합니다. 비밀번호는 FILE ETL DB의 **분석 계정 비밀번호**(`ANALYSIS_DB_PASSWORD`)를 사용합니다.

```bash
docker exec -it cb-analysis-local python -B /ops/operate.py secret --name DATASRC_DB_PASSWORD
docker exec cb-analysis-local python -B /ops/operate.py check-datasrc --job settlement
```

`checked`에 `tn_adstr_age_popltn_stat`, `v_analysis_resident_age`, `has_rows: true`가 표시되면 이 데이터셋의 연결은 완료입니다. **이 샘플은 주민인구 한 종류의 연결만 확인합니다.** 전체 모델 실행에는 `not_mapped`에 표시되는 필수 입력도 준비해야 합니다. 전체 입력을 준비한 뒤 [결과 DB 설정](#결과-db-설정)으로 이어갑니다.

## 실제 데이터 연결 전 확인

모델 하나의 시범 실행을 기준으로 먼저 다음 정보를 확인합니다.

- PostgreSQL 연결 방식과 읽기 전용 계정. 해당 계정에는 `datasrc` 스키마의 `USAGE`, 지정 테이블/뷰의 `SELECT`만 필요합니다.
- 원천 데이터별 `datasrc` 테이블 또는 뷰 이름, 컬럼명·자료형, 고유키, 날짜/지역 범위와 샘플 적재 완료 확인 방법.
- 컬럼의 코드 자릿수와 단위. 중첩 JSON이나 PostGIS 컬럼은 분석이 기대하는 평탄한 컬럼 또는 WKT/EWKT를 제공하는 읽기 전용 뷰로 연결합니다.

실제로 등록한 데이터셋은 **데이터 관리 → 해당 데이터셋 → 표준화 컬럼**에서 `표준 속성명`과 데이터 타입을 확인합니다. SQL의 `properties ->> '...'`와 필수 키 목록에는 **원천 파일의 헤더가 아닌 표준 속성명**을 사용합니다. 예를 들어 FILE ETL에서 인구수를 `population`으로 등록했다면, 필수 키 목록의 `popltn_cnt`를 `population`으로 바꾸고 SELECT에서는 `(r.properties ->> 'population')::bigint AS popltn_cnt`로 읽습니다. 뷰의 출력 이름을 `popltn_cnt`로 유지하면 JSON 매핑은 그대로 쓸 수 있습니다.

## 로컬 설정

1. 위 주민인구 예제는 `operations/datasrc.file-etl.example.json`을, 다른 테이블이나 뷰를 직접 연결할 때는 `operations/datasrc.example.json`을 `operations/datasrc.local.json`으로 복사합니다. `connection`의 호스트, 포트, DB 이름, 읽기 계정, 스키마, TLS 설정과 `datasets` 매핑을 실제 환경에 맞춥니다. 비밀번호는 JSON에 넣지 않습니다.
2. `operations/operations.json`의 `receive` 항목을 아래처럼 설정합니다. 기본 입력 계약은 `config/datahub_sources.json`이며, 별도 입력 카탈로그가 필요할 때만 `catalog`에 로컬 경로를 지정합니다.
3. `operations/container.env`에서 승인된 Docker 네트워크를 지정합니다. PostgreSQL이 같은 네트워크에 있는 별도 컨테이너라면 `localhost`가 아니라 PostgreSQL 서비스명 또는 컨테이너 이름을 호스트로 사용합니다. `datasrc` 조회와 CSV 확인 단계에서는 `database.enabled=false`를 유지합니다.

```json
{
  "receive": {
    "mode": "datahub",
    "catalog": null,
    "datasrc": "datasrc.local.json"
  }
}
```

매핑 `datasets`의 키는 **분석 카탈로그의 데이터 식별자**입니다. 매핑 값은 아래 뜻입니다.

| 설정 | 의미 |
| --- | --- |
| `relation` | `connection.schema`로 지정한 원천 스키마 안의 실제 테이블이나 뷰 이름 |
| `columns` | `{ "분석 입력 컬럼명": "datasrc 컬럼명" }`. 분석에 필요하지 않은 컬럼은 조회하지 않음 |
| `order_by` | 추출 순서를 고정할 고유키 컬럼의 분석 입력명 목록 |
| `equals` | 선택. 원천 컬럼에 대한 AND 동등 조건. 월별 테이블을 읽을 때 사용 가능 |

월별 입력은 실제 분석 입력 키(예: `living_population_202512`)와 월 범위를 일치시킵니다. 공간 참조 파일, 라이브러리, DB에 없는 승인 자료는 기존 파일 경로 및 데이터 볼륨으로 따로 제공합니다. 시범 데이터도 모델이 기대하는 기간·필수 컬럼·지역과 키 관계를 갖춰야 합니다. 표본 한 건이 조회됐다고 전체 분석이 실행되는 것은 아닙니다.

## Docker에서 확인

컨테이너를 실행한 뒤 원천 DB 비밀번호를 대화형으로 등록합니다. 이 비밀번호는 결과 DB의 `MART_DB_PASSWORD`와 별개입니다.

```bash
sudo docker exec -it cb-analysis-local python -B /ops/operate.py secret --name DATASRC_DB_PASSWORD
sudo docker exec cb-analysis-local python -B /ops/operate.py check-datasrc --job population_risk
```

`checked`는 설정된 매핑의 컬럼과 조회 결과 유무입니다. `not_mapped`의 항목은 DB에서 받지 않으므로, 분석에 필요한 경우 승인된 파일·기준 자료로 준비하거나 매핑을 추가합니다. FILE ETL 적재 완료와 입력 구성을 확인한 뒤 쓰기 없이 실행합니다.

```bash
sudo docker exec cb-analysis-local python -B /ops/operate.py run --job population_risk --csv-only
```

수신은 한 번의 읽기 전용 PostgreSQL 스냅샷을 사용합니다. 매핑된 데이터에 오류가 있으면 파일이나 API로 조용히 대체하지 않고 실행을 중단합니다. 기존 완료 수신본은 변경하지 않습니다.

직접 실행하는 경우 `DATASRC_DB_PASSWORD`를 실행 환경에만 제공하고, `python receive_data.py --model population_risk --datasrc operations/datasrc.local.json --check-datasrc`로 연결·매핑을 확인할 수도 있습니다. `--check-datasrc`를 빼면 수신만 실행하고, 분석은 `python run_analysis.py --model population_risk --skip-load`로 실행합니다. 사용자 지정 모델 JSON을 사용한다면 두 명령 모두 동일한 `--settings`를 지정합니다.

정주환경·상권활력·인구소멸위험·제천 관광상권의 카탈로그 수신 경로에 적용됩니다. 복지취약은 기존 연간 생활인구 및 공유 캐시 경로를 유지합니다. 해당 모델을 시범 범위에 넣는 경우 별도 입력 구성을 먼저 합의합니다.

## 결과 DB 설정

`operations/datamart.example.json`을 `operations/datamart.local.json`으로 복사하고, 결과 DB의 호스트·포트·DB 이름·적재 계정·스키마(기본값 `datamart`)·TLS 설정을 입력합니다. 원천 DB와 서버가 같아도 결과 적재 계정은 별도로 설정할 수 있습니다.

위 예제와 같은 로컬 FILE ETL DB에 결과도 적재할 때는 `host: db`, `port: 5432`, `database: smartcity`, `user: analysis_writer`, `schema: datamart`, `sslmode: disable`로 설정합니다. DB 이름이나 분석 계정을 변경했다면 `file-etl/.env`의 실제 값에 맞춥니다. `MART_DB_PASSWORD`에는 결과 적재 계정의 암호를 등록합니다. 예제에서 기본 분석 계정을 그대로 쓰면 FILE ETL의 `ANALYSIS_DB_PASSWORD`입니다.

`operations/operations.json`의 `database` 항목에 아래 값을 설정합니다. `connection_file`이 지정되면 파일의 접속 설정이 기존 인라인 접속 설정을 대체합니다. 설정 파일 경로는 `operations.json` 기준, `ca_file` 상대 경로는 각 접속 파일 기준입니다.

```json
{
  "database": {
    "connection_file": "datamart.local.json",
    "password": null,
    "enabled": false,
    "create_missing_tables": true,
    "development_baseline_applied": false
  }
}
```

```bash
sudo docker exec -it cb-analysis-local python -B /ops/operate.py secret --name MART_DB_PASSWORD
sudo docker exec cb-analysis-local python -B /ops/operate.py check-db --job population_risk
```

`check-db`는 조회 전용입니다. `--job`을 지정하면 그 모델의 결과 테이블 구조와 권한을 확인하고, 없는 테이블은 `would_create: true`로 표시합니다. `--job`을 생략하면 연결만 확인합니다.

`datamart` 스키마는 미리 생성되어 있어야 합니다. 적재 계정에는 스키마의 `USAGE`와 누락 테이블을 생성할 `CREATE`가 필요합니다. 기존 결과 테이블을 다시 쓰려면 `SELECT`, `INSERT`, `DELETE`가 필요합니다. 서비스와 LLM이 생성된 테이블을 조회하는 권한은 분석기가 부여하지 않으므로 DB 관리자가 별도로 설정합니다.

원천 입력과 결과 DB 점검을 통과한 뒤 적재를 승인받으면 `database.enabled`를 `true`로 바꾸고 분석을 실행합니다. `create_missing_tables`가 `true`인 경우에만 누락 테이블을 생성하며, 이 경우 개발 DB 기준 선반영은 필요하지 않습니다.

```bash
sudo docker exec cb-analysis-local python -B /ops/operate.py run --job population_risk
```

적재기는 해당 모델의 결과 테이블만 확인합니다. 없으면 분석 계약에 정의된 컬럼과 키로 생성한 뒤 적재하고, 있으면 구조가 맞는지 검증한 뒤 기존 적재 정책으로 데이터를 갱신합니다. 같은 이름의 객체가 테이블이 아니거나 기존 테이블 구조가 맞지 않으면 자동 변경 없이 중단합니다. 테이블 생성과 적재는 한 트랜잭션에서 처리하므로 도중에 실패하면 함께 롤백됩니다. 적재 로그의 `created_tables`에 이번에 생성한 테이블이 표시됩니다. 이 기능은 컨테이너의 `operate.py run` 적재 경로에 적용되며, 위 명령에 `--csv-only`를 붙이면 DB 쓰기를 하지 않습니다.

실환경 정보는 로컬 파일에만 넣습니다. `*.local.json`과 실제 `operations.json` 및 `container.env`는 커밋 대상이 아닙니다. JSON 접속 설정 변경은 이미지 재빌드가 필요하지 않습니다. 컨테이너의 Docker 네트워크 자체를 바꾸는 경우에는 기존 컨테이너 설정도 갱신해야 합니다.
