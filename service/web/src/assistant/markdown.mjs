import MarkdownIt from 'markdown-it'
import { safeSourceUrl, sourceDocumentUrl } from './knowledge.mjs'

// Raw HTML is always text. Keep link detection explicit and do not install
// plugins that can introduce arbitrary HTML, attributes, or embedded media.
const markdown = new MarkdownIt({ html: false, breaks: true, linkify: false, typographer: false })
markdown.validateLink = value => Boolean(safeSourceUrl(value))
markdown.renderer.rules.link_open = (tokens, index, options, env, renderer) => {
  const token = tokens[index]
  const url = safeSourceUrl(token.attrGet('href'))
  if (url) token.attrSet('href', url)
  else token.attrs = (token.attrs || []).filter(([name]) => name !== 'href')
  token.attrSet('target', '_blank')
  token.attrSet('rel', 'noopener noreferrer')
  return renderer.renderToken(tokens, index, options)
}
markdown.renderer.rules.image = (tokens, index, options, env, renderer) => {
  const token = tokens[index]
  const text = token.children ? renderer.renderInlineAsText(token.children, options, env) : token.content
  return markdown.utils.escapeHtml(text || '이미지')
}
markdown.renderer.rules.table_open = () => '<div class="assistant-markdown-table" role="region" aria-label="AI 답변 표" tabindex="0"><table>\n'
markdown.renderer.rules.table_close = () => '</table></div>\n'
for (const name of ['fence', 'code_block']) {
  const renderCode = markdown.renderer.rules[name]
  markdown.renderer.rules[name] = (...args) => renderCode(...args).replace('<pre>', '<pre tabindex="0">')
}

const visibleText = token => token.type === 'text' || token.type === 'code_inline' ? token.content
  : ['softbreak', 'hardbreak'].includes(token.type) ? '\n'
    : token.type === 'image' ? markdown.renderer.renderInlineAsText(token.children || [], markdown.options, {}) : ''

function answerBlocks(tokens) {
  let text = ''
  const blocks = []
  for (const token of tokens) {
    if (token.type === 'inline') {
      const segments = []
      let plain = ''
      for (const [index, child] of (token.children || []).entries()) {
        const value = visibleText(child)
        segments.push({ index, start: plain.length, end: plain.length + value.length })
        plain += value
      }
      blocks.push({ token, plain, segments, start: text.length, end: text.length + plain.length, marks: [] })
      text += plain + '\n\n'
    } else if (['fence', 'code_block'].includes(token.type)) text += '\0\n\n'
  }
  return { text, blocks }
}

// Match rendered wording across Markdown emphasis and line wraps, retaining a
// map back to the original text. Code blocks remain barriers, never citations.
function normalizedText(text) {
  let value = ''
  const offsets = []
  for (let index = 0; index < text.length; index++) {
    const character = /\s/u.test(text[index]) ? ' ' : text[index]
    if (character === ' ' && (!value || value.endsWith(' '))) continue
    value += character
    offsets.push(index)
  }
  return { value: value.trimEnd(), offsets }
}

function sentenceEnd(text, from) {
  const terminates = index => /[.!?。？！]/u.test(text[index] || '')
    && !(text[index] === '.' && /\d/u.test(text[index - 1] || '') && /\d/u.test(text[index + 1] || ''))
  let end = from
  let previous = from - 1
  while (previous >= 0 && /["'”’»）)\]}]/u.test(text[previous])) previous--
  if (!terminates(previous)) {
    while (end < text.length && text[end] !== '\n' && !terminates(end)) end++
    if (end < text.length && text[end] !== '\n') end++
  }
  while (end < text.length && /["'”’»）)\]}]/u.test(text[end])) end++
  return end
}

function addBlockCitations(block, Token) {
  const children = block.token.children || []
  const inside = new Map(), after = new Map()
  for (const mark of block.marks) {
    let offset = mark.offset
    let segment = block.segments.find(part => part.start < offset && offset <= part.end)
    if (!segment) continue
    // Keep a citation outside an existing link, including a sentence boundary
    // inside its label. The link's destination is never part of searchable text.
    let link = -1
    for (let i = 0; i <= segment.index; i++) {
      if (children[i].type === 'link_open') link = i
      if (children[i].type === 'link_close') link = -1
    }
    if (link >= 0) {
      const closing = children.findIndex((child, i) => i > segment.index && child.type === 'link_close')
      if (closing >= 0) {
        offset = sentenceEnd(block.plain, block.segments[closing].end)
        segment = block.segments.find(part => part.start < offset && offset <= part.end) || block.segments[closing]
      }
    }
    const splitsText = children[segment.index].type === 'text' && offset < segment.end
    if (splitsText) {
      if (!inside.has(segment.index)) inside.set(segment.index, [])
      inside.get(segment.index).push({ at: offset - segment.start, number: mark.number })
    } else {
      let index = segment.index
      while (children[index + 1]?.nesting === -1) index++
      if (!after.has(index)) after.set(index, [])
      after.get(index).push(mark.number)
    }
  }
  const citation = number => { const token = new Token('assistant_citation', '', 0); token.meta = { number }; return token }
  block.token.children = children.flatMap((child, index) => {
    const result = [], splits = (inside.get(index) || []).sort((a, b) => a.at - b.at || a.number - b.number)
    if (splits.length) {
      let from = 0
      const part = content => { if (content) { const token = new Token('text', '', 0); token.content = content; token.level = child.level; result.push(token) } }
      for (const split of splits) {
        part(child.content.slice(from, split.at)); result.push(citation(split.number)); from = split.at
      }
      part(child.content.slice(from))
    } else result.push(child)
    for (const number of (after.get(index) || []).sort((a, b) => a - b)) result.push(citation(number))
    return result
  })
}

markdown.core.ruler.after('inline', 'assistant_citations', state => {
  if (!Array.isArray(state.env?.sources) || !state.env.sources.length) return
  const document = answerBlocks(state.tokens), answer = normalizedText(document.text)
  for (const [index, source] of state.env.sources.slice(0, 20).entries()) {
    const highlight = source?.highlighted_content
    if (typeof highlight !== 'string' || !highlight.trim() || highlight.length > 10000 || highlight.includes('\0')) continue
    const raw = normalizedText(highlight).value
    // Providers may send either the exact Markdown span or its rendered text.
    // Parsing with an empty env cannot recursively add source markers.
    const plain = normalizedText(answerBlocks(markdown.parse(highlight, {})).text).value
    const candidates = [...new Set([raw, plain])].filter(value => value && !value.includes('\0'))
    let start = -1, needle
    for (const candidate of candidates) {
      const found = answer.value.indexOf(candidate)
      if (found >= 0 && (start < 0 || found < start)) { start = found; needle = candidate }
    }
    if (start < 0) continue
    const end = answer.offsets[start + needle.length - 1] + 1
    const block = document.blocks.find(part => part.start < end && end <= part.end)
    if (block) block.marks.push({ offset: sentenceEnd(block.plain, end - block.start), number: index + 1 })
  }
  for (const block of document.blocks) if (block.marks.length) addBlockCitations(block, state.Token)
})
markdown.renderer.rules.assistant_citation = (tokens, index, options, env) => {
  const number = tokens[index].meta.number
  const url = sourceDocumentUrl(env?.sources?.[number - 1])
  if (url) return `<sup class="assistant-citation"><a href="${markdown.utils.escapeHtml(url)}" target="_blank" rel="noopener noreferrer" aria-label="참고 문서 ${number} 원문 보기 (새 창)">[${number}]</a></sup>`
  return `<sup class="assistant-citation" aria-label="참고 문서 ${number}">[${number}]</sup>`
}

// Each message component caches this result with computed(). During streaming,
// changing content is parsed again; completed messages retain their HTML.
export function renderAssistantMarkdown(text, { inline = false, sources = [] } = {}) {
  const content = typeof text === 'string' ? text : ''
  return inline ? markdown.renderInline(content, { sources }) : markdown.render(content, { sources })
}
