# 사용자 챗봇 웹

충북도·제천시 사용자가 질문을 보내고 답변과 출처를 확인하는 웹입니다. 각 지역의 웹은 해당 테넌트의 Chat API에 연결합니다.

## 질문 전송과 답변 표시

```mermaid
sequenceDiagram
    participant UI as 사용자 대화 화면
    participant Web as 챗봇 웹 서버
    participant API as Chat API
    UI->>Web: 대화 ID와 질문 전송
    Web->>API: 질문과 첨부 정보를 보내고 스트리밍 요청
    loop 답변을 생성하는 동안
        API-->>Web: 서버 전송 이벤트(SSE)
        Web-->>UI: 수신한 이벤트 전달
    end
    UI->>UI: 답변 본문과 수신한 출처 표시
```

브라우저는 같은 웹의 `/api/v1/chat/stream`에 질문을 보냅니다. 웹 서버는 세션 쿠키에서 읽은 토큰을 Chat API 요청에 사용하고, 브라우저는 `chat-sdk`로 응답 이벤트를 처리합니다. [스트리밍 라우트](src/app/api/v1/chat/stream/route.ts) · [대화 SDK](../../packages/chat-sdk/README.md)
