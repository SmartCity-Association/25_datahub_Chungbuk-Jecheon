# 관리자 웹

충북도와 제천시 관리자가 각 지역의 문서와 데이터소스를 등록하고 대시보드, 감사 로그, 피드백 보고서를 조회하는 웹입니다. 관리자 채팅에서는 로그인한 관리자의 권한으로 자료를 질의합니다.

## 관리 업무와 채팅 요청

```mermaid
flowchart TB
    user["관리자"] --> console["관리자 웹"]
    console -->|문서 등록 · 지표 조회| proxy["관리 API 경로"]
    console -->|채팅 토큰 발급 · 갱신| auth["채팅 인증 경로"]
    proxy --> adminApi["해당 지역의 Admin API"]
    auth --> adminApi
    console -->|질문과 관리자 토큰| chatRoute["관리자 웹의 채팅 라우트"]
    chatRoute -->|메시지 전송| chatApi["해당 지역의 Chat API"]
    chatApi -->|답변 이벤트| chatRoute
    chatRoute -->|본문 · 출처 · 후속 질문| console
```

Next.js는 `/api/admin/*`와 `/api/chat/auth/*`를 Admin API로 전달합니다. 관리자 웹이 직접 처리하는 `POST /api/chat`은 Chat API의 스트리밍 응답을 화면에 표시할 메시지로 변환합니다. [경로 설정](next.config.mjs) · [관리자 채팅 라우트](src/app/api/chat/route.ts)
