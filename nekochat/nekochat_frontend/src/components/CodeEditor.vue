<template>
  <div class="editor" :class="{ 'is-empty': !openPath }">
    <div class="editor-header" v-if="openPath">
      <div class="editor-tab">
        <span class="editor-tab-icon">📄</span>
        <span class="editor-tab-name" :title="openPath">{{ openPath }}</span>
        <span v-if="dirty" class="editor-dirty-dot" title="Unsaved changes">●</span>
      </div>
      <div class="editor-actions">
        <span v-if="saveStatus" class="editor-status" :class="saveStatus">{{ statusLabel }}</span>
        <button class="editor-action" :disabled="!dirty || saving" @click="onSave" title="Save (Ctrl/Cmd+S)">
          {{ saving ? 'Saving…' : 'Save' }}
        </button>
        <button class="editor-action" :disabled="!dirty" @click="onRevert" title="Discard changes">
          Revert
        </button>
      </div>
    </div>

    <div v-if="openPath" class="editor-body" @keydown="onKeydown">
      <pre class="editor-gutter" aria-hidden="true">{{ gutter }}</pre>
      <textarea
        ref="taRef"
        v-model="text"
        class="editor-textarea"
        spellcheck="false"
        autocapitalize="off"
        autocomplete="off"
        autocorrect="off"
        @input="onInput"
        @scroll="onScroll"
      ></textarea>
    </div>

    <div v-else class="editor-empty">
      <div class="editor-empty-card">
        <div class="editor-empty-icon">📂</div>
        <div class="editor-empty-title">No file open</div>
        <div class="editor-empty-hint">Pick a file from the explorer on the left.</div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch, nextTick } from 'vue'
import { useProjects } from '../composables/useProjects'

const props = defineProps<{
  projectId: string
  path: string | null
}>()

const emit = defineEmits<{
  saved: [path: string]
}>()

const { readFile, writeFile } = useProjects()

const openPath = ref<string | null>(null)
const text = ref('')
const original = ref('')
const saving = ref(false)
const saveStatus = ref<'' | 'saved' | 'error'>('')
const taRef = ref<HTMLTextAreaElement | null>(null)

const dirty = computed(() => text.value !== original.value)

const statusLabel = computed(() => {
  if (saveStatus.value === 'saved') return 'Saved'
  if (saveStatus.value === 'error') return 'Save failed'
  return ''
})

const gutter = computed(() => {
  const n = Math.max(1, text.value.split('\n').length)
  // Build "1\n2\n3..." -- pre tag preserves the line breaks for alignment.
  const lines: string[] = []
  for (let i = 1; i <= n; i++) lines.push(String(i))
  return lines.join('\n')
})

watch(() => [props.projectId, props.path] as const, async ([_pid, p]) => {
  if (!p) {
    openPath.value = null
    text.value = ''
    original.value = ''
    return
  }
  // Guard against switching files while a save in-flight to avoid stale writes.
  if (dirty.value && openPath.value && openPath.value !== p) {
    const ok = window.confirm(
      `"${openPath.value}" has unsaved changes. Discard and open "${p}"?`,
    )
    if (!ok) return
  }
  saveStatus.value = ''
  const content = await readFile(props.projectId, p)
  if (content === null) {
    text.value = ''
    original.value = ''
    openPath.value = p
    saveStatus.value = 'error'
    return
  }
  text.value = content
  original.value = content
  openPath.value = p
  nextTick(() => taRef.value?.focus())
}, { immediate: true })

function onInput(): void {
  if (saveStatus.value === 'saved') saveStatus.value = ''
}

function onScroll(e: Event): void {
  // Keep the gutter perfectly aligned with the textarea scroll position.
  const ta = e.target as HTMLTextAreaElement
  const gutterEl = ta.previousElementSibling as HTMLElement | null
  if (gutterEl) gutterEl.scrollTop = ta.scrollTop
}

async function onSave(): Promise<void> {
  if (!openPath.value || !dirty.value || saving.value) return
  saving.value = true
  saveStatus.value = ''
  const ok = await writeFile(props.projectId, openPath.value, text.value)
  saving.value = false
  if (ok) {
    original.value = text.value
    saveStatus.value = 'saved'
    emit('saved', openPath.value)
    // Clear the "Saved" pill after a moment so it doesn't linger.
    window.setTimeout(() => {
      if (saveStatus.value === 'saved') saveStatus.value = ''
    }, 1800)
  } else {
    saveStatus.value = 'error'
  }
}

function onRevert(): void {
  if (!dirty.value) return
  text.value = original.value
  saveStatus.value = ''
}

function onKeydown(e: KeyboardEvent): void {
  // Ctrl/Cmd+S to save.
  if ((e.ctrlKey || e.metaKey) && (e.key === 's' || e.key === 'S')) {
    e.preventDefault()
    onSave()
    return
  }
  // Tab inserts two spaces instead of changing focus.
  if (e.key === 'Tab' && !e.ctrlKey && !e.metaKey && !e.altKey) {
    const ta = e.target as HTMLTextAreaElement
    e.preventDefault()
    const start = ta.selectionStart
    const end = ta.selectionEnd
    const insert = '  '
    text.value = text.value.slice(0, start) + insert + text.value.slice(end)
    nextTick(() => {
      ta.selectionStart = ta.selectionEnd = start + insert.length
    })
  }
}
</script>
