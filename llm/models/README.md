# 오프라인 모델 저장소

폐쇄망에서 사용하는 모델 파일은 `llm/models/` 아래에 배치합니다. 모델 제공처에서 허용한 가중치와 토크나이저를 반입 환경에 준비합니다.

## 모델 파일과 사용처

```mermaid
flowchart LR
    llm["llm/"] --> gen["언어 모델로 답변 생성"]
    embedding["embedding/"] --> vector["문서와 질문의 임베딩 생성"]
    reranker["reranker/"] --> rank["검색 후보의 관련도 재평가"]
    guard["guard/"] --> safety["사용자 입력의 안전성 판정"]
```

각 경로에는 해당 엔진이 읽을 모델 파일을 배치합니다. [모델 엔진 기동 흐름](../engines/README.md)

## 디렉터리 구조

```
models/
├── llm/                    # LLM 모델 (gemma-4-26B-A4B-it-AWQ-4bit)
├── embedding/              # 임베딩 모델 (KURE-v1)
├── reranker/               # 리랭커 모델 (BGE-Reranker-v2-m3)
└── guard/                  # 입력 가드 모델 (SGuard-JailbreakFilter-2B-v1)
```

## 모델 준비

사용할 모델을 공급처의 배포 조건에 따라 직접 확보한 뒤, 가중치와 토크나이저를 아래 표에 대응하는 하위 디렉터리에 배치합니다. 자체 서버가 이미 있다면 충북 환경 파일에 모델의 URL과 이름을 지정합니다. 로컬 파일 처리 CLI의 DOCX 확인에는 챗봇 모델 가중치가 필요하지 않습니다.

## 모델과 연동 기능

| 모델 | 용도 | 제공 경로 또는 반입 방식 |
|------|------|-------------------|
| gemma-4-26B-A4B-it-AWQ-4bit | LLM 추론 | 별도 오프라인 반입 |
| KURE-v1 | 텍스트 임베딩 | 별도 오프라인 반입 |
| BGE-Reranker-v2-m3 | 검색 결과 재순위화 | BAAI/bge-reranker-v2-m3 |
| SGuard-JailbreakFilter-2B-v1 | 입력 가드(프롬프트 인젝션·악성/공격 구문 탐지) | SamsungSDS-Research/SGuard-JailbreakFilter-2B-v1 |

`engines/*-engine.sh`는 각 모델을 vLLM OpenAI 호환 엔드포인트로 실행하고, 서비스에서는 `llm-model`, `embedding-model`, `reranker-model`, `jailbreak-model`을 모델 식별자로 사용합니다.
