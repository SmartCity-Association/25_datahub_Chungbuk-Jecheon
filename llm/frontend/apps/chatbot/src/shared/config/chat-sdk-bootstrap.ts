import { configureChatSdk } from 'chat-sdk'
import { chatPaths } from 'chat-sdk/config/chat-paths'

import { showErrorToast } from '@/shared/errors'
import { queryClient } from '@/shared/lib/query-client'
import { isCriticalError } from '@/shared/utils/error-util'

configureChatSdk({
  basePath: '/api/v1',
  queryClient,
  showErrorToast,
  isCriticalError,
  onSessionReset: async () => {
    await fetch(chatPaths.authLogout())
    queryClient.clear()
    window.location.href = '/chat'
  },
  features: { file: true, voice: true },
})
