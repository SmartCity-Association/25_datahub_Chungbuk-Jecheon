# 시범 샘플

| 파일 | 제공자 | 내용 | 이용 조건 |
| --- | --- | --- | --- |
| [stations.csv](stations.csv) | 디토닉 | 파일 적재와 NGSI-LD 위치 조회용으로 만든 합성 정거장 2건 | [Apache License 2.0](../LICENSE) |
| [resident_age.csv](analysis/resident_age.csv) | 에스피파트너스 | FILE ETL 적재 후 분석기의 DB 조회를 확인하는 합성 주민인구 2건 | [Apache License 2.0](../LICENSE) |
| [분석용 오프라인 샘플](analysis/offline/README.md) | 에스피파트너스 | 복지취약·정주환경·상권활력·인구소멸위험 분석을 실행하는 합성 입력 52개 | [Apache License 2.0](../LICENSE) |

`station_name`은 정거장명, `capacity`는 정수형 수용량, `longitude`와 `latitude`는 EPSG:4326 경위도다. [샘플 적재와 조회](../file-etl/README.md#샘플-적재와-조회)대로 실행하면 Sample A와 Sample B가 각각 수용량 12와 8로 반환된다.

공동 샘플에는 재배포가 승인된 자료와 합성 데이터만 포함한다. 공개 자료를 추가할 때는 출처와 이용 조건을 함께 기록한다.
