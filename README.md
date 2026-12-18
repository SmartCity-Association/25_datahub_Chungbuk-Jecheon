# 충청북도 스마트도시 시범솔루션

충청북도 정주환경·상권활력·국토통계현황·인구소멸 대시보드와, 원천 파일 수집부터 분석·결과 조회까지 이어지는 실행 구성을 제공합니다. 분석은 공통 데이터마트에 결과를 적재하고, 대시보드와 LLM은 그 결과를 조회합니다.

## 데이터 흐름

```text
원천 파일 → FILE ETL → PostgreSQL datasrc → 분석 → PostgreSQL datamart
PostgreSQL datamart → 대시보드 / LLM 데이터 질의
```

FILE ETL을 새 DB 볼륨으로 처음 실행하면 `datasrc`와 빈 `datamart` 스키마가 생성됩니다. 분석기는 `datasrc`의 입력을 읽고, DB 적재를 설정하면 `datamart`에 결과 테이블을 생성·적재합니다. 결과 테이블과 실제 운영 데이터는 DB 초기화에 포함되지 않습니다.

## 목적별 시작점

| 하고 싶은 작업 | 안내 | 확인할 수 있는 것 |
| --- | --- | --- |
| DB 없이 분석 실행 | [오프라인 분석 샘플 4종](samples/analysis/offline/README.md) | 합성 입력으로 복지취약·정주환경·상권활력·인구소멸위험을 실행하고 결과 CSV를 생성합니다. |
| FILE ETL에 파일 적재 | [FILE ETL 실행 및 샘플 적재](file-etl/README.md) | `stations.csv`의 정류장 2건을 적재하고 API로 조회합니다. 이 파일은 분석용 입력이 아닙니다. |
| FILE ETL과 분석기 연결 | [주민인구 연결 예제](analysis/DATASRC.md#주민인구-연결-예제) | 주민인구 2건을 적재하고, 뷰 SQL과 매핑 JSON을 적용해 분석기가 조회하는지 확인합니다. 전체 모델 실행용 입력 세트는 아닙니다. |
| 결과를 대시보드로 조회 | [대시보드 실행 안내](service/README.md#프로젝트-실행) | 결과가 적재된 PostgreSQL `datamart`를 조회합니다. |
| 결과를 자연어로 질의 | [LLM 데이터마트 연동 예시](llm/examples/datamart/README.md) | LLM에 분석 결과 테이블을 등록하고 서비스 API로 질의합니다. |

## 전체 연동 순서

1. **FILE ETL 및 DB 시작.** [FILE ETL 초기 설정](file-etl/README.md#최초-기동-계정-설정)에 따라 `file-etl/.env`에 로컬 계정을 설정하고, `file-etl/`에서 `docker compose up -d --build`를 실행합니다. 웹 기본 포트는 `8080`입니다.
2. **분석 입력 준비 및 연결.** 실행할 모델의 필수 원천 파일과 기준 자료를 준비합니다. FILE ETL 적재 결과는 [분석 입력 연결 안내](analysis/DATASRC.md)에 따라 분석용 뷰와 `datasrc` 매핑을 설정합니다. 주민인구 연결 예제나 오프라인 샘플만으로 전체 원천 수집·분석이 자동 실행되는 것은 아닙니다.
3. **분석 실행 및 결과 적재.** [분석 Docker 실행 안내](analysis/README.md)와 [결과 DB 설정](analysis/DATASRC.md#결과-db-설정)에 따라 분석을 실행하고 `datamart`에 저장합니다. 기존 결과가 적재된 외부 데이터마트가 있으면 대시보드나 LLM을 그 DB에 직접 연결할 수도 있습니다.
4. **대시보드 연결.** [대시보드 설정](service/README.md#프로젝트-실행)에 따라 데이터마트 조회 계정을 지정합니다. 기본 포트는 `8081`입니다. 동일 호스트 FILE ETL DB와 외부 데이터마트의 실행 설정은 서로 다릅니다. 관리자용 인구소멸 화면은 별도의 OIDC 설정이 필요합니다.
5. **챗봇 연결(선택).** [LLM 실행 안내](llm/README.md#docker-실행-순서)에 따라 LLM 서비스를 구성하고, 대시보드의 `CHAT_API_URL`을 설정합니다. 실제 질의에는 생성·임베딩 모델 호출 주소와 조회 대상 테이블 등록이 필요합니다. 모델 가중치는 별도로 준비합니다.

## 저장소 구성

| 경로 | 담당 | 구성 범위 |
| --- | --- | --- |
| [`file-etl/`](file-etl/README.md), [`db/init/`](db/init/README.md) | 디토닉 | 원천 파일 수집·적재·조회 API와 PostgreSQL/PostGIS 초기화 |
| [`analysis/`](analysis/README.md) | 에스피파트너스 | 입력 연결, 전처리·분석, 결과 CSV 생성 및 데이터마트 적재 |
| [`service/`](service/README.md) | 디토닉 | 대시보드, 데이터마트 조회 API와 챗봇 연결 |
| [`llm/`](llm/README.md) | 아이브릭스 | 충북·제천 챗봇과 관리자 웹, 문서·데이터마트 질의, 모델 서빙 구성 |
| [`samples/`](samples/README.md) | 공동 | FILE ETL 적재 확인용 CSV, 분석기 연결 예제, 오프라인 분석용 합성 입력 |

## 라이선스 및 공유 범위

공개 대상 코드는 [Apache License 2.0](LICENSE)을 따릅니다. 별도 배포 바이너리·모델·데이터는 각 구성 요소의 배포 조건을 확인하세요. 운영 데이터, DB 덤프, 내부 주소, 인증정보, 미승인 원천 파일과 이미지 아카이브는 커밋하지 않습니다.

## 문의 및 지원

 **E-mail : 충북과학기술혁신원** [cbdatahub@cbist.or.kr](mailto:cbdatahub@cbist.or.kr)
