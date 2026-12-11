import type { ChatSource } from '../types'

/**
 * RAG는 top_k개의 "청크"를 내려준다. 한 페이지가 여러 청크로 쪼개져 있으면 같은 문서·같은
 * 페이지가 여러 번 회수되고, 이를 1:1로 칩으로 그리면 같은 파일이 5번 뜬다(1p 2개, 2p 3개).
 * 대민 챗봇은 이미 문서 단위로 묶고 있어(chatbot source-panel.tsx의 groupByDocument)
 * 어드민만 빠져 있었다. 같은 판정을 여기에 둔다.
 *
 * 칩 번호를 버리는 것이 안전한 이유: 어드민은 sections에 footnote를 채우지 않아
 * 기존 1..n 번호가 본문 어느 지점도 가리키지 않았다.
 */

/** chat-api SourceInfo 중 그룹핑과 각주에 필요한 필드만. */
export type RawSource = {
  document_id?: string
  document_title?: string
  page_number?: number | null
  /** 답변 근거 구간. 본문에서 찾으면 각주를 붙인다(build-footnotes). */
  highlighted_content?: string | null
  similarity_score?: number
}

/** 문서 조인 키. document_id가 없으면 제목으로 대체한다(대민과 동일). */
export function documentKey(source: RawSource): string {
  return source.document_id || source.document_title || ''
}

/**
 * 청크 배열을 문서 단위로 묶는다. 문서 순서는 서버가 준 순서(=관련도 순)의 첫 등장을
 * 따르고, 페이지는 중복을 제거해 오름차순으로 합친다.
 */
export function groupSourcesByDocument(rawSources: RawSource[]): ChatSource[] {
  const order: string[] = []
  const documents = new Map<string, { downloadId: string; fileName: string; pages: Set<number> }>()

  for (const source of rawSources) {
    const key = documentKey(source)
    let document = documents.get(key)
    if (!document) {
      document = {
        downloadId: source.document_id || '',
        fileName: source.document_title || '문서',
        pages: new Set<number>(),
      }
      documents.set(key, document)
      order.push(key)
    }
    if (typeof source.page_number === 'number') document.pages.add(source.page_number)
  }

  return order.flatMap((key) => {
    const document = documents.get(key)
    if (!document) return []
    const pages = Array.from(document.pages).sort((a, b) => a - b)
    return [
      {
        documentId: key,
        ...(document.downloadId ? { downloadId: document.downloadId } : {}),
        fileName: document.fileName,
        page: pages.length > 0 ? `p.${pages.join(', ')}` : '-',
      },
    ]
  })
}
