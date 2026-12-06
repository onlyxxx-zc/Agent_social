import { escapeHtml } from './format'

/**
 * Minimal, allocation-friendly Markdown renderer for model output.
 * Supports headings, bold, inline code, lists, quotes and paragraphs.
 * All text is escaped before markup is added, so v-html stays safe.
 */
export function renderMarkdown(src) {
  if (!src) return ''
  return String(src)
    .replace(/\r\n/g, '\n')
    .split(/\n{2,}/)
    .map((block) => {
      const lines = block.split('\n')
      const heading = lines[0].match(/^(#{1,3})\s+(.*)$/)
      if (heading && lines.length === 1) {
        const level = heading[1].length
        return `<h${level}>${renderInline(heading[2])}</h${level}>`
      }
      if (lines.every((line) => /^\s*[-*]\s+/.test(line))) {
        const items = lines
          .map((line) => `<li>${renderInline(line.replace(/^\s*[-*]\s+/, ''))}</li>`)
          .join('')
        return `<ul>${items}</ul>`
      }
      if (lines.every((line) => /^\s*\d+\.\s+/.test(line))) {
        const items = lines
          .map((line) => `<li>${renderInline(line.replace(/^\s*\d+\.\s+/, ''))}</li>`)
          .join('')
        return `<ol>${items}</ol>`
      }
      if (lines.every((line) => /^\s*>\s?/.test(line))) {
        const quotes = lines
          .map((line) => `<p>${renderInline(line.replace(/^\s*>\s?/, ''))}</p>`)
          .join('')
        return `<blockquote>${quotes}</blockquote>`
      }
      if (heading) {
        const level = heading[1].length
        const rest = lines
          .slice(1)
          .filter(Boolean)
          .map(renderInline)
          .join('<br>')
        return `<h${level}>${renderInline(heading[2])}</h${level}>${rest ? `<p>${rest}</p>` : ''}`
      }
      return `<p>${lines.map(renderInline).join('<br>')}</p>`
    })
    .join('')
}

function renderInline(text) {
  return escapeHtml(text)
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
}
