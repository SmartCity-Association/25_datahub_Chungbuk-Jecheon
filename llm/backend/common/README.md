# 백엔드 공통 모듈

`llm-rag-common`은 두 API와 두 워커가 가져다 쓰는 Python 패키지입니다. 각 서비스에서 어떤 기능을 공유하는지 아래에 표시했습니다.

```mermaid
flowchart TB
    chat["대화 API"] --> auth["인증 · 요청 미들웨어"]
    admin["관리자 API"] --> auth
    chat --> usage["KPI 이벤트 · 토큰 사용량 집계"]
    admin --> usage
    ingest["문서 적재 워커"] --> pii["개인정보 마스킹"]
    rag["질의 워커"] --> pii
    ingest --> prompts["외부 프롬프트 파일 읽기"]
    rag --> prompts
```

인증과 요청 미들웨어는 HTTP 요청을 처리하는 API에서 사용합니다. 적재·질의 워커는 공통 마스킹 규칙을 사용하고, 설치 환경에서 제공하는 프롬프트 파일을 같은 방식으로 읽습니다. 네 서비스의 구조화 로그도 공통 모듈에서 설정합니다. [인증](common/auth.py) · [개인정보 마스킹](common/pii.py) · [외부 프롬프트 로더](common/prompt_files.py) · [로그 설정](common/logging.py)
