import Link from 'next/link'
import { useRouter } from 'next/router'

import clsx from 'clsx'

import type { ChatSessionFile } from 'chat-sdk/types/chat-session'
import { cn } from '@/shared/utils/utils'

export type ChatInputMessageProps = {
  type: 'header' | 'bubble'
  query: string
  files?: ChatSessionFile[]
  reqId?: string
}

export const ChatInputMessage = ({ type, query, reqId = '' }: ChatInputMessageProps) => {
  const router = useRouter()

  const hash = router.asPath.split('#')[1]

  if (type === 'header') {
    return (
      <Link
        id={reqId}
        href={`#${hash === reqId ? '' : reqId}`}
        replace
        data-thread-type="input"
        className={clsx(
          'block w-fit border-l-4 border-l-black/60 pl-2.5 transition-colors duration-200 focus:outline-none',
          hash === reqId && 'border-l-primary [&>header]:bg-accent-soft'
        )}
      >
        <header className="line-clamp-2 whitespace-pre-wrap rounded-sm px-1 py-0.5 text-[20px] font-medium leading-tight transition-colors duration-200">
          {query}
        </header>
        {/* TODO files */}
      </Link>
    )
  }

  if (type === 'bubble') {
    return (
      <div className="flex justify-end">
        <Link
          id={reqId}
          href={`#${hash === reqId ? '' : reqId}`}
          replace
          data-thread-type="input"
          className="relative focus:outline-none"
        >
          <div
            className={cn(
              'max-w-[384px] rounded-xl bg-[#E4EFFF] px-4 py-3 transition-colors duration-200 2xl:max-w-[464px]',
              hash === reqId && 'bg-primary [&>p]:text-primary-foreground'
            )}
          >
            <p className="text-primary/85 whitespace-pre-wrap break-all text-[15px] transition-colors duration-200">
              {query}
            </p>
          </div>
        </Link>
      </div>
    )
  }
}
