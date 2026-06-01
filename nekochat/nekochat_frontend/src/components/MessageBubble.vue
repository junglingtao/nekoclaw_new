<template>
  <div class="msg-row" :class="role">
    <div class="msg-bubble">
      <div v-if="role === 'assistant'" v-html="rendered"></div>
      <div v-else style="white-space: pre-wrap">{{ content }}</div>
      <div v-if="media?.length" class="msg-media">
        <template v-for="(m, mi) in media" :key="mi">
          <img
            v-if="isImage(m)"
            :src="mediaUrl(m)"
            :alt="m"
            loading="lazy"
            @click="$emit('lightbox', mediaUrl(m))"
          />
          <a v-else class="file-chip" :href="mediaUrl(m)" :download="fileName(m)">
            📎 {{ fileName(m) }}
          </a>
        </template>
      </div>
      <div
        v-if="formattedTime || (streamStatus && role !== 'user') || canCopy"
        class="msg-footer"
      >
        <span v-if="formattedTime" class="msg-time">{{ formattedTime }}</span>
        <span
          v-if="streamStatus && role !== 'user'"
          class="stream-status-icon bubble-status"
          :class="streamStatus"
        >
          <template v-if="streamStatus === 'complete'">
            <svg width="10" height="10" viewBox="0 0 10 10" fill="none" xmlns="http://www.w3.org/2000/svg">
              <polyline points="1.5,5 3.8,7.5 8.5,2.5" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>
            </svg>
          </template>
        </span>

        <!-- 复制按钮：放在 footer 右侧；hover 出现，已复制时高亮 2s -->
        <button
          v-if="canCopy"
          class="msg-copy-btn"
          :class="{ copied }"
          :title="copied ? '已复制' : '复制内容'"
          @click="onCopy"
        >
          <template v-if="!copied">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor"
                 stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
              <rect x="9" y="9" width="11" height="11" rx="2"/>
              <path d="M5 15V5a2 2 0 0 1 2-2h10"/>
            </svg>
            <span class="copy-label">复制</span>
          </template>
          <template v-else>
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor"
                 stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <polyline points="4,12 10,18 20,6"/>
            </svg>
            <span class="copy-label">已复制</span>
          </template>
        </button>
      </div>
    </div>
    <span
      v-if="role === 'user' && streamStatus"
      class="stream-status-icon row-status"
      :class="streamStatus"
    >
      <template v-if="streamStatus === 'complete'">
        <svg width="10" height="10" viewBox="0 0 10 10" fill="none" xmlns="http://www.w3.org/2000/svg">
          <polyline points="1.5,5 3.8,7.5 8.5,2.5" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>
        </svg>
      </template>
    </span>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { renderMarkdown } from '../utils/markdown'
import { isImage, mediaUrl, fileName } from '../utils/media'
import type { StreamStatus } from '../composables/useChat'

const props = withDefaults(defineProps<{
  role: string
  content?: string
  media?: string[]
  appendCursor?: boolean
  streamStatus?: StreamStatus
  time?: string
}>(), {
  content: '',
  media: () => [],
  appendCursor: false,
  streamStatus: undefined,
  time: undefined,
})

defineEmits<{ lightbox: [src: string] }>()

const rendered = computed(() =>
  renderMarkdown(props.content ?? '')
)

const formattedTime = computed(() => {
  if (!props.time) return null
  try {
    const d = new Date(props.time)
    if (isNaN(d.getTime())) return null
    return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  } catch {
    return null
  }
})

// ---- 复制功能 ----
const copied = ref(false)
let copyResetTimer: number | null = null

// 只要有文本内容就允许复制；纯媒体消息不展示复制按钮
const canCopy = computed(() => !!(props.content && props.content.trim().length))

async function writeClipboard(text: string): Promise<boolean> {
  // 优先用现代 API（需 HTTPS 或 localhost）
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(text)
      return true
    } catch {
      // fallthrough to legacy
    }
  }
  // 兜底：临时 textarea + execCommand('copy')
  try {
    const ta = document.createElement('textarea')
    ta.value = text
    ta.setAttribute('readonly', '')
    ta.style.position = 'fixed'
    ta.style.top = '-1000px'
    ta.style.left = '-1000px'
    document.body.appendChild(ta)
    ta.select()
    const ok = document.execCommand('copy')
    document.body.removeChild(ta)
    return ok
  } catch {
    return false
  }
}

async function onCopy() {
  const text = props.content ?? ''
  const ok = await writeClipboard(text)
  if (!ok) return
  copied.value = true
  if (copyResetTimer) window.clearTimeout(copyResetTimer)
  copyResetTimer = window.setTimeout(() => {
    copied.value = false
    copyResetTimer = null
  }, 1800)
}
</script>

<style scoped>
.msg-copy-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-left: auto;
  padding: 2px 6px;
  font-size: 11px;
  line-height: 1;
  color: var(--text-secondary, #888);
  background: transparent;
  border: 1px solid transparent;
  border-radius: 6px;
  cursor: pointer;
  opacity: 0;
  transition: opacity 0.15s ease, background 0.15s ease, color 0.15s ease, border-color 0.15s ease;
}

.msg-copy-btn .copy-label {
  white-space: nowrap;
}

/* 父行 hover 时显示复制按钮（豆包式） */
.msg-row:hover .msg-copy-btn,
.msg-copy-btn:focus-visible {
  opacity: 1;
}

.msg-copy-btn:hover {
  background: var(--hover-bg, rgba(127, 127, 127, 0.12));
  color: var(--text-primary, #333);
  border-color: var(--border-color, rgba(127, 127, 127, 0.18));
}

.msg-copy-btn.copied {
  opacity: 1;
  color: #16a34a;
  border-color: rgba(22, 163, 74, 0.35);
  background: rgba(22, 163, 74, 0.08);
}

/* 触屏设备没有 hover，常态展示一个淡按钮 */
@media (hover: none) {
  .msg-copy-btn {
    opacity: 0.55;
  }
}
</style>
