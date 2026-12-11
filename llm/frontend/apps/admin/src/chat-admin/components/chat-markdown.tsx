import ReactMarkdown, { type Components } from 'react-markdown'
import rehypeRaw from 'rehype-raw'
import rehypeSanitize, { defaultSchema } from 'rehype-sanitize'
import remarkGfm from 'remark-gfm'

import { remarkFootnoteRefs } from '../lib/remark-footnote-refs'
import { remarkNormalizeLatex } from '../lib/remark-normalize-latex'

// 답변 속 HTML 태그(표 칸 안의 <br> 등)를 해석하되, 허용 목록 밖의 태그·속성은 제거한다.
// 각주 배지 분기를 위해 sup의 className(footnote-ref)만 추가로 허용한다.
const sanitizeSchema = {
  ...defaultSchema,
  attributes: {
    ...defaultSchema.attributes,
    sup: [...(defaultSchema.attributes?.sup ?? []), 'className'],
  },
}

const components: Components = {
  // 각주 배지. remark-footnote-refs가 만든 sup.footnote-ref만 배지로 그리고 일반 위첨자는 그대로 둔다.
  sup: ({ className, children }) =>
    className?.split(' ').includes('footnote-ref') ? (
      <sup className="text-brand-text bg-hairline-soft mx-[2px] inline-flex h-[15px] min-w-[15px] items-center justify-center rounded px-[3px] align-[2px] text-[10px] font-semibold leading-none">
        {children}
      </sup>
    ) : (
      <sup className={className}>{children}</sup>
    ),
  h1: ({ children }) => <h1 className="mb-2 mt-3 text-[15px] font-semibold first:mt-0">{children}</h1>,
  h2: ({ children }) => <h2 className="mb-2 mt-3 text-[14px] font-semibold first:mt-0">{children}</h2>,
  h3: ({ children }) => <h3 className="mb-1.5 mt-2.5 text-[13.5px] font-semibold first:mt-0">{children}</h3>,
  p: ({ children }) => <p className="mb-2.5 last:mb-0">{children}</p>,
  ul: ({ children }) => <ul className="mb-2.5 ml-4 list-disc space-y-1 last:mb-0">{children}</ul>,
  ol: ({ children }) => <ol className="mb-2.5 ml-4 list-decimal space-y-1 last:mb-0">{children}</ol>,
  li: ({ children }) => <li className="leading-[1.7]">{children}</li>,
  a: ({ href, children }) => (
    <a
      href={href}
      target="_blank"
      rel="noreferrer"
      className="text-brand-text underline underline-offset-2"
    >
      {children}
    </a>
  ),
  strong: ({ children }) => <strong className="font-semibold">{children}</strong>,
  code: ({ children }) => (
    <code className="bg-hairline-soft rounded px-1 py-0.5 font-mono text-[12px]">{children}</code>
  ),
  pre: ({ children }) => (
    <pre className="bg-surface-muted border-hairline-soft mb-2.5 overflow-x-auto rounded-md border p-3 text-[12px] last:mb-0">
      {children}
    </pre>
  ),
  blockquote: ({ children }) => (
    <blockquote className="border-hairline text-ink-muted mb-2.5 border-l-2 pl-3 last:mb-0">
      {children}
    </blockquote>
  ),
  table: ({ children }) => (
    <div className="mb-2.5 overflow-x-auto last:mb-0">
      <table className="border-hairline-soft w-full border-collapse border text-[12.5px]">{children}</table>
    </div>
  ),
  th: ({ children }) => (
    <th className="border-hairline-soft bg-surface-muted border px-2 py-1 text-left font-semibold">
      {children}
    </th>
  ),
  td: ({ children }) => <td className="border-hairline-soft border px-2 py-1">{children}</td>,
}

// 대민 챗봇과 같이 singleTilde를 끈다. 켜 두면 "13~18세 … 19~34세"의 물결표 사이가 취소선이 된다.
export function ChatMarkdown({ content }: { content: string }) {
  return (
    <ReactMarkdown
      remarkPlugins={[[remarkGfm, { singleTilde: false }], remarkNormalizeLatex, remarkFootnoteRefs]}
      rehypePlugins={[rehypeRaw, [rehypeSanitize, sanitizeSchema]]}
      components={components}
    >
      {content}
    </ReactMarkdown>
  )
}
