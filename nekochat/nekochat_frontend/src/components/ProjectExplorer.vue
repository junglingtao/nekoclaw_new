<template>
  <div class="explorer" :class="{ collapsed }">
    <div class="explorer-header">
      <button class="btn-collapse" :title="collapsed ? 'Expand explorer' : 'Collapse explorer'" @click="$emit('toggle')">
        <svg class="collapse-icon" :class="{ flipped: collapsed }" width="16" height="16" viewBox="0 0 16 16" fill="none">
          <polyline points="10,3 5,8 10,13" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
        </svg>
      </button>
      <template v-if="!collapsed">
        <span class="explorer-title" :title="project.root">{{ project.name }}</span>
        <button class="explorer-action" title="Refresh" @click="reloadAll">⟳</button>
      </template>
    </div>

    <template v-if="!collapsed">
      <div class="explorer-search">
        <input
          v-model="searchQuery"
          type="text"
          placeholder="Search in project…"
          @keydown.enter="runSearch"
        />
        <button
          v-if="searchQuery || searchHits.length"
          class="explorer-action"
          title="Clear"
          @click="clearSearch"
        >✕</button>
      </div>

      <!-- ── Search results view ─────────────────────────────────── -->
      <div v-if="searchHits.length || searchRan" class="explorer-search-results">
        <div class="search-meta">
          {{ searchHits.length }} hit<span v-if="searchHits.length !== 1">s</span>
          <span v-if="searchTruncated" class="search-meta-truncated">(truncated)</span>
        </div>
        <div
          v-for="(hit, i) in searchHits"
          :key="i"
          class="search-hit"
          @click="$emit('open', hit.path)"
        >
          <div class="search-hit-path">{{ hit.path }}<span class="search-hit-line">:{{ hit.line }}</span></div>
          <div class="search-hit-preview">{{ hit.preview }}</div>
        </div>
        <div v-if="!searchHits.length && searchRan" class="search-empty">No matches.</div>
      </div>

      <!-- ── Tree view ───────────────────────────────────────────── -->
      <div v-else class="explorer-tree">
        <TreeNode
          v-for="node in rootEntries"
          :key="node.path"
          :node="node"
          :project-id="project.id"
          :open-map="openMap"
          :children-map="childrenMap"
          :selected-path="selectedPath"
          @toggle="onToggle"
          @open="(p) => $emit('open', p)"
        />
        <div v-if="!rootEntries.length && !rootLoading" class="explorer-empty">
          Empty folder.
        </div>
        <div v-if="rootLoading" class="explorer-empty">Loading…</div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref, watch, onMounted } from 'vue'
import { useProjects, type Project, type TreeEntry, type SearchHit } from '../composables/useProjects'
import TreeNode from './TreeNode.vue'

const props = defineProps<{
  project: Project
  collapsed?: boolean
  selectedPath?: string | null
}>()

defineEmits<{
  open: [path: string]
  toggle: []
}>()

const { listTree, searchProject } = useProjects()

// ── Tree state ────────────────────────────────────────────────────
//
// We cache children per directory path so re-opening a folder is instant.
const rootEntries = ref<TreeEntry[]>([])
const rootLoading = ref(false)
const childrenMap = ref<Record<string, TreeEntry[]>>({})
const openMap = ref<Record<string, boolean>>({})

async function loadRoot(): Promise<void> {
  rootLoading.value = true
  try {
    rootEntries.value = await listTree(props.project.id, '')
  } finally {
    rootLoading.value = false
  }
}

async function onToggle(path: string): Promise<void> {
  const willOpen = !openMap.value[path]
  openMap.value = { ...openMap.value, [path]: willOpen }
  if (willOpen && !childrenMap.value[path]) {
    const kids = await listTree(props.project.id, path)
    childrenMap.value = { ...childrenMap.value, [path]: kids }
  }
}

async function reloadAll(): Promise<void> {
  childrenMap.value = {}
  // Keep openMap so the user's expansion shape survives the refresh; the
  // TreeNode will lazy-load each open folder again.
  for (const path of Object.keys(openMap.value)) {
    if (!openMap.value[path]) continue
    const kids = await listTree(props.project.id, path)
    childrenMap.value = { ...childrenMap.value, [path]: kids }
  }
  await loadRoot()
}

// ── Search ────────────────────────────────────────────────────────

const searchQuery = ref('')
const searchHits = ref<SearchHit[]>([])
const searchTruncated = ref(false)
const searchRan = ref(false)

async function runSearch(): Promise<void> {
  const q = searchQuery.value.trim()
  if (!q) {
    clearSearch()
    return
  }
  const hits = await searchProject(props.project.id, q, { maxResults: 200 })
  searchHits.value = hits
  searchTruncated.value = hits.length >= 200
  searchRan.value = true
}

function clearSearch(): void {
  searchQuery.value = ''
  searchHits.value = []
  searchTruncated.value = false
  searchRan.value = false
}

// ── Lifecycle ─────────────────────────────────────────────────────

watch(() => props.project.id, () => {
  rootEntries.value = []
  childrenMap.value = {}
  openMap.value = {}
  clearSearch()
  loadRoot()
})

onMounted(() => { loadRoot() })
</script>
