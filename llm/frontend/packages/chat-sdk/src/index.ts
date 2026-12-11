// chat-sdk public barrel — Phase 별로 export를 채운다.

// Phase 2: config · 경로 빌더
export {
  configureChatSdk,
  getChatSdkConfig,
  type ChatSdkConfig,
  type ChatSdkFeatureFlags,
} from './config/chat-sdk-config';
export { chatPaths } from './config/chat-paths';

// Phase 3: 무의존 leaf — 에러 코드
export { ErrorCode, isErrorCode } from './errors/error-code';
