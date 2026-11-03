import DOMPurify from 'dompurify'
import { marked } from 'marked'

export function renderAssistantMarkdown(source: string): string {
  const html = marked.parse(source, { async: false, gfm: true })
  return DOMPurify.sanitize(html)
}
