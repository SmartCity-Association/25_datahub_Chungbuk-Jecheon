'use client'

import { ExternalLink, Link2, ShieldAlert } from 'lucide-react'

import { useLinkPreview } from 'chat-sdk/hooks/use-link-preview'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from '@/shared/ui/atom/alert-dialog'
import { cn } from '@/shared/utils/utils'

type LinkPreviewCardProps = {
  href: string
  className?: string
}

export function LinkPreviewCard({ href, className }: LinkPreviewCardProps) {
  const { data, isLoading, isError } = useLinkPreview(href, true)
  const destination = getDestination(href)

  if (isLoading) {
    return <LinkPreviewSkeleton />
  }

  const hasPreview = !isError && !!data

  return (
    <AlertDialog>
      <AlertDialogTrigger asChild>
        <button
          type="button"
          className={cn(
            'group flex h-full w-full gap-3 rounded-xl border border-zinc-200 bg-white p-3 text-left shadow-sm transition hover:border-blue-200 hover:bg-blue-50/30 hover:shadow-md',
            className
          )}
          aria-label={`${destination.hostname} 외부 링크 열기`}
        >
          {hasPreview && data.image ? (
            // 외부 이미지는 브라우저가 직접 조회하지 않도록 서버 프록시 적용 전까지 표시하지 않는다.
            <span className="flex size-20 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-blue-50 to-zinc-100 text-blue-600">
              <Link2 className="size-7" aria-hidden="true" />
            </span>
          ) : (
            <span className="flex size-20 shrink-0 items-center justify-center rounded-lg bg-zinc-100 text-zinc-500">
              <Link2 className="size-7" aria-hidden="true" />
            </span>
          )}
          <span className="flex min-w-0 flex-1 flex-col">
            <span className="flex items-start justify-between gap-2">
              <span className="line-clamp-1 text-sm font-semibold text-zinc-900">
                {hasPreview ? data.title || '외부 링크' : '외부 링크'}
              </span>
              <ExternalLink
                className="mt-0.5 size-4 shrink-0 text-zinc-400 group-hover:text-blue-600"
                aria-hidden="true"
              />
            </span>
            <span className="mt-1 line-clamp-2 text-xs leading-5 text-zinc-500">
              {hasPreview ? data.description || destination.path : destination.path}
            </span>
            <span className=" flex items-center gap-1.5 truncate pt-2 text-[11px] font-medium text-zinc-500">
              {destination.hostname} · 외부 사이트
            </span>
          </span>
        </button>
      </AlertDialogTrigger>
      <AlertDialogContent className="max-w-md border-zinc-200 bg-white text-zinc-900 shadow-2xl">
        <AlertDialogHeader>
          <AlertDialogDescription className="flex space-x-1">
            <ShieldAlert className="size-5" aria-hidden="true" />
            <AlertDialogTitle>외부 사이트로 이동합니다</AlertDialogTitle>
          </AlertDialogDescription>
          <AlertDialogDescription>
            이 링크는 서비스 외부의 웹사이트로 연결됩니다.
            <br /> 주소를 확인한 후 이동해 주세요.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <div className="rounded-lg border border-zinc-200 bg-zinc-50 p-3">
          <p className="break-all text-sm font-semibold text-zinc-900">{destination.hostname}</p>
          <p className="mt-1 break-all text-xs leading-5 text-zinc-500">{href}</p>
        </div>
        <AlertDialogFooter>
          <AlertDialogCancel className="bg-white text-zinc-700 hover:bg-zinc-100">
            취소
          </AlertDialogCancel>
          <AlertDialogAction asChild>
            <a
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              className="bg-blue-600 text-white hover:bg-blue-700"
            >
              사이트로 이동
              <ExternalLink className="ml-1.5 size-4" aria-hidden="true" />
            </a>
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}

function getDestination(href: string) {
  try {
    const url = new URL(href)
    return {
      hostname: url.hostname,
      path: `${url.pathname}${url.search}` || '/',
    }
  } catch {
    return { hostname: '주소를 확인할 수 없음', path: href }
  }
}

function LinkPreviewSkeleton() {
  return (
    <span className="flex h-full items-center gap-3 rounded-lg border border-zinc-100 p-3">
      <span className="size-16 shrink-0 animate-pulse rounded bg-zinc-100" />
      <span className="flex flex-1 flex-col gap-2">
        <span className="h-4 w-2/3 animate-pulse rounded bg-zinc-100" />
        <span className="h-3 w-full animate-pulse rounded bg-zinc-100" />
      </span>
    </span>
  )
}
