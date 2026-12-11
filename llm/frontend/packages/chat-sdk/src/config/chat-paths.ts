import { getChatSdkConfig } from './chat-sdk-config';

function base(): string {
  return getChatSdkConfig().basePath;
}

// 실제 사용처(계획서 7-4)와 1:1 매핑되는 경로 빌더.
export const chatPaths = {
  chat: () => `${base()}/chat`,
  authLogout: () => `${base()}/auth/logout`,
  stream: () => `${base()}/chat/stream`,
  messageStream: (conversationId: string, streamId: string) =>
    `${base()}/chat/messages/${conversationId}/stream/${streamId}`,
  conversation: (conversationId: string) =>
    `${base()}/chat/conversations/${conversationId}`,
  linkPreview: (url: string) =>
    `${base()}/link-preview?url=${encodeURIComponent(url)}`,
  export: (conversationId: string, queryString = '') =>
    `${base()}/chat/export/${encodeURIComponent(conversationId)}${queryString ? `?${queryString}` : ''}`,
};
