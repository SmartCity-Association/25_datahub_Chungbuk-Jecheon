<template>
  <component
    :is="inline ? 'span' : 'div'"
    class="assistant-markdown"
    :class="{ 'assistant-markdown-inline': inline }"
    v-html="rendered"
  />
</template>

<script setup>
import { computed } from 'vue'
import { renderAssistantMarkdown } from '@/assistant/markdown.mjs'

const props = defineProps({ content: { type: String, default: '' }, inline: { type: Boolean, default: false }, sources: { type: Array, default: () => [] } })
// v-html receives only the HTML-disabled, URL-validated Markdown renderer.
const rendered = computed(() => renderAssistantMarkdown(props.content, { inline: props.inline, sources: props.sources }))
</script>

<style scoped lang="scss">
.assistant-markdown {
  min-width: 0; max-width: 100%; color: var(--as-text); font-size: 14px; line-height: 1.75; white-space: normal; overflow-wrap: anywhere;
  :deep(> :first-child) { margin-top: 0; }
  :deep(> :last-child) { margin-bottom: 0; }
  :deep(p) { margin: 0 0 10px; }
  :deep(strong) { font-weight: 600; color: var(--as-text); }
  :deep(.assistant-citation) { margin-left: 2px; color: var(--as-accent); font-size: 11px; line-height: 0; font-weight: 600; }
  :deep(em) { font-style: italic; }
  :deep(s) { text-decoration: line-through; }
  :deep(h1), :deep(h2), :deep(h3), :deep(h4), :deep(h5), :deep(h6) { margin: 18px 0 9px; color: var(--as-text); font-weight: 600; line-height: 1.5; }
  :deep(h1) { font-size: 20px; }
  :deep(h2) { font-size: 18px; }
  :deep(h3) { font-size: 16px; }
  :deep(h4), :deep(h5), :deep(h6) { font-size: 14px; }
  :deep(ul), :deep(ol) { margin: 8px 0 12px; padding-left: 1.55em; }
  :deep(ul) { list-style-type: disc; }
  :deep(ol) { list-style-type: decimal; }
  :deep(li) { margin: 4px 0; padding-left: 2px; list-style-type: inherit; }
  :deep(li::marker) { color: var(--as-accent); }
  :deep(li > ul), :deep(li > ol) { margin-top: 4px; margin-bottom: 6px; }
  :deep(li > p) { margin-bottom: 4px; }
  :deep(blockquote) { margin: 12px 0; padding: 9px 12px; border-left: 3px solid var(--as-accent); border-radius: 0 7px 7px 0; background: var(--as-panel); color: var(--as-muted); }
  :deep(blockquote > :last-child) { margin-bottom: 0; }
  :deep(a) { color: var(--as-accent); text-decoration: underline; text-underline-offset: 2px; overflow-wrap: anywhere; }
  :deep(a:focus-visible), :deep(pre:focus-visible), :deep(.assistant-markdown-table:focus-visible) { outline: 2px solid var(--as-accent); outline-offset: 2px; }
  :deep(code) { padding: 1px 4px; border: 1px solid var(--as-line); border-radius: 4px; background: var(--as-panel); color: var(--as-text); font-family: Consolas, 'Courier New', monospace; font-size: 1em; white-space: break-spaces; overflow-wrap: anywhere; }
  :deep(pre) { max-width: 100%; margin: 12px 0; padding: 12px; overflow-x: auto; border: 1px solid var(--as-line); border-radius: 9px; background: var(--as-panel); white-space: pre; scrollbar-width: thin; }
  :deep(pre code) { display: block; padding: 0; border: 0; border-radius: 0; background: transparent; line-height: 1.6; white-space: pre; overflow-wrap: normal; word-break: normal; }
  :deep(.assistant-markdown-table) { max-width: 100%; margin: 12px 0; overflow-x: auto; border: 1px solid var(--as-line); border-radius: 8px; scrollbar-width: thin; }
  :deep(table) { width: 100%; border-collapse: collapse; font-size: 14px; }
  :deep(th), :deep(td) { min-width: 72px; padding: 8px 10px; border-bottom: 1px solid var(--as-line); border-right: 1px solid var(--as-line); vertical-align: top; text-align: left; }
  :deep(th) { background: var(--as-panel); font-weight: 600; color: var(--as-text); }
  :deep(tr:last-child td) { border-bottom: 0; }
  :deep(th:last-child), :deep(td:last-child) { border-right: 0; }
  :deep(hr) { margin: 16px 0; border: 0; border-top: 1px solid var(--as-line); }
}
.assistant-markdown-inline { font: inherit; color: inherit; line-height: inherit; }
.assistant-card-description { margin-top: 8px; font-size: 13px; color: var(--as-muted); }
</style>
