'use client'

import { useRouter } from 'next/navigation'

import { Button } from '@/shared/components/ui/button'

export default function ForbiddenPage() {
  const router = useRouter()

  return (
    <div className="flex h-screen w-full items-center justify-center bg-gray-50">
      <div className="w-full max-w-md space-y-6 rounded-xl bg-white p-10 shadow-lg text-center">
        <div>
          <h2 className="text-3xl font-extrabold text-red-600">권한이 없습니다</h2>
          <p className="mt-4 text-sm text-gray-600">
            이 페이지에 접근할 수 있는 권한이 부족합니다.
          </p>
        </div>
        <Button
          onClick={() => router.push('/')}
          className="w-full bg-gray-800 hover:bg-gray-900 text-white"
        >
          홈으로 돌아가기
        </Button>
      </div>
    </div>
  )
}
