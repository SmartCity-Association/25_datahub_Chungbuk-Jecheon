'use client'

import React, { createContext, useCallback, useEffect, useMemo } from 'react'

import { useRouter } from 'next/navigation'

import { useQueryClient } from '@tanstack/react-query'
import { Loader2 } from 'lucide-react'

import { API_CONFIG } from '@/infrastructure/http/api-config'

import { ensureAdminChatToken } from '../admin-chat-token-refresh'
import { adminChatTokenStore } from '../admin-chat-token-store'
import { useMe } from '../hooks/use-me'
import { authService } from '../services'
import { Me } from '../types'

export interface AuthState {
  user: Me | null
  isLoading: boolean
  isAuthenticated: boolean
}

export interface AuthActions {
  login: () => void
  logout: () => Promise<void>
}

export const AuthStateContext = createContext<AuthState | undefined>(undefined)
export const AuthActionsContext = createContext<AuthActions | undefined>(undefined)

export function AuthProvider({
  children,
  initialUser,
}: {
  children: React.ReactNode
  initialUser?: Me
}) {
  const router = useRouter()
  const queryClient = useQueryClient()
  const { data: user, isLoading } = useMe(initialUser)

  // 라우트 가드: 인증 확인 완료 후 미인증 시 /login 으로 이동
  useEffect(() => {
    if (isLoading) return
    if (!user) {
      router.push('/login')
    }
  }, [isLoading, user, router])

  // 403 권한 없음 이벤트 구독 → /forbidden 라우팅
  useEffect(() => {
    const handleForbidden = () => {
      router.push('/forbidden')
    }
    window.addEventListener('auth:forbidden', handleForbidden)
    return () => {
      window.removeEventListener('auth:forbidden', handleForbidden)
    }
  }, [router])

  // 로그인한 사용자면 진입 화면과 무관하게 여기서 토큰을 확보한다.
  //
  // 발급(/auth/chat/admin)을 부른다. Refresh가 아니다.
  // Access Token은 메모리에만 있어 F5마다 사라지고, Refresh Cookie는 HttpOnly라
  // 프론트가 존재 여부를 알 수 없다. 그래서 "최초인지 F5인지" 판단할 근거가 없는데,
  // Refresh를 먼저 부르면 최초 로그인에서는 쿠키가 아직 없어 401이 확정된다
  // (Refresh Cookie는 로그인 콜백이 아니라 발급 API가 심는다).
  // 발급은 상태와 무관하게 성공하므로 분기 자체가 필요 없다.
  //
  // 반드시 ensureAdminChatToken을 거친다. authService를 직접 부르면 StrictMode의
  // effect 이중 실행이 발급을 두 번 내보내고, 앞의 family가 폐기되어
  // "Refresh token reuse detected" 회귀로 이어진다.
  useEffect(() => {
    if (!user) {
      adminChatTokenStore.clear()
      return
    }
    void ensureAdminChatToken()
  }, [user])

  const state = useMemo<AuthState>(
    () => ({
      user: user ?? null,
      isLoading,
      isAuthenticated: !!user,
    }),
    [user, isLoading]
  )

  const login = useCallback(() => {
    window.location.href = `${API_CONFIG.BASE_URL}/auth/login`
  }, [])

  const logout = useCallback(async () => {
    // chat 로그아웃이 실패해도 세션 로그아웃은 반드시 부른다.
    // /auth/logout이 세션과 함께 refresh token도 폐기하므로 여기서 멈추면 서버 세션만 남는다.
    try {
      await authService.logoutAdminChat()
    } catch (e) {
      console.error('Admin chat logout failed', e)
    } finally {
      adminChatTokenStore.clear()
    }

    // 포털 세션까지 끝내야 다음 로그인에서 포털 로그인 화면이 나온다.
    // 포털은 로그아웃 후 callback을 거쳐 포털 로그인 화면으로 돌려보낸다.
    let nextUrl = '/login'
    try {
      const { logout_url: logoutUrl } = await authService.logout()
      if (logoutUrl) nextUrl = logoutUrl
    } catch (e) {
      console.error('Logout failed', e)
    }

    // useMe는 staleTime이 Infinity이고, Next 라우터 캐시는 콘솔 레이아웃을 들고 있다.
    // router.push로 가면 뒤로 가기에서 이전 사용자 화면이 복원되므로
    // 401 처리(infrastructure/http/client.ts)와 같이 캐시를 비우고 전체 이동한다.
    queryClient.clear()
    window.location.href = nextUrl
  }, [queryClient])

  const actions = useMemo<AuthActions>(() => ({ login, logout }), [login, logout])

  // 인증 확인 중: 콘솔 노출 방지를 위해 스피너 표시
  if (isLoading) {
    return (
      <div className="flex h-screen w-screen items-center justify-center">
        <Loader2 className="text-ink-faint size-6 animate-spin" />
      </div>
    )
  }

  // 미인증: useEffect redirect 진행 중이므로 아무것도 렌더하지 않음
  if (!user) {
    return null
  }

  return (
    <AuthStateContext.Provider value={state}>
      <AuthActionsContext.Provider value={actions}>{children}</AuthActionsContext.Provider>
    </AuthStateContext.Provider>
  )
}
