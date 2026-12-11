# 충청북도 데이터허브 분석 대시보드

![Vue](https://img.shields.io/badge/Vue-3.5.46-4FC08D) ![Spring Boot](https://img.shields.io/badge/Spring_Boot-3.5.16-6DB33F) [![License](https://img.shields.io/badge/License-Apache_2.0-2563EB)](LICENSE)

충청북도의 정주환경, 상권활력, 국토통계, 인구소멸 위험을 지도와 지표로 조회하는 웹 서비스다. 일반 이용자는 세 개의 공개 대시보드를 이용하고, 인구소멸 위험 진단은 관리자 로그인 후 이용한다.

## 환경 설정

| 항목 | 버전 및 구성 |
| --- | --- |
| 실행 환경 | Docker Engine, Docker Compose v2 이상 |
| 웹 | Vue 3.5.46, Vite 7.3.8, Chart.js 4.6.2, Nginx |
| 조회 API | Spring Boot 3.5.16, Java 17 대상 빌드. Docker 빌드·실행은 Eclipse Temurin 21 사용 |
| 도우미 중계 | Node.js 22 |
| 데이터마트 | PostgreSQL의 `datamart` 스키마. FILE ETL과 연동하는 경우 PostgreSQL 16 / PostGIS 3.4 |

최초 빌드에는 컨테이너 레지스트리, npm, Maven Central, Debian 패키지 저장소에 대한 네트워크 연결이 필요하다.

## 서비스 정보

| Compose 서비스 | 역할 | 포트 |
| --- | --- | --- |
| `web` | 대시보드 정적 파일 제공, 동일 출처의 API 요청 전달 | 기본 접속 주소 `http://localhost:8081`, 컨테이너 80 |
| `server` | 데이터마트 조회, 관리자 OIDC 로그인과 권한 확인 | 컨테이너 내부 8080 |
| `assistant` | 보고서 생성, 챗봇 질문 전송, 답변 스트리밍 및 참고문서 다운로드 | 컨테이너 내부 8010 |

FILE ETL이 수집 데이터를 `datasrc`에 적재하고, 에스피파트너스(SPP) 분석기가 결과를 `datamart`에 생성하면 포털에서 지표를 조회할 수 있다. 챗봇은 아이브릭스 API에 연결한다. 분석 코어와 LLM 모델의 설치·운영 사양은 각 연동 서비스의 설치 안내를 따른다.

## 프로젝트 구조

```text
web/                     대시보드 웹과 Nginx 설정
  src/views/visual/      대시보드 4종
  public/geojson/        충북 행정경계 및 출처 고지
server/                  Spring Boot 조회 API와 관리자 인증
assistant/               Node.js 챗봇 중계와 테스트
docs/operations.md       화면 사용법, 데이터 조회 API, 운영 안내
sbom/                    소프트웨어 구성요소 목록
compose.yaml             포털 기본 구성
compose.file-etl.yaml    동일 호스트의 FILE ETL 데이터마트 연결
.env.example             설치 환경 설정 예제
```

## 프로젝트 실행

패키지 루트에서 설정 파일을 준비한다.

```sh
cp .env.example .env
```

### 외부 데이터마트 연결

`.env`에 조회 서버 컨테이너에서 접근할 수 있는 DB 주소와 조회 계정을 입력한다. `DATAMART_PASSWORD`에는 설치 환경의 비밀번호를 넣는다.

```dotenv
DATAMART_JDBC_URL=jdbc:postgresql://db.example.org:5432/smartcity?currentSchema=datamart
DATAMART_USERNAME=portal_reader
DATAMART_PASSWORD=
```

```sh
docker compose up -d --build
docker compose ps
```

### 같은 호스트의 FILE ETL 연결

FILE ETL을 먼저 기동한다. 포털의 `.env`에는 FILE ETL의 `PORTAL_DB_USER`와 `PORTAL_DB_PASSWORD`를 각각 `DATAMART_USERNAME`과 `DATAMART_PASSWORD`에 입력한 뒤 아래 명령을 실행한다.

```sh
docker compose -f compose.yaml -f compose.file-etl.yaml up -d --build
docker compose -f compose.yaml -f compose.file-etl.yaml ps
```

조회 서버가 FILE ETL의 Docker 네트워크를 통해 `db:5432`에 접속한다. FILE ETL의 DB명이나 Compose 프로젝트명을 변경했다면 `POSTGRES_DB`, `FILE_ETL_NETWORK`도 맞춘다. 이 구성으로 실행한 경우 로그 확인, 재기동, 종료 시에도 두 파일을 함께 지정한다.

### 구동 후 확인

브라우저에서 [포털 첫 화면](http://localhost:8081/)을 연다. 아래 명령으로 데이터 조회와 도우미 연결 상태를 각각 확인한다.

```sh
curl -i http://localhost:8081/api/datamart/settlement.json
curl -i http://localhost:8081/api/assistant/health
```

데이터마트 설정이 비어 있으면 조회 API는 `503 DATAMART_NOT_CONFIGURED`를 반환한다. DB에 연결했지만 해당 분석 결과가 아직 없으면 `404 DATAMART_NO_DATA`를 반환한다.

## 빌드 및 테스트

소스를 개별 검증할 때는 패키지 루트에서 아래 명령을 실행한다. Node.js 22.12 이상(22 계열), Maven 3.9, JDK 17 이상을 사용한다.

```sh
npm --prefix web ci
npm --prefix web test
npm --prefix web run build
mvn -f server/pom.xml clean verify
npm --prefix assistant ci
npm --prefix assistant test
```

지역별 SQL까지 검증하려면 PostGIS를 설치한 시험용 PostgreSQL의 접속 정보(`PORTAL_TEST_JDBC_URL`, `PGUSER`, `PGPASSWORD`)를 설정한 후 Maven 테스트를 실행한다. 통합시험은 임시 테이블에 충북과 타 시도 데이터를 함께 넣어 충북 조회 범위를 확인한다.

웹 빌드 결과는 `web/dist/`, 조회 서버 실행 파일은 `server/target/datamart-api.jar`에 생성된다. Maven은 서버 권한·세션 테스트를, 도우미 테스트는 질문 전송·스트리밍·참고문서 처리를 확인한다.

## 주요 설정

| 환경변수 | 기본값 | 설명 |
| --- | --- | --- |
| `DATAMART_JDBC_URL`, `DATAMART_USERNAME`, `DATAMART_PASSWORD` | 계정 `portal_reader` | 데이터마트 JDBC 주소와 조회 계정. `datamart`의 USAGE와 결과 테이블 SELECT 권한 필요 |
| `POSTGRES_DB`, `FILE_ETL_NETWORK` | `smartcity`, `file-etl_default` | 같은 호스트의 FILE ETL 연결에 사용 |
| `CHAT_API_URL` | 설치 시 입력 | 챗봇 기본 주소. 예를 들어 `https://chat.example.org/api/chat`을 지정하면 중계가 그 아래의 인증·대화·메시지 API를 호출한다. |
| `KAKAO_JAVASCRIPT_KEY` | 설치 시 입력 | 일반 지도용 Kakao Maps JavaScript 키. 웹 접속 도메인을 앱에 등록한다. |
| `PORTAL_BIND`, `PORTAL_PORT` | `127.0.0.1`, `8081` | 웹 바인딩 주소와 포트 |
| `PORTAL_PUBLIC_URL` | `http://localhost:8081` | 브라우저에서 접속하는 origin. 마지막 슬래시 없이 입력 |
| `PORTAL_OIDC_ISSUER`, `PORTAL_OIDC_CLIENT_ID`, `PORTAL_OIDC_CLIENT_SECRET` | 관리자 인증 사용 시 입력 | OIDC 발급자와 포털용 클라이언트 설정 |
| `PORTAL_OIDC_SCOPES` | `openid` | 권한 클레임 발급에 필요한 추가 scope가 있으면 지정 |
| `PORTAL_INTERNAL_KEY`, `PORTAL_SECURE_COOKIE` | 키는 설치 시 입력, 쿠키는 `false` | 관리자 세션 확인용 공통 키는 32자 이상의 임의 값 사용. HTTPS 운영 시 쿠키를 `true`로 설정 |

데이터마트·챗봇 주소를 변경한 뒤에는 사용 중인 Compose 구성에서 `up -d`를 다시 실행한다.

## URL 및 접근 권한

| 경로 | 메서드 | 용도 및 권한 |
| --- | --- | --- |
| `/visual/settlement` | GET | 정주환경 추천 · 공개 |
| `/visual/commerce` | GET | 상권활력분석 · 공개 |
| `/visual/land-statistics` | GET | 국토통계현황 · 공개 |
| `/visual/population` | GET | 인구소멸 위험 진단 · 관리자 |
| `/api/auth/login`, `/api/auth/callback` | GET | 관리자 OIDC 로그인 시작·콜백 |
| `/api/session`, `/api/auth/logout` | GET, POST | 세션 조회·로그아웃. 로그아웃 시 발급된 CSRF 토큰을 `X-CSRF-TOKEN`으로 전송 |
| `/api/assistant/reports/{service}` | POST, GET | 현재 화면 조건으로 보고서 생성, 인쇄 직전 권한 확인 |
| `/api/assistant/health` | GET | 챗봇 중계 상태 확인 |

인증기관에 `<PORTAL_PUBLIC_URL>/api/auth/callback`을 등록한다. 인구소멸 화면과 해당 조회 API를 사용하려면 서명된 ID 토큰의 `permissions` 배열에 `admin.access`와 `dashboard.population.read`가 모두 있어야 한다. 화면별 데이터 조회 API와 운영 명령은 [사용 및 운영 안내](docs/operations.md)에 있다.

## 보고서 출력과 복지취약 지도

로그인한 이용자는 정주환경·상권활력·인구소멸 화면의 **데이터 정보** 행에서 **보고서 출력**을 누른다. 지역, 시나리오·가중치, 기준시점 또는 상세 탭을 선택한 뒤 미리보기에서 수치와 단위를 확인하고 **인쇄 / PDF 저장**을 선택한다. 인구소멸 보고서에는 대시보드와 같은 두 권한이 필요하다. 보고서는 데이터마트 조회 결과와 현재 화면의 선택 조건으로 생성하며, 챗봇 연결 없이 동작한다.

인구소멸 위험 진단의 고령인구 복지취약 지도에서는 행정동별 취약도와 상세 지표를 확인하고, 제공된 연도의 생활인구 격자를 조회할 수 있다. 화면별 조회 조건은 [사용 및 운영 안내](docs/operations.md)에 있다.

## 참조 화면

충북 국토통계현황 도움말 화면

![국토통계현황 도움말 — 지도와 지표를 조회·비교하는 순서](docs/images/land-statistics-guide.png)

## 라이선스

소스코드에는 [Apache License 2.0](LICENSE)을 적용한다. [저작권 고지](NOTICE) · [행정경계 데이터 출처와 라이선스](web/public/geojson/attribution.txt) · [웹 라이브러리 고지](web/public/third-party-notices.txt) · [SBOM](sbom/README.md)
