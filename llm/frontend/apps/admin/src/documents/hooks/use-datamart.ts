import { useMutation, useQueryClient } from '@tanstack/react-query'

import { documentsService } from '../services'

import type { DatamartRegisterPayload } from '../types'

/** 테이블 존재·조회 권한 확인. 저장하지 않으므로 캐시를 건드리지 않는다. */
export function useValidateDatamartTable() {
  return useMutation({
    mutationFn: (tableName: string) => documentsService.validateDatamartTable(tableName),
  })
}

/**
 * 데이터마트 등록. 서버가 201 로 바로 완료를 돌려주므로(status=indexed)
 * 업로드 큐(useDocumentUpload)와 작업 상태 polling 을 거치지 않고 목록만 다시 불러온다.
 */
export function useRegisterDatamartTable() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: DatamartRegisterPayload) =>
      documentsService.registerDatamartTable(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['documents'] })
    },
  })
}
