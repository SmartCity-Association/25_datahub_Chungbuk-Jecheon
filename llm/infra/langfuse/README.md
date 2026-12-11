# Langfuse 저장된 보기와 지표

아이브릭스 LLM 서비스에서 기록한 대화와 RAG 실행 결과를 Langfuse에서 조회하는 기준입니다. 설정 예시는 Langfuse 자체 호스팅 버전 `3.174.1`과 Python SDK `4.6.1`을 기준으로 합니다. Compose 설정과 환경변수 예시는 `llm/`에 있습니다.

## 대화 한 건의 실행 기록 조회

```mermaid
flowchart TB
    run["질의 워커의 RAG 실행"] --> trace["실행 기록과 단계별 소요 시간"]
    run --> score["검색 성공 여부와 답변 완료 지표"]
    trace --> project["테넌트별 Langfuse 프로젝트"]
    score --> project
    project --> session["대화 ID로 한 세션의 실행 추적"]
    project --> compare["모델·프롬프트 버전별 결과 비교"]
```

## 저장된 보기 설정

Langfuse 프로젝트 화면에서 아래 조건으로 실행 기록을 필터링하고 보기를 저장합니다. 설치 환경의 `LANGFUSE_BASE_URL`로 접속해 해당 테넌트의 프로젝트를 선택합니다.

| 보기 | 조회 목적 | 필터 또는 정렬 기준 |
| --- | --- | --- |
| Trace By Session | 특정 대화 전체 흐름 추적 | `metadata.conversation_id = <conversation_id>` |
| Failed Answer Trace | 실패로 종료된 답변 추적 | `score.answer_completed = 0` 또는 오류가 기록된 실행 |
| Low Feedback | 싫어요 답변 분석 | `score.user_feedback <= 0` |
| Low Faithfulness | 환각 가능 답변 분석 | `score.faithfulness < 0.5` |
| Zero Retrieval Hit | 검색 실패 질의 분석 | `score.retrieval_hit = 0` |
| Slow RAG | 느린 RAG 병목 분석 | 응답 지연 또는 처리 시간 내림차순 |
| Prompt Version Compare | 프롬프트 버전별 품질 비교 | 그룹 기준 `metadata.prompt_version` |
| Model Version Compare | 모델별 품질 비교 | 그룹 기준 `metadata.model_name`, `metadata.embedding_model`, `metadata.reranker_model` |

## 실행 기록 메타데이터

필터와 그룹 조건에는 아래 필드 이름을 사용합니다.

| 필드 | 의미 |
|---|---|
| `tenant_id` | 지역 테넌트 |
| `conversation_id` | 대화 세션 ID |
| `message_id` | 답변 메시지 ID |
| `run_id` | 워커 요청 식별자 |
| `stream_id` | Redis 스트림 ID |
| `prompt_version` | RAG 프롬프트 버전 |
| `rag_workflow_version` | LangGraph 실행 흐름 버전 |
| `model_name` | 답변 생성 모델 |
| `embedding_model` | 임베딩 모델 |
| `reranker_model` | 재순위화 모델 |
| `retrieval_mode` | 벡터 검색 방식 |
| `sparse_provider` | 희소 벡터 검색 제공자 |
| `rerank_provider` | 재순위화 제공자 |
| `intent_type` | 질의 분류 결과 |

## 평가 지표

| 지표 | 값 | 용도 |
|---|---:|---|
| `user_feedback` | 0 또는 1 | 사용자 평가 |
| `retrieval_hit` | 0 또는 1 | 검색 결과 존재 여부 |
| `retrieval_top_score` | 제공 모델 점수 | 검색 결과 최고 점수 |
| `relevance` | 제공 모델 점수 | 검색 및 재순위화 결과의 관련성 |
| `faithfulness` | 0-1 | 답변이 근거에 부합하는 정도 |
| `answer_completed` | 0 또는 1 | RAG 작업의 최종 성공 여부 |
