# 사용 및 운영

## 서비스 구성

브라우저 → 웹 컨테이너(Nginx) → `/api/datamart`와 `/api/auth`는 Java 조회 서버, `/api/assistant`는 Node.js 중계로 전달한다. Java 서버는 PostgreSQL의 `datamart`를 읽고, 중계는 아이브릭스 챗봇 API를 호출한다. 관리자 인증이 필요한 도우미 요청은 중계와 Java 서버 사이에서 세션을 확인한다. 인구소멸을 제외한 3개 대시보드는 로그인 없이 조회할 수 있다.

## 화면

- 정주환경에서 유형·지역을 선택하면 지역별 지표와 시설을 비교할 수 있다.
- 상권활력에서 지역을 선택하면 업종·소비 분포·관광지별 지표를 조회할 수 있다.
- 국토통계에서 지표와 지역을 선택하면 해당 기준시점의 값과 추이를 조회하고 CSV를 내려받을 수 있다.
- 인구소멸에서 연도와 시군을 선택하면 위험·방어 요인과 행정구역별 추이를 조회할 수 있다.
- 포털 도우미의 화면 안내는 선택한 화면에 대해 질문한다. AI 데이터 질의는 사용자가 입력한 질문을 전송한다. 응답 스트림에 참고문서가 있으면 관련 문서를 확인할 수 있다.

## 데이터 조회 API

모든 조회는 HTTP GET이며 응답은 JSON이다. `period`는 YYYYMM, `year`는 YYYY이다. `dong`과 `sigun`은 각각 10자리·5자리 행정구역 코드다. 서버는 충청북도(시도 코드 43)에 속한 지역을 조회한다.

| /api/datamart 이하 경로 | 조회 조건 |
| --- | --- |
| settlement.json | period 선택 |
| commerce.json | period 선택 |
| commerce/tourism.json | targetName 선택 |
| commerce/distributions.json | period 선택. dong 또는 sigun, 또는 aggregate=true |
| commerce/industry-stats.json | ksic 필수(3자리). period와 dong 또는 sigun 선택 |
| facilities.json | service 필수(settlement 또는 commerce). period·sigun 선택 |
| land-statistics.json | 조건 없음 |
| population.json | 관리자 권한. year 선택 |
| population/history.json | 관리자 권한. sigunName 또는 sigunName과 dongName |
| population/welfare-map.json | 관리자 권한. year=2025, 행정동 단위 복지취약 지도 |
| population/welfare-detail.json | 관리자 권한. year(2024 또는 2025), 10자리 dong |
| population/welfare-grid.json | 관리자 권한. year(2024 또는 2025), 지도 범위 west·south·east·north, 다음 페이지 after |

```sh
curl -i http://localhost:8081/api/datamart/land-statistics.json
curl -i 'http://localhost:8081/api/datamart/commerce/distributions.json?aggregate=true'
curl -i 'http://localhost:8081/api/datamart/facilities.json?service=settlement'
curl -i http://localhost:8081/api/session
```

## 데이터마트 결과 연결

분석 계정은 FILE ETL의 `datasrc`를 읽고 `datamart`에 결과를 쓴다. 포털 조회 계정은 결과를 읽는다. 기존 분석 결과와 연결하는 경우 다음 진입점에서 테이블별 조회 컬럼·조건을 확인할 수 있다.

| 대상 | 조회 구현 |
| --- | --- |
| 정주환경·상권·인구소멸의 기본 결과, 이력 | [DatamartService.java](../server/src/main/java/egovframework/smartcity/datamart/DatamartService.java) |
| 상권 분포·업종 통계 | [CommerceStatisticsReader.java](../server/src/main/java/egovframework/smartcity/datamart/CommerceStatisticsReader.java) |
| 관광지·상권 | [TourismReader.java](../server/src/main/java/egovframework/smartcity/datamart/TourismReader.java) |
| 복지취약 지도·상세·격자 | [PopulationWelfareReader.java](../server/src/main/java/egovframework/smartcity/datamart/PopulationWelfareReader.java) |
| 시군 공유시설 | [SharedFacilitiesReader.java](../server/src/main/java/egovframework/smartcity/datamart/SharedFacilitiesReader.java) |
| 국토 통계 | [LandStatisticsReader.java](../server/src/main/java/egovframework/smartcity/datamart/LandStatisticsReader.java) |

```sql
SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'datamart'
ORDER BY table_name;
```

조회 서버는 분석 테이블을 만들지 않는다. 연결 설정이 없으면 `DATAMART_NOT_CONFIGURED`, 정상 연결 뒤 결과 테이블 또는 조회 데이터가 준비되지 않았으면 `DATAMART_NO_DATA`가 반환된다. DB 연결 오류는 웹 화면 및 서버 로그에서 별도로 확인한다.

국토통계 화면의 제공 범위는 국토통계지도 65종과 국토지표 141종, 총 206종이다. 화면 표시용 사전은 국토정보맵 격자수집 기준과 2025년 국토조사 국토지표 메타데이터에서 지표명·단위·공간단위를 정리한 240건(76종·164종)이다. 각 시점에서 실제로 조회할 수 있는 수치는 연결된 데이터마트에 따른다. 주요 지표의 도움말은 [지표 설명 파일](../web/public/data/land-metric-descriptions.json)에서 수정할 수 있다.

## 설치 환경 변경

- 같은 호스트에서 FILE ETL과 포털을 사용할 때는 `compose.file-etl.yaml`을 함께 적용한다. 별도 호스트에서는 접속 가능한 주소, 포트, 읽기 전용 계정을 포털의 `.env`에 설정한다.
- 충북 행정경계 기준일은 2025-10-01이며 11개 시·군, 153개 읍·면·동을 포함한다. 청주시 4개 구는 시 경계로 병합했다.
- 여러 시도의 인구소멸 집계를 함께 적재하는 경우 시도명 `ctpv_nm`을 제공한다.
- 관리자로 로그인할 수 없으면 발급자 탐색 URL, 콜백 origin과 포트, 서명된 ID 토큰의 권한 배열을 확인한다. 공용 웹·조회 서버·중계 서버의 공개 주소 설정을 일치시킨다.
- 도우미 연결은 `/api/assistant/health`로 확인한다. 아이브릭스에서 제공하는 API 기본 주소와 서버 측 접근 여부를 확인한다. HTTPS 운영 환경에서는 공용 웹과 업스트림 인증 경로 모두 TLS를 사용한다.
