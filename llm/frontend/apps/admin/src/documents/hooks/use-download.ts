import { useMutation } from '@tanstack/react-query'
import axios from 'axios'
import { toast } from 'sonner'

import { documentsService } from '../services'

/**
 * 다운로드 URL 발급 실패 메시지.
 *
 * 백엔드 작업 5부터 문서 접근 거부는 403이 아니라 **404**로 내려온다(공개 범위 미달·비소유 모두).
 * 다른 사람의 문서가 존재한다는 사실 자체를 숨기려는 설계라, FE도 "없는 문서" 하나로 처리한다.
 */
function downloadErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    if (error.response?.status === 404) return '문서를 찾을 수 없습니다.'
    if (error.response?.status === 401) return '세션이 만료되었습니다. 다시 로그인해 주세요.'
  }
  return '파일 다운로드에 실패했습니다.'
}

export function useDownloadDocument() {
  return useMutation({
    mutationFn: (id: string) => documentsService.getDownloadUrl(id),
    onSuccess: (data) => {
      if (data.download_url) {
        // 새 창(또는 현재 창)에서 다운로드 트리거
        window.open(data.download_url, '_blank')
      }
    },
    onError: (err) => {
      console.error('Download failed', err)
      toast.error(downloadErrorMessage(err))
    },
  })
}
