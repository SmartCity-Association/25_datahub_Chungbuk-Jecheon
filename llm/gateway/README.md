# 챗봇 게이트웨이

지역별 Nginx 게이트웨이는 요청 경로에 따라 같은 테넌트의 챗봇 웹, Chat API, Admin API로 요청을 전달합니다. 관리자 웹 화면은 별도 서비스 주소로 접속합니다.

## 요청 경로

```mermaid
flowchart LR
    entry["테넌트 게이트웨이"] -->|기본 경로| web["챗봇 웹"]
    entry -->|대화 · RAG 질의| chat["Chat API"]
    entry -->|관리 API · 관리자 채팅 인증| admin["Admin API"]
    entry -->|상태 확인| health["게이트웨이가 직접 응답"]
```

| 외부 경로 | 처리 |
| --- | --- |
| `/api/chat/*`, `/api/rag/*` | Chat API가 대화와 질의를 처리합니다. `/api/rag/query/stream`은 응답 버퍼링을 끄고 이벤트를 전달합니다. |
| `/api/chat/auth/admin`, `/api/chat/auth/refresh`, `/api/chat/auth/logout` | Admin API가 관리자 채팅 토큰의 발급·갱신·로그아웃을 처리합니다. |
| `/api/admin/*` | Admin API가 처리합니다. 데이터소스 적재와 문서 업로드 경로에는 별도 요청 크기 제한을 적용합니다. |
| `/health` | 게이트웨이 자체의 상태 응답을 반환합니다. |

[요청 경로 설정](conf.d/chatbot.conf) · [서비스 연결 설정](conf.d/upstream.conf)
