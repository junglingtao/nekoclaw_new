import { marked } from 'marked'
import DOMPurify from 'dompurify'
import markedKatex from 'marked-katex-extension'

marked.use(markedKatex({ throwOnError: false, nonStandard: true }))

/**
 * 用 base64 编码原始代码，避免在 HTML 属性里出现引号 / 换行 / 反斜杠等问题。
 * 解码端：window.atob → decodeURIComponent → escape 反向。
 * 这里用 unicode-safe 的 btoa 包装。
 */
function safeBtoa(s: string): string {
  try {
    // 把 UTF-8 字符串转成 binary string 再 btoa
    return btoa(unescape(encodeURIComponent(s)))
  } catch {
    return ''
  }
}

function escapeHtml(s: string): string {
  return s
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

/**
 * 自定义代码块渲染：
 *   <div class="code-block" data-lang="python">
 *     <div class="code-block-header">
 *       <span class="code-lang">python</span>
 *       <button class="code-copy" data-code="BASE64_OF_RAW">
 *         <svg .../>复制
 *       </button>
 *     </div>
 *     <pre><code class="language-python">...</code></pre>
 *   </div>
 *
 * 行内 `code` 不受影响（marked 的 codespan renderer 不动）。
 */
marked.use({
  renderer: {
    code(token: any) {
      // marked v12+ 的新签名：token = { text, lang, escaped }
      // 兼容老签名 (code, infostring, escaped)
      const raw = typeof token === 'object' ? (token.text ?? '') : (arguments[0] ?? '')
      const lang = typeof token === 'object'
        ? (token.lang ?? '')
        : (arguments[1] ?? '')
      const langClass = lang ? ` class="language-${escapeHtml(lang)}"` : ''
      const langLabel = lang ? escapeHtml(lang) : 'code'
      const encoded = safeBtoa(raw)
      const escapedBody = escapeHtml(raw)

      return (
        `<div class="code-block" data-lang="${escapeHtml(lang)}">` +
          `<div class="code-block-header">` +
            `<span class="code-lang">${langLabel}</span>` +
            `<button type="button" class="code-copy" data-code="${encoded}" aria-label="复制代码" title="复制代码">` +
              `<svg class="code-copy-icon-copy" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">` +
                `<rect x="9" y="9" width="11" height="11" rx="2"/>` +
                `<path d="M5 15V5a2 2 0 0 1 2-2h10"/>` +
              `</svg>` +
              `<svg class="code-copy-icon-done" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">` +
                `<polyline points="4,12 10,18 20,6"/>` +
              `</svg>` +
              `<span class="code-copy-label">复制</span>` +
            `</button>` +
          `</div>` +
          `<pre><code${langClass}>${escapedBody}</code></pre>` +
        `</div>`
      )
    },
  },
})

export function renderMarkdown(text: string): string {
  if (!text) return ''
  try {
    return DOMPurify.sanitize(marked.parse(text) as string, {
      USE_PROFILES: { html: true, mathMl: true },
      // 允许我们注入的 data-code / data-lang 属性透传
      ADD_ATTR: ['data-code', 'data-lang'],
    })
  } catch {
    return text
  }
}
