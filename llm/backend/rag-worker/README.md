# 질의 워커 (RAG Worker)

질의 워커는 대화 API가 테넌트의 질의 큐에 등록한 질문을 처리합니다. 충북도와 제천시는 같은 처리 단계를 사용하며, 테넌트 ID에 따라 해당 지역의 질의 그래프와 프롬프트 구성을 선택합니다.

## 질의 처리 흐름

```mermaid
flowchart TB
    queue["테넌트 질의 큐"] --> tenantGraph["충북도 또는 제천시 그래프 선택"]
    tenantGraph --> guard{"입력 안전 검사"}
    guard -->|차단| blocked["차단 응답"]
    guard -->|통과| route{"질문 의도 분석"}
    route -->|일반 대화| general["대화 문맥 구성"]
    route -->|문서 검색| search["Qdrant 검색 · 문서 관련성 평가"]
    route -->|데이터 조회| sql["데이터셋 선택 · SQL 검증·조회"]
    sql -->|문서 검색으로 전환할 때| search
    general --> answer["답변 생성"]
    search --> answer
    sql -->|조회 결과| answer
    answer --> output["출력 안전 검사 · 응답 마무리"]
```

검색은 테넌트와 문서의 공개 범위를 반영합니다. 데이터 질의는 등록된 데이터셋을 사용하며, 외부 데이터마트 항목은 해당 데이터베이스에서 읽습니다. 스트리밍 요청에서는 워커가 진행 상태와 응답을 Redis Streams에 기록합니다. [질의 작업](app/tasks/query.py) · [그래프 분기](app/graphs/builders.py) · [충북도 그래프](app/graphs/chungbuk_do.py) · [제천시 그래프](app/graphs/jecheon_si.py)

테넌트별 운영 프롬프트는 설치 환경에서 제공합니다. [외부 프롬프트 설정](../../docs/실행순서.md)
