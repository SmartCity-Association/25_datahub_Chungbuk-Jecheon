import type { QueryClient } from '@tanstack/react-query';

import type { ErrorCode } from '../errors/error-code';

export interface ChatSdkFeatureFlags {
  file: boolean;
  voice: boolean;
}

export interface ChatSdkConfig {
  basePath: string;
  onSessionReset: () => void | Promise<void>;
  showErrorToast: (code: ErrorCode) => void;
  isCriticalError: (code: string) => boolean;
  queryClient: QueryClient;
  features: ChatSdkFeatureFlags;
}

let currentConfig: ChatSdkConfig | null = null;

export function configureChatSdk(config: ChatSdkConfig): void {
  currentConfig = config;
}

export function getChatSdkConfig(): ChatSdkConfig {
  if (!currentConfig) {
    throw new Error(
      'chat-sdk is not configured. Call configureChatSdk() during app bootstrap.',
    );
  }
  return currentConfig;
}
