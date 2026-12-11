# 충북 스마트도시 데이터허브 FILE ETL

![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB)
![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL-16-4169E1)
[![License Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue)](LICENSE)

CSV·Excel·GeoJSON 등 파일에서 원천 데이터를 수집해 PostgreSQL/PostGIS에 적재하고, NGSI-LD API로 조회하는 서비스다. 관리자는 파일을 직접 업로드하거나 다운로드 URL과 수집 주기를 등록할 수 있다.

## 환경 설정

| 항목 | 버전·구성 |
| --- | --- |
| 실행 환경 | Linux amd64, Docker Engine, Docker Compose v2 이상 |
| 수집·조회 API | Python 3.13, FastAPI 0.165.0 |
| 웹 | React 19.3.1, TypeScript 5.7.3, Vite 6.4.6 |
| 웹 빌드·서빙 | Node.js 22, Nginx 1.27 |
| 데이터베이스 | PostgreSQL 16, PostGIS 3.4 |

최초 빌드에는 컨테이너 레지스트리, PyPI, npm에 대한 접근이 필요하다. 원천 파일과 적재 데이터의 크기에 맞춰 볼륨 공간을 확보한다.

## 서비스 정보

| 항목 | 값 |
| --- | --- |
| Compose 프로젝트 | `file-etl` |
| Compose 서비스 | `frontend` 웹, `backend` 수집·조회 API, `db` PostgreSQL |
| 웹·API 접속 | [http://localhost:8080/](http://localhost:8080/) |
| DB 접속 | `127.0.0.1:55432` (호스트), `db:5432` (Compose 내부) |
| 지원 파일 | CSV, TSV, TXT, Excel, JSON, GeoJSON, ZIP. SHP는 동반 파일과 함께 ZIP으로 업로드한다. |

## 프로젝트 구조

```text
backend/
  app/                       파일 파서, 적재 작업, 예약 수집, NGSI-LD 조회 API
  tests/                     파서·스키마·조회 규격 테스트
  requirements.lock          Linux amd64용 Python 의존성
frontend/
  src/                       파일 업로드·작업 이력·데이터 관리 화면
../db/init/20-initialize.sql    DB 역할·스키마와 기본 권한 초기화
../samples/stations.csv         샘플 데이터 (2건)
sbom/                        소프트웨어 구성요소 목록
.env.example                 실행 설정 예제
compose.yaml                 웹·API·DB 구성
```

## 프로젝트 실행

### 최초 기동 계정 설정

1. FILE ETL 디렉터리에서 [.env.example](.env.example)을 `.env`로 복사한다.

   ```sh
   cp .env.example .env
   ```

   Windows PowerShell에서는 `Copy-Item .env.example .env`를 사용한다.

2. `.env`에서 아래 계정과 암호를 설정한다. 계정명은 기본값을 사용하거나 바꿀 수 있다. 암호 5개는 빈칸에 직접 입력한다. Compose에서 `$` 등의 특수문자를 그대로 사용하려면 암호를 작은따옴표로 감싼다.

   | 로그인 대상 | 계정명 변수 | 기본 계정명 | 암호 변수 |
   | --- | --- | --- | --- |
   | FILE ETL 웹 관리자 | `ADMIN_USERNAME` | `admin` | `ADMIN_PASSWORD` |
   | PostgreSQL 초기 관리자 | `POSTGRES_USER` | `postgres` | `POSTGRES_PASSWORD` |
   | FILE ETL의 DB 적재 계정 | `ETL_DB_USER` | `etl_writer` | `ETL_DB_PASSWORD` |
   | 분석 프로그램의 DB 계정 | `ANALYSIS_DB_USER` | `analysis_writer` | `ANALYSIS_DB_PASSWORD` |
   | 포털의 DB 조회 계정 | `PORTAL_DB_USER` | `portal_reader` | `PORTAL_DB_PASSWORD` |

   DB 계정 4개에는 각기 다른 이름을 지정한다. 예를 들어 웹 아이디를 `etl_admin`, DB 초기 관리자명을 `data_owner`로 쓰려면 `ADMIN_USERNAME=etl_admin`, `POSTGRES_USER=data_owner`로 설정한다. 웹 관리자 로그인에는 첫 번째 행에서 정한 아이디와 암호를 사용한다.

3. 새 설치에서는 다음 명령으로 세 서비스를 기동한다. 최초 기동 시 PostgreSQL이 지정된 DB 계정과 스키마를 생성한다.

   ```sh
   docker compose up -d --build
   docker compose ps
   ```

### 구동 후 확인

[FILE ETL 관리자 로그인](http://localhost:8080/#/login)에서 `ADMIN_USERNAME`과 `ADMIN_PASSWORD`로 접속한다. 다음 요청은 API와 DB 연결이 정상이면 `status`에 `ok`를 반환한다.

```sh
curl -fsS http://localhost:8080/api/health
```

### 샘플 적재와 조회

1. **파일 업로드**에서 [stations.csv](../samples/stations.csv)를 선택하고 헤더 행을 1, 데이터셋명을 `stations`, 엔티티 유형을 `Station`으로 지정한다.
2. `station_name`을 문자열, `capacity`를 정수로 매핑한다. 공간정보에서 경도 `longitude`, 위도 `latitude`, 좌표계 `EPSG:4326`을 선택한다.
3. **작업 이력**에서 완료 건수 2를 확인한다. **데이터 관리**에서 데이터셋을 열면 주소의 `#/datasets/` 뒤에 데이터셋 ID가 표시된다.
4. **API 키 관리**에서 조회 키를 발급한다. 셸 변수 `ETL_API_KEY`에는 발급한 키를, `DATASET_ID`에는 데이터셋 ID를 지정한 뒤 아래 요청을 실행한다.

```sh
curl -fsS -G 'http://localhost:8080/ngsi-ld/v1/entities' \
  -H "X-API-Key: ${ETL_API_KEY}" -H 'Accept: application/ld+json' \
  --data-urlencode 'type=Station' --data-urlencode "dataset=${DATASET_ID}" \
  --data-urlencode 'count=true'

curl -fsS "http://localhost:8080/ngsi-ld/v1/entities/urn:ngsi-ld:Station:${DATASET_ID}:1" \
  -H "X-API-Key: ${ETL_API_KEY}" -H 'Accept: application/ld+json'
```

목록에는 Sample A와 Sample B가 반환되며 `capacity.value`는 각각 12와 8이다. 각 엔티티에는 위치를 나타내는 `GeoProperty`와 원천 데이터셋을 가리키는 `sourceDataset` 관계가 포함된다. 조회 키를 재발급하면 이전 키는 만료된다.

예약 수집은 **파일 크롤링 → 수집원 등록**에서 다운로드 URL 또는 파일 링크가 있는 페이지와 수집 주기를 지정한다. **즉시 수집**으로 실행한 파일도 **분석·표준화**에서 같은 방식으로 매핑하고 적재할 수 있다. 공개 소스의 전처리 범위는 일반 파일 파싱과 컬럼 매핑이다.

## 빌드 및 테스트

Docker 이미지만 빌드하려면 `.env`를 작성한 뒤 프로젝트 루트에서 `docker compose build`를 실행한다. 웹을 개별 빌드할 때는 Node.js 22 환경에서 다음 명령을 사용한다. 결과물은 `frontend/dist/`에 생성된다.

```sh
cd frontend
npm ci
npm run build
```

백엔드 테스트는 Linux amd64와 Python 3.13 환경에서 실행한다. 다음 명령은 프로젝트 루트에서 시작한다. 파일 파서, 샘플의 NGSI-LD 변환, 스키마 매핑과 API 경로를 검사한다.

```sh
cd backend
python3.13 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements.lock
python -m pip install pytest
python -m pytest -q tests
```

## 주요 설정

| 변수 | 기본값 | 용도 |
| --- | --- | --- |
| `POSTGRES_DB` | `smartcity` | 데이터베이스 이름 |
| `WEB_BIND` / `WEB_PORT` | `127.0.0.1` / `8080` | 웹 바인딩 주소와 포트 |
| `DB_BIND` / `DB_PORT` | `127.0.0.1` / `55432` | 호스트에 공개할 DB 주소와 포트 |
| `PUBLIC_BASE_URL` / `COOKIE_SECURE` | 미지정 / `false` | HTTPS 리버스 프록시 사용 시 외부 기준 URL과 `true`를 지정 |

## URL 및 API

| 경로 | 메서드 | 용도 |
| --- | --- | --- |
| `/` | GET | 웹 첫 화면 |
| `/api/health` | GET | API 및 DB 연결 상태 |
| `/api/uploads` | POST | 파일 업로드 (관리자) |
| `/api/datasets` | POST | 데이터셋 등록·적재 요청 (관리자) |
| `/ngsi-ld/v1/entities` | GET | NGSI-LD 엔티티 목록 조회 (API 키) |
| `/ngsi-ld/v1/entities/{entity_id}` | GET | NGSI-LD 엔티티 단건 조회 (API 키) |
| `/contexts/chungbuk.jsonld` | GET | JSON-LD 컨텍스트 |
| `/docs`, `/openapi.json` | GET | 대화형 API 문서, OpenAPI 명세 |

## DB 구성 및 포털 연계

[초기화 SQL](../db/init/20-initialize.sql)은 새 PostgreSQL 볼륨에서 역할과 스키마를 생성한다. `datasrc.datasets`와 `datasrc.records`에는 수집 데이터가 쌓이고, `public`에는 작업 이력·API 키 해시와 PostGIS 확장 객체가 있다. 처음 생성된 `datamart`는 비어 있으며 분석 프로그램이 `datasrc`를 읽어 결과 테이블을 생성·적재한다.

| DB 역할(기본 계정명) | 권한 |
| --- | --- |
| `etl_writer` | `datasrc`의 수집 데이터와 `public`의 ETL 운영 테이블 생성·관리 |
| `analysis_writer` | `datasrc` 조회, `datamart` 결과 테이블 생성·쓰기 |
| `portal_reader` | `analysis_writer`가 `datamart`에 생성한 결과 테이블 조회 |

호스트에서 DB 클라이언트로 접속할 때는 기본 주소 `127.0.0.1:55432`, DB명 `POSTGRES_DB`, DB 관리자로 설정한 `POSTGRES_USER`·`POSTGRES_PASSWORD`를 사용한다. 컨테이너 안에서 같은 DB로 접속하려면 FILE ETL 디렉터리에서 다음 명령을 실행한다.

```sh
docker compose exec db sh -c 'exec psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

아래 SQL로 샘플 적재 결과와 데이터마트 테이블 수를 확인한다.

```sql
SELECT r.entity_id, r.properties, ST_AsText(r.geometry)
FROM datasrc.records r
JOIN datasrc.datasets d ON d.id = r.dataset_id
WHERE d.name = 'stations' AND d.status = 'ready'
ORDER BY r.id;

SELECT count(*) FROM pg_tables WHERE schemaname = 'datamart';
```

같은 호스트에서 포털과 연동할 때는 FILE ETL을 먼저 기동한다. 포털의 `.env`에는 FILE ETL의 `PORTAL_DB_USER` 값을 `DATAMART_USERNAME`에, `PORTAL_DB_PASSWORD` 값을 `DATAMART_PASSWORD`에 입력한다. DB명을 바꾼 경우 포털의 `POSTGRES_DB`도 맞춘다. 다음 명령은 **[`service/`](../service/)에서** 실행하며, 서버가 `file-etl_default` 네트워크의 `db:5432`로 접속한다.

```sh
docker compose -f compose.yaml -f compose.file-etl.yaml up -d --build
```

다른 호스트의 포털은 `DB_BIND`와 `DB_PORT`로 지정한 주소·포트를 사용한다. 포털 설정 예시는 `jdbc:postgresql://db.example.org:55432/smartcity?currentSchema=datamart`이다.

## 운영

- `docker compose logs backend`로 작업 로그를 확인한다. `docker compose stop`으로 중지하고 `docker compose up -d`로 재기동한다.
- 백업할 때는 DB가 있는 `postgres_data`와 업로드 파일·세션 서명 키가 있는 `upload_data` 볼륨을 함께 보관한다.

### 기존 설치에서 계정 변경

- **웹 관리자** — `.env`의 `ADMIN_USERNAME`, `ADMIN_PASSWORD`를 바꾼 뒤 `docker compose up -d backend`를 실행한다. 새 로그인부터 변경한 자격정보를 사용한다.
- **PostgreSQL** — 초기화 SQL은 빈 데이터 볼륨에서 한 번 실행된다. 기존 볼륨에서 암호를 바꾸려면 현재 DB 관리자로 psql에 접속한 뒤 `\password 역할명`으로 새 암호를 입력하고, 해당 서비스의 `.env`에 같은 값을 반영해 컨테이너를 재생성한다. 계정명도 바꾸는 경우 PostgreSQL 역할 이름과 이를 사용하는 서비스 설정을 함께 변경한다.

## 참조 화면

NGSI-LD API 문서 — 엔티티 조회 범위와 기본 URL

![NGSI-LD API 문서 — 엔티티 조회 범위와 기본 URL](docs/images/ngsi-api.png)

## 라이선스

소스코드에는 Apache License 2.0을 적용한다. [LICENSE](LICENSE) · [NOTICE](NOTICE) · [소프트웨어 구성요소 목록](sbom/README.md) · [웹 의존성 라이선스](frontend/public/third-party-notices.txt)
