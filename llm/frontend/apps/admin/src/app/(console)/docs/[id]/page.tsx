import { notFound } from 'next/navigation'

import { dehydrate, HydrationBoundary, QueryClient } from '@tanstack/react-query'

import { DocumentDetailSchema, DocumentVersionListSchema } from '@/documents/types'
import { adminServerGet } from '@/infrastructure/http/server'

import DocDetailClient from './doc-detail-client'

export default async function DocDetailPage({ params }: { params: { id: string } }) {
  const queryClient = new QueryClient()
  const id = params.id

  // 삭제됐거나 없는 문서면 admin-api가 404를 준다. 그대로 두면 서버 컴포넌트가 던져
  // 500 화면이 나오므로, Next의 not-found 화면으로 넘긴다.
  // 청크는 여기서 미리 받지 않는다. 상세의 청크 아코디언은 기본 닫힘이고
  // page/page_size 를 붙여 따로 요청하므로, 여기서 받아 둔 값은 쓰이지 않는다.
  let detail, versions
  try {
    ;[detail, versions] = await Promise.all([
      adminServerGet<unknown>(`/documents/${id}`).then((value) => DocumentDetailSchema.parse(value)),
      adminServerGet<unknown>(`/documents/${id}/versions`).then((value) =>
        DocumentVersionListSchema.parse(value)
      ),
    ])
  } catch (error) {
    if (error instanceof Error && error.message.includes('404')) notFound()
    throw error
  }

  queryClient.setQueryData(['documents', 'detail', id], detail)
  queryClient.setQueryData(['documents', 'versions', id], versions)

  return (
    <HydrationBoundary state={dehydrate(queryClient)}>
      <DocDetailClient id={id} />
    </HydrationBoundary>
  )
}
