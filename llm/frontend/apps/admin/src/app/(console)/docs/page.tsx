import { PageHeader } from '@/shared/components/admin/page-header'
import { DocsSearchHeader } from '@/shared/components/docs/docs-search-header'
import { DocsTable } from '@/shared/components/docs/docs-table'
import { DocsToolbar } from '@/shared/components/docs/docs-toolbar'
import { PendingUploadsPanel } from '@/shared/components/docs/pending-uploads-panel'
import { RegisterDialog } from '@/shared/components/docs/register-dialog'

export default function DocsPage() {
  return (
    <>
      <PageHeader
        title="문서 관리"
        subtitle="RAG 인덱스에 포함된 모든 문서를 관리합니다"
        right={<DocsSearchHeader />}
      />
      {/* 폭은 품질 리포트와 같게 — 최대폭 제한 없이 콘텐츠 영역을 그대로 채운다.
          품질 리포트 main 이 max-w 없이 lg:px-7 만 쓴다(reports/feedback/page.tsx). */}
      <div className="flex min-h-0 w-full flex-1 flex-col px-7 py-4">
        <div className="border-hairline bg-surface flex min-h-0 flex-1 flex-col overflow-hidden rounded-[10px] border">
          <DocsToolbar />
          <PendingUploadsPanel />
          <DocsTable />
        </div>
      </div>
      <RegisterDialog />
    </>
  )
}
