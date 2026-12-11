'use client'

import { useState, useRef, useEffect, type FormEvent } from 'react'

import { useRouter, usePathname, useSearchParams } from 'next/navigation'

import { Plus, Search } from 'lucide-react'

import { useUploadQueueActions } from '@/documents/hooks/use-document-upload'

import { Button } from '../ui/button'

export function DocsSearchHeader() {
  const router = useRouter()
  const pathname = usePathname()
  const searchParams = useSearchParams()
  const currentQuery = searchParams.get('q') || ''

  const [query, setQuery] = useState(currentQuery)
  const { openRegisterDialog } = useUploadQueueActions()
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault()
        inputRef.current?.focus()
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [])

  useEffect(() => {
    setQuery(currentQuery)
  }, [currentQuery])

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    const params = new URLSearchParams(searchParams.toString())
    if (query.trim()) {
      params.set('q', query.trim())
    } else {
      params.delete('q')
    }
    params.set('page', '1') // Ensure page resets
    router.push(`${pathname}?${params.toString()}`)
  }

  return (
    <div className=" bg-surface flex items-center gap-2.5 ">
      {/* search — 서버의 q는 문서명(document_title)과 파일 경로(source_path)만 훑는다.
          ID·카테고리는 검색 대상이 아니라 placeholder에 적지 않는다. */}
      <form
        onSubmit={handleSubmit}
        className="border-hairline bg-surface-muted focus-within:border-brand focus-within:ring-brand flex h-8 max-w-[360px] flex-1 items-center gap-2 rounded-md border px-2.5 transition-shadow"
      >
        <button
          type="submit"
          aria-label="문서 검색"
          className="flex items-center justify-center focus:outline-none"
        >
          <Search className="text-ink-faint size-3.5" strokeWidth={1.8} />
        </button>
        <input
          ref={inputRef}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="문서명, 파일 경로 검색"
          aria-label="문서명, 파일 경로 검색"
          className="text-ink placeholder:text-ink-muted flex-1 bg-transparent text-[12.5px] outline-none"
        />
        <kbd className="border-hairline bg-surface text-ink-faint rounded-[4px] border px-1.5 py-px font-mono text-[10.5px]">
          ⌘K
        </kbd>
      </form>
      {/* primary CTA */}
      <Button onClick={openRegisterDialog}>
        <Plus className="size-3.5" strokeWidth={2.2} />
        문서 등록
      </Button>
    </div>
  )
}
