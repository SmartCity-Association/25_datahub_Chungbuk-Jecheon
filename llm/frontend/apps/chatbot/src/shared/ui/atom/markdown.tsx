import type { ComponentType, JSX } from 'react'

import { motion, stagger } from 'motion/react'
import ReactMarkdown, { defaultUrlTransform, type ExtraProps, type Options } from 'react-markdown'
import rehypeRaw from 'rehype-raw'
import rehypeSanitize, { defaultSchema } from 'rehype-sanitize'
import remarkGfm from 'remark-gfm'

import { streamingConfig } from 'chat-sdk/constants/streaming-config'
import { badgeVariants } from '@/shared/ui/atom/badge'
import { ErrorBoundary } from '@/shared/ui/common/error-boundary'
import { cn } from '@/shared/utils/utils'

import { remarkFootnoteRefs } from './remark-footnote-refs'
import { remarkNormalizeLatex } from './remark-normalize-latex'
export type MarkdownProps = Options & {
  className?: string
}

export const Markdown = ({ children, className, components, ...options }: MarkdownProps) => {
  return (
    <ErrorBoundary>
      <div className={cn('markdown', className)}>
        <ReactMarkdown
          urlTransform={(url) => (url.startsWith('data:') ? url : defaultUrlTransform(url))}
          rehypePlugins={[
            rehypeRaw,
            [
              rehypeSanitize,
              {
                ...defaultSchema,
                protocols: {
                  src: [...(defaultSchema.protocols?.src ?? []), 'data'],
                },
                attributes: {
                  ...defaultSchema.attributes,
                  // 각주 배지: sup에 className(footnote-ref)을 허용해야 컴포넌트 분기가 산다.
                  sup: [...(defaultSchema.attributes?.sup ?? []), 'className'],
                },
              },
            ],
          ]}
          remarkPlugins={[
            [remarkGfm, { singleTilde: false }],
            remarkNormalizeLatex,
            remarkFootnoteRefs,
          ]}
          components={{
            h1: H1,
            h2: H2,
            h3: H3,
            h4: H4,
            h5: H5,
            h6: H6,
            p: P,
            a: A,
            ul: Ul,
            ol: Ol,
            li: Li,
            hr: Hr,
            table: Table,
            thead: Thead,
            th: Th,
            td: Td,
            code: Code,
            sup: Sup,
            span: (props) => <Span {...props} />,
            ...components,
          }}
          {...options}
        >
          {children}
        </ReactMarkdown>
      </div>
    </ErrorBoundary>
  )
}

export const H1: ComponentType<JSX.IntrinsicElements['h1'] & ExtraProps> = (props) => {
  const { node: _, className, ...rest } = props
  return <h1 className={cn('mb-2.5 mt-4 break-all text-[20px] font-bold', className)} {...rest} />
}

export const H2: ComponentType<JSX.IntrinsicElements['h2'] & ExtraProps> = (props) => {
  const { node: _, className, ...rest } = props
  return <h2 className={cn('mb-2 mt-4 break-all text-[18px] font-bold', className)} {...rest} />
}

export const H3: ComponentType<JSX.IntrinsicElements['h3'] & ExtraProps> = (props) => {
  const { node: _, className, ...rest } = props
  return <h3 className={cn('mb-2 mt-4 break-all text-[18px] font-bold', className)} {...rest} />
}

export const H4: ComponentType<JSX.IntrinsicElements['h4'] & ExtraProps> = (props) => {
  const { node: _, className, ...rest } = props
  return <h4 className={cn('mb-1 mt-3 break-all text-[16px] font-bold', className)} {...rest} />
}

export const H5: ComponentType<JSX.IntrinsicElements['h5'] & ExtraProps> = (props) => {
  const { node: _, className, ...rest } = props
  return <h5 className={cn('mb-1 mt-3 break-all text-[16px] font-bold', className)} {...rest} />
}

export const H6: ComponentType<JSX.IntrinsicElements['h6'] & ExtraProps> = (props) => {
  const { node: _, className, ...rest } = props
  return <h6 className={cn('mb-1 mt-3 break-all text-[16px] font-bold', className)} {...rest} />
}

export const P: ComponentType<JSX.IntrinsicElements['p'] & ExtraProps> = (props) => {
  const { node: _, className, ...rest } = props
  return (
    <p
      className={cn(
        'before-ul:mt-4 before-ol:mt-4 after-p:mt-2 whitespace-pre-wrap break-all text-[15px]',
        className
      )}
      {...rest}
    />
  )
}

export const A: ComponentType<JSX.IntrinsicElements['a'] & ExtraProps> = (props) => {
  const { node: _, className, ...rest } = props
  return (
    // eslint-disable-next-line jsx-a11y/anchor-has-content
    <a
      className={cn('text-[15px] underline', className)}
      target="_blank"
      rel="noopener noreferrer"
      {...rest}
    />
  )
}

export const Ul: ComponentType<JSX.IntrinsicElements['ul'] & ExtraProps> = (props) => {
  const { node: _, className, ...rest } = props
  return <ul className={cn('my-2 list-disc space-y-1 pl-[1.5em]', className)} {...rest} />
}

export const Ol: ComponentType<JSX.IntrinsicElements['ol'] & ExtraProps> = (props) => {
  const { node: _, className, ...rest } = props
  return <ol className={cn('my-2 list-decimal space-y-1 pl-[1.5em]', className)} {...rest} />
}

export const Li: ComponentType<JSX.IntrinsicElements['li'] & ExtraProps> = (props) => {
  const { node: _, className, ...rest } = props
  return (
    <li
      className={cn(
        'break-all text-[14px] [&>ul>li>ul]:list-[square] [&>ul]:list-[circle]',
        className
      )}
      {...rest}
    />
  )
}

export const Hr: ComponentType<JSX.IntrinsicElements['hr'] & ExtraProps> = (props) => {
  const { node: _, className, ...rest } = props
  return <hr className={cn('my-7', className)} {...rest} />
}

export const Table: ComponentType<JSX.IntrinsicElements['table'] & ExtraProps> = (props) => {
  const { node: _, className, ...rest } = props
  return (
    <table className={cn('my-5 w-full table-fixed border border-gray-100', className)} {...rest} />
  )
}

export const Thead: ComponentType<JSX.IntrinsicElements['thead'] & ExtraProps> = (props) => {
  const { node: _, className, ...rest } = props
  return <thead className={cn('bg-gray-100', className)} {...rest} />
}

export const Th: ComponentType<JSX.IntrinsicElements['th'] & ExtraProps> = (props) => {
  const { node: _, className, ...rest } = props
  return <th className={cn('p-1 text-center text-[13px] font-medium', className)} {...rest} />
}

export const Td: ComponentType<JSX.IntrinsicElements['td'] & ExtraProps> = (props) => {
  const { node: _, className, ...rest } = props
  return <td className={cn('p-1 text-center text-xs', className)} {...rest} />
}

export const Code: ComponentType<JSX.IntrinsicElements['code'] & ExtraProps> = (props) => {
  const { node: _, className, ...rest } = props
  return <code className={cn('whitespace-pre-wrap text-sm', className)} {...rest} />
}

// 각주 배지. remark-footnote-refs가 만든 sup.footnote-ref만 배지로 렌더하고,
// 그 외 일반 sup(위첨자)은 기본 렌더로 폴백한다. 클릭/툴팁 없이 번호만 표시.
export const Sup: ComponentType<JSX.IntrinsicElements['sup'] & ExtraProps> = (props) => {
  const { node: _, className, children, ...rest } = props
  const isFootnote =
    typeof className === 'string' ? className.split(' ').includes('footnote-ref') : false

  if (!isFootnote) {
    return (
      <sup className={className} {...rest}>
        {children}
      </sup>
    )
  }

  return (
    <sup
      className={cn(
        badgeVariants({ variant: 'secondary' }),
        'text-accent mx-0.5 translate-y-[-0.15em] px-1 py-0 align-baseline text-[10px] font-semibold leading-none',
        className
      )}
      {...rest}
    >
      {children}
    </sup>
  )
}

export const Span: ComponentType<JSX.IntrinsicElements['span'] & ExtraProps> = (props) => {
  const { node: _, children, ...rest } = props

  return (
    // @ts-expect-error - motion.span ref type incompatibility with rehype-react
    <motion.span
      variants={{
        visible: { transition: { delayChildren: stagger(streamingConfig.interval / 1000) } },
      }}
      initial="hidden"
      animate="visible"
      {...rest}
    >
      {typeof children === 'string'
        ? children.split('').map((char, index) => (
            <motion.span
              key={index}
              variants={{
                hidden: { opacity: 0 },
                visible: { opacity: 1 },
              }}
              transition={{
                ease: 'linear',
                duration: 0.15,
              }}
            >
              {char}
            </motion.span>
          ))
        : children}
    </motion.span>
  )
}
