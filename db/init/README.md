# PostgreSQL 초기화

[FILE ETL Compose](../../file-etl/compose.yaml)의 `db` 서비스가 빈 데이터 볼륨에서 처음 시작할 때 실행된다. PostgreSQL 16과 PostGIS 3.4를 사용한다.

| 파일 | 역할 |
| --- | --- |
| [start-postgres.sh](start-postgres.sh) | DB 관리자·수집·분석·조회 계정명이 서로 다른지 확인한 뒤 PostgreSQL을 시작한다. |
| [20-initialize.sql](20-initialize.sql) | PostGIS 확장, 서비스별 DB 계정과 스키마를 생성하고 접근 권한을 부여한다. |

`datasrc`는 FILE ETL이 수집한 데이터를 적재하는 스키마다. 분석 계정은 이 데이터를 읽을 수 있다. `datamart`는 빈 스키마로 시작하며, 분석 계정이 여기에 생성한 결과 테이블은 포털 계정으로 조회할 수 있다.

최초 기동 계정 설정과 실행 방법은 [FILE ETL 실행 안내](../../file-etl/README.md#최초-기동-계정-설정)를 참고한다.
