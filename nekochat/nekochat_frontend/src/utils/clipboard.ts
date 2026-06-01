/**
 * 跨环境的剪贴板写入：
 *  - 优先使用 navigator.clipboard.writeText（需要 HTTPS / localhost）
 *  - 降级到隐藏 textarea + document.execCommand('copy')
 */
export async function writeClipboard(text: string): Promise<boolean> {
  if (typeof text !== 'string') return false

  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(text)
      return true
    } catch {
      // fallthrough
    }
  }

  try {
    const ta = document.createElement('textarea')
    ta.value = text
    ta.setAttribute('readonly', '')
    ta.style.position = 'fixed'
    ta.style.top = '-1000px'
    ta.style.left = '-1000px'
    ta.style.opacity = '0'
    document.body.appendChild(ta)
    ta.select()
    const ok = document.execCommand('copy')
    document.body.removeChild(ta)
    return ok
  } catch {
    return false
  }
}

/**
 * Unicode-safe atob：与 markdown.ts 里的 safeBtoa 配对。
 */
function safeAtob(b64: string): string {
  try {
    return decodeURIComponent(escape(atob(b64)))
  } catch {
    return ''
  }
}

/**
 * 全局点击代理：处理代码块的「复制」按钮。
 * 在 main.ts 中只需调用一次 installCodeCopyDelegate()。
 *
 * 设计要点：
 *  - 用 event delegation，新渲染的代码块（流式 / markdown 重新渲染）也能直接生效，
 *    完全不依赖 Vue 组件的 mount 时机。
 *  - 复制源码通过按钮上的 data-code（base64）取回，而不是从 DOM textContent 反推，
 *    避免被 HTML 转义、行高亮、行号等干扰。
 *  - 复制成功后给按钮加 .copied 类 1.6s 显示「已复制」。
 */
export function installCodeCopyDelegate(): void {
  // 避免重复安装（HMR / 二次 mount 防御）
  const w = window as unknown as { __codeCopyInstalled?: boolean }
  if (w.__codeCopyInstalled) return
  w.__codeCopyInstalled = true

  document.addEventListener('click', async (ev) => {
    const target = ev.target as HTMLElement | null
    if (!target) return

    // 允许点到按钮内部 svg / span 也命中
    const btn = target.closest('.code-copy') as HTMLButtonElement | null
    if (!btn) return

    ev.preventDefault()
    ev.stopPropagation()

    const encoded = btn.getAttribute('data-code') || ''
    let text = safeAtob(encoded)

    // 兜底：万一 data-code 丢了，从同级 <pre><code> 取文本
    if (!text) {
      const wrapper = btn.closest('.code-block')
      const codeEl = wrapper?.querySelector('pre code')
      text = codeEl?.textContent ?? ''
    }

    if (!text) return

    const ok = await writeClipboard(text)
    if (!ok) return

    btn.classList.add('copied')
    const label = btn.querySelector('.code-copy-label') as HTMLElement | null
    const prev = label?.textContent ?? '复制'
    if (label) label.textContent = '已复制'

    // 用 dataset 当 timer 哨兵，避免连点导致状态错乱
    const tid = window.setTimeout(() => {
      btn.classList.remove('copied')
      if (label) label.textContent = prev
      btn.removeAttribute('data-copy-timer')
    }, 1600)

    const old = btn.getAttribute('data-copy-timer')
    if (old) window.clearTimeout(Number(old))
    btn.setAttribute('data-copy-timer', String(tid))
  })
}
