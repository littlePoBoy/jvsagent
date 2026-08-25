// @vitest-environment jsdom

import { describe, expect, it } from 'vitest'

import { renderMarkdown } from './renderMarkdown'

describe('renderMarkdown', () => {
  it('将常用 Markdown 转换为 HTML', () => {
    const html = renderMarkdown('## 设备状态\n\n- **在线**\n- 编码：`H.265`')

    expect(html).toContain('<h2>设备状态</h2>')
    expect(html).toContain('<strong>在线</strong>')
    expect(html).toContain('<code>H.265</code>')
  })

  it('不生成不安全的 HTML 或链接协议', () => {
    const html = renderMarkdown('<img src=x onerror="alert(1)"> [危险链接](javascript:alert(1))')

    expect(html).not.toContain('<img')
    expect(html).not.toContain('href="javascript:')
  })
})
