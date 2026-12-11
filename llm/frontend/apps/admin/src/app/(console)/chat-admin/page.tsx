'use client'

import { useState } from 'react'

import { FileSearch, Plus } from 'lucide-react'

import { AdminChatPanel } from '@/chat-admin/components/admin-chat-panel'
import type { SessionQueryType } from '@/chat-admin/types'
import { PageHeader } from '@/shared/components/admin/page-header'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'

export default function AdminChatPage() {
  const [resetSignal, setResetSignal] = useState(0)
  const [queryType, setQueryType] = useState<SessionQueryType>('CONVERSATION')
  // 헤더에 표시할 값 — 패널이 알려주는 "현재 열린 대화"의 실제 세션 유형.
  const [activeSessionType, setActiveSessionType] = useState<SessionQueryType>('CONVERSATION')

  // 두 버튼 모두 "새 대화 시작"이다. 세션 유형은 대화 생성 시 서버에서 고정되므로
  // 유형을 바꾸려면 반드시 새 대화로 열려야 한다(resetSignal 증가 → 패널 초기화).
  const startConversation = (type: SessionQueryType) => {
    setQueryType(type)
    setActiveSessionType(type)
    setResetSignal((value) => value + 1)
  }

  const isDocumentSession = activeSessionType === 'DOCUMENT'

  return (
    <>
      <PageHeader
        title="관리자 전용 채팅"
        titleBadge={
          <Badge tone={isDocumentSession ? 'brand' : 'neutral'}>
            {isDocumentSession ? '문서 기반 질의' : '일반 질의'}
          </Badge>
        }
        subtitle="대민용 서비스와 같은 조건으로 동작합니다."
        right={
          <>
            <Button
              variant={isDocumentSession ? 'default' : 'secondary'}
              size="sm"
              aria-pressed={isDocumentSession}
              onClick={() => startConversation('DOCUMENT')}
            >
              <FileSearch className="h-[15px] w-[15px]" strokeWidth={1.7} />
              문서 기반 질의
            </Button>
            <Button
              variant={isDocumentSession ? 'secondary' : 'default'}
              size="sm"
              aria-pressed={!isDocumentSession}
              onClick={() => startConversation('CONVERSATION')}
            >
              <Plus className="h-[15px] w-[15px]" strokeWidth={1.7} />새 대화
            </Button>
          </>
        }
      />

      <main className="bg-surface-muted flex min-h-0 flex-1 flex-col overflow-hidden p-5 lg:px-7 lg:pb-6">
        <AdminChatPanel
          resetSignal={resetSignal}
          queryType={queryType}
          onActiveSessionTypeChange={setActiveSessionType}
        />
      </main>
    </>
  )
}
