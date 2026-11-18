import DOMPurify from 'dompurify'
import { marked } from 'marked'

// Links come from model text and web pages: they open in a new tab and never leak the opener.
DOMPurify.addHook('afterSanitizeAttributes', (node) => {
  if (node.tagName === 'A' && node.hasAttribute('href')) {
    node.setAttribute('target', '_blank')
    node.setAttribute('rel', 'noopener noreferrer')
  }
})

/** Tables are wrapped so a wide one scrolls inside the message instead of stretching the layout. */
function wrapTables(html: string): string {
  return html
    .replace(/<table/g, '<div class="markdown-table"><table')
    .replace(/<\/table>/g, '</table></div>')
}

export function renderAssistantMarkdown(source: string): string {
  const html = marked.parse(source, { async: false, gfm: true })
  return DOMPurify.sanitize(wrapTables(html))
}
