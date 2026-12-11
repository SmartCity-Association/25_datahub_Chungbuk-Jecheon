# 대화 SDK

사용자 챗봇 웹에서 대화 목록과 이력을 관리하고 파일 첨부, 질문 전송, 스트리밍 답변 표시를 구현할 때 사용하는 TypeScript 패키지입니다.

## 답변 이벤트 처리

```mermaid
flowchart TB
    view["대화 화면"] -->|질문 전송| action["useStreamingActions"]
    action -->|앱에서 지정한 경로로 요청| stream["웹의 스트리밍 라우트"]
    stream -->|응답 본문| reader["SSE 읽기"]
    reader -->|이벤트 단위로 전달| processor["이벤트 처리"]
    processor -->|답변 · 출처 · 후속 질문 갱신| state["대화 상태"]
    state -->|메시지 표시| view
```

앱은 초기화할 때 `configureChatSdk`로 API 기본 경로와 세션·오류 처리 방식을 지정합니다. 응답 처리기는 서버가 보낸 이벤트를 화면의 대화 상태에 반영합니다. [앱 설정](src/config/chat-sdk-config.ts) · [질문 전송](src/hooks/use-streaming-action.ts) · [이벤트 처리](src/lib/sse-processor.ts)
