'use client'

import { API_CONFIG } from '@/infrastructure/http/api-config'
import { Button } from '@/shared/components/ui/button'

// AUTH_ENABLED=false(로컬 개발)일 때 BFF 로그인 엔드포인트가 비활성화된다.
// 이 경우 /auth/me 는 세션 없이 dev superadmin 을 반환하므로 /dashboard 로 직접 진입한다.
const IS_AUTH_ENABLED = process.env.NEXT_PUBLIC_AUTH_ENABLED !== 'false'

export default function LoginPage() {
  const handleLogin = () => {
    if (IS_AUTH_ENABLED) {
      window.location.href = `${API_CONFIG.BASE_URL}/auth/login`
    } else {
      window.location.href = '/dashboard'
    }
  }

  return (
    <div className="w-full max-w-md space-y-8 rounded-xl bg-white p-10 shadow-lg text-center">
      <div>
        <h2 className="mt-6 text-3xl font-extrabold text-gray-900">Admin Console</h2>
        <p className="mt-2 text-sm text-gray-600">
          {IS_AUTH_ENABLED
            ? '관리자 계정으로 로그인해 주세요.'
            : '[개발 모드] 인증이 비활성화되어 있습니다.'}
        </p>
      </div>
      <Button
        onClick={handleLogin}
        className="w-full bg-blue-600 hover:bg-blue-700 text-white font-bold py-2 px-4 rounded"
      >
        {IS_AUTH_ENABLED ? '로그인' : '대시보드로 이동'}
      </Button>
    </div>
  )
}
