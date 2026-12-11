'use client'

import axios from 'axios'

import { redirectToLogin } from '@/infrastructure/http/session-redirect'

import { adminChatTokenStore } from './admin-chat-token-store'
import { authService } from './services'

import type { AdminChatToken } from './types'

/**
 * 관리자 챗봇 토큰 복구의 단일 진입점.
 *
 * admin-api의 refresh는 1회용이고, 이미 rotate된 토큰이 다시 오면 재사용 공격으로 보고
 * family 전체를 폐기한다(chat_tokens.py `Refresh token reuse detected`). 그래서 같은 쿠키로
 * refresh가 두 번 나가면 방금 받은 새 토큰까지 같이 죽는다.
 *
 * 호출처가 둘(AuthProvider 초기화 / adminChatFetch의 401 재시도)이고 StrictMode는 effect를
 * 두 번 돌리므로, 진행 중인 요청을 공유하는 single-flight를 여기 한 곳에 둔다.
 */

let refreshInFlight: Promise<AdminChatToken> | null = null
let issueInFlight: Promise<AdminChatToken> | null = null

function isUnauthorized(error: unknown): boolean {
  return axios.isAxiosError(error) && error.response?.status === 401
}

/** 진행 중인 refresh가 있으면 새로 보내지 않고 그 결과를 함께 기다린다. */
export function refreshAdminChatTokenOnce(): Promise<AdminChatToken> {
  if (!refreshInFlight) {
    refreshInFlight = authService.refreshAdminChatToken().finally(() => {
      refreshInFlight = null
    })
  }
  return refreshInFlight
}

/** 재발급도 같은 이유로 합친다. 매번 새 family를 만들어 폐기 키만 쌓이는 것을 막는다. */
export function issueAdminChatTokenOnce(): Promise<AdminChatToken> {
  if (!issueInFlight) {
    issueInFlight = authService.issueAdminChatToken().finally(() => {
      issueInFlight = null
    })
  }
  return issueInFlight
}

/**
 * 재발급은 관리자 세션을 요구하므로, 여기서 받은 401만 세션이 끝났다는 근거가 된다.
 * 5xx·네트워크 오류는 세션 상태를 알 수 없어 로그인 화면으로 보내지 않는다.
 */
async function issueAndStoreToken(): Promise<string | null> {
  try {
    adminChatTokenStore.set(await issueAdminChatTokenOnce())
    return adminChatTokenStore.authorizationHeader()
  } catch (error) {
    adminChatTokenStore.clear()
    if (isUnauthorized(error)) redirectToLogin()
    return null
  }
}

/**
 * 메모리에 토큰이 없을 때의 최초 확보 경로.
 *
 * Refresh가 아니라 발급을 부른다. Refresh Cookie는 HttpOnly라 존재 여부를 알 수 없고,
 * 최초 로그인에는 아직 심기지도 않아 Refresh를 먼저 부르면 401이 확정된다.
 * 발급은 쿠키 유무와 무관하게 성공하므로 분기가 필요 없다.
 *
 * AuthProvider와 adminChatFetch가 동시에 불러도 issueAdminChatTokenOnce의 single-flight가
 * 하나로 합쳐 준다. 그래서 화면이 프로바이더보다 먼저 떠도 발급은 1회다.
 */
export async function ensureAdminChatToken(): Promise<string | null> {
  const existing = adminChatTokenStore.authorizationHeader()
  if (existing) return existing

  return issueAndStoreToken()
}

/**
 * 이미 받은 Access Token이 만료되어 401이 났을 때의 갱신 경로.
 * refresh로 토큰을 되살리고, refresh가 401이면(만료·family 폐기) 재발급까지 시도한다.
 * 관리자 세션 쿠키는 그대로인데 챗봇 토큰만 죽은 상황에서 재로그인을 요구하지 않기 위한 경로다.
 * 성공하면 스토어에 넣고 Authorization 헤더를, 실패하면 스토어를 비우고 null을 준다.
 * 재발급까지 401이면 세션이 끝난 것이므로 로그인 화면으로 보낸다.
 */
export async function restoreAdminChatToken(): Promise<string | null> {
  try {
    adminChatTokenStore.set(await refreshAdminChatTokenOnce())
    return adminChatTokenStore.authorizationHeader()
  } catch (error) {
    if (!isUnauthorized(error)) {
      adminChatTokenStore.clear()
      return null
    }
  }

  return issueAndStoreToken()
}
