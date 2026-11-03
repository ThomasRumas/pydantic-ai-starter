import { describe, expect, it } from 'vitest'
import { renderAssistantMarkdown } from './markdown'

describe('renderAssistantMarkdown', () => {
  it('renders common Markdown and GFM tables', () => {
    const html = renderAssistantMarkdown(
      `# Heading

**bold** and *italic*, [link](https://example.com), and ` +
        '``' +
        '`inline`' +
        '``' +
        `.

- one
- two

> quote

` +
        '```ts' +
        `
const answer = 42
` +
        '```' +
        `

| Name | Value |
| --- | --- |
| answer | 42 |`,
    )

    expect(html).toContain('<h1>Heading</h1>')
    expect(html).toContain('<strong>bold</strong>')
    expect(html).toContain('<em>italic</em>')
    expect(html).toContain('<a href="https://example.com">link</a>')
    expect(html).toContain('<ul>')
    expect(html).toContain('<blockquote>')
    expect(html).toContain('<code>inline</code>')
    expect(html).toContain('<pre><code class="language-ts">')
    expect(html).toContain('<table>')
    expect(html).toContain('<td>answer</td>')
  })

  it('sanitizes executable HTML and unsafe URLs', () => {
    const html = renderAssistantMarkdown(
      '<script>alert("xss")</script><img src=x onerror="alert(1)">\n\n[javascript](javascript:alert(1))',
    )

    expect(html).not.toContain('<script')
    expect(html).not.toContain('onerror')
    expect(html).not.toContain('javascript:')
  })

  it('preserves valid Markdown mixed with unsafe HTML', () => {
    const html = renderAssistantMarkdown('**safe** <span onclick="alert(1)">text</span>')

    expect(html).toContain('<strong>safe</strong>')
    expect(html).toContain('text')
    expect(html).not.toContain('onclick')
  })

  it.each(['', '`partial', '<'])('handles incomplete input safely: %s', (source) => {
    expect(() => renderAssistantMarkdown(source)).not.toThrow()
    expect(renderAssistantMarkdown(source)).not.toContain('<script')
  })
})
