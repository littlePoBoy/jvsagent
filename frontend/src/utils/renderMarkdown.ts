import DOMPurify from 'dompurify'
import MarkdownIt from 'markdown-it'

const markdown = new MarkdownIt({
  breaks: true,
  html: false,
  linkify: true,
})
const cache = new Map<string, string>()

export function renderMarkdown(content: string): string {
  const cached = cache.get(content)
  if (cached) {
    return cached
  }

  const html = markdown.render(content)
  const rendered = typeof window === 'undefined' ? html : DOMPurify.sanitize(html)
  cache.set(content, rendered)
  return rendered
}
