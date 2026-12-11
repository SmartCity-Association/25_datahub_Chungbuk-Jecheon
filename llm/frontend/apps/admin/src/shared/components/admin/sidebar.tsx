'use client'

import Link from 'next/link'
import { usePathname, useRouter } from 'next/navigation'

import {
  Link as LinkIcon,
  Home,
  FileText,
  ShieldAlert,
  LogOut,
  MessageSquareWarning,
  MessageSquareText,
} from 'lucide-react'

import { useAuth } from '@/auth/hooks/use-auth'
import { useAuthActions } from '@/auth/hooks/use-auth-actions'
import { cn } from '@/lib/utils'
import { useObservabilityLinks } from '@/observability/hooks/use-links'
import { APP_TITLE } from '@/shared/constants/app-meta'

import type { LucideIcon } from 'lucide-react'

type NavItem = {
  id: string
  label: string
  href: string
  icon: LucideIcon
  badge?: string
  external?: boolean
}

export function Sidebar() {
  const router = useRouter()
  const pathname = usePathname()

  const { user, isAuthenticated } = useAuth()
  const { logout } = useAuthActions()
  const { data: observabilityLinks } = useObservabilityLinks()

  if (!isAuthenticated) return null

  const NAV: { group: string; items: NavItem[] }[] = [
    {
      group: '운영',
      items: [
        { id: 'dashboard', label: '대시보드', href: '/dashboard', icon: Home },
        { id: 'docs', label: '문서 관리', href: '/docs', icon: FileText, badge: '' },
        {
          id: 'reports-feedback',
          label: '품질 리포트',
          href: '/reports/feedback',
          icon: MessageSquareWarning,
        },
        { id: 'chat-admin', label: '관리자 채팅', href: '/chat-admin', icon: MessageSquareText },
      ],
    },
    {
      group: '관리',
      items: [
        { id: 'audit', label: '감사 로그', href: '/audit', icon: ShieldAlert },
      ],
    },
    {
      group: '바로가기',
      items:
        observabilityLinks?.map((link) => ({
          id: link.key,
          label: link.label,
          href: link.url,
          icon: LinkIcon,
          external: link.open_in === 'new_tab',
        })) ?? [],
    },
  ]

  return (
    <aside className="border-hairline bg-surface-muted flex w-56 flex-shrink-0 flex-col border-r">
      {/* brand */}
      <button
        type="button"
        className="flex w-full items-center gap-2.5 px-[18px] pb-4 pt-5 text-left"
        onClick={() => router.push('/dashboard')}
      >
        <div className="flex flex-col leading-[1.15]">
          <span className="text-ink text-[13.5px] font-semibold -tracking-[0.2px]">
            {APP_TITLE}
          </span>
          <span className="text-ink-faint mt-0.5 text-[11px]">Admin Console</span>
        </div>
      </button>

      {/* nav */}
      <nav className="flex-1 overflow-y-auto px-2.5 pb-4">
        {NAV.map((g) => {
          if (g.items.length === 0) return null

          return (
            <div key={g.group} className="mb-3.5">
              <div className="text-2xs text-ink-faint px-2 pb-1 pt-2 font-semibold uppercase tracking-[0.5px]">
                {g.group}
              </div>
              {g.items.map((it) => {
                const isActive = pathname?.startsWith(it.href) && !it.external
                const Icon = it.icon

                if (it.external) {
                  return (
                    <a
                      key={it.id}
                      href={it.href}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-ink-muted hover:bg-surface/60 mb-px flex items-center gap-2.5 rounded-md px-2 py-1.5 text-[13px] leading-tight transition-colors"
                    >
                      <Icon className="text-ink-faint h-[15px] w-[15px]" strokeWidth={1.7} />
                      <span className="flex-1">{it.label}</span>
                    </a>
                  )
                }

                return (
                  <Link
                    key={it.id}
                    href={it.href}
                    className={cn(
                      'flex items-center gap-2.5 rounded-md px-2 py-1.5 text-[13px] leading-tight',
                      'mb-px transition-colors',
                      isActive
                        ? 'bg-surface text-ink shadow-card ring-hairline font-medium ring-1'
                        : 'text-ink-muted hover:bg-surface/60'
                    )}
                  >
                    <Icon
                      className={cn(
                        'h-[15px] w-[15px]',
                        isActive ? 'text-brand' : 'text-ink-faint'
                      )}
                      strokeWidth={1.7}
                    />
                    <span className="flex-1">{it.label}</span>
                    {it.badge && (
                      <span className="tabular text-2xs text-ink-faint">{it.badge}</span>
                    )}
                  </Link>
                )
              })}
            </div>
          )
        })}
      </nav>

      {/* footer user */}
      <div className="border-hairline flex flex-col border-t p-2">
        <div className="flex items-center gap-2.5 px-1 py-1.5">
          <div className="bg-hairline text-ink-muted flex h-[26px] w-[26px] items-center justify-center rounded-full text-[11px] font-semibold">
            {user?.username ? user.username.substring(0, 2).toUpperCase() : 'U'}
          </div>
          <div className="flex min-w-0 flex-1 flex-col leading-[1.2]">
            <span className="text-ink truncate text-[12.5px] font-medium">
              {user?.username ?? '알 수 없는 사용자'}
            </span>
            <span className="text-2xs text-ink-faint mt-0.5 truncate">{user?.role}</span>
          </div>
        </div>

        <button
          onClick={logout}
          className="mt-1 flex items-center gap-2.5 rounded-md px-2 py-1.5 text-[13px] text-red-600 transition-colors hover:bg-red-50"
        >
          <LogOut className="h-[15px] w-[15px]" strokeWidth={1.7} />
          <span>로그아웃</span>
        </button>
      </div>
    </aside>
  )
}
