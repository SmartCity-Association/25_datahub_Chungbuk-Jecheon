'use client'

export function ChatDocumentEmptyState() {
  return (
    <div className="flex flex-col items-center gap-6 px-6">
      <div className="flex flex-col items-center gap-3">
        <h2 className="text-center text-xl font-semibold text-slate-800">
          문서를 업로드하고 질의를 시작하세요
        </h2>
        <p className="text-center text-sm text-slate-500">
          파일을 첨부하면 문서 내용을 기반으로 정확하고 구체적인 답변을 드려요
        </p>
      </div>
    </div>
  )
}
