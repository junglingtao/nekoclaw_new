<template>
  <aside class="sidebar" :class="{ collapsed: isCollapsed }">
    <div class="sidebar-header">
      <template v-if="!isCollapsed">
        <img src="../assets/claw.png" class="logo-img" alt="NekoChat logo" />
        <h1>NekoChat</h1>
        <button
          class="btn-theme"
          :title="isDark ? 'Switch to light mode' : 'Switch to dark mode'"
          @click="toggleTheme"
        >
          {{ isDark ? '☀️' : '🌙' }}
        </button>
      </template>
      <button
        class="btn-collapse"
        :title="isCollapsed ? 'Expand sidebar' : 'Collapse sidebar'"
        @click="$emit('toggle-collapse')"
      >
        <svg class="collapse-icon" :class="{ flipped: isCollapsed }" width="16" height="16" viewBox="0 0 16 16" fill="none"><polyline points="10,3 5,8 10,13" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>
      </button>
    </div>

    <template v-if="!isCollapsed">
      <!-- ── File Explorer (when project is active) ───────────────── -->
      <div v-if="activeProject" class="file-explorer">
        <div class="explorer-header">
          <span class="explorer-title" :title="activeProject.root">{{ activeProject.name }}</span>
          <button class="explorer-action" title="Refresh" @click="reloadTree">⟳</button>
          <button class="explorer-action" title="Close project" @click="closeProject">✕</button>
        </div>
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

        <!-- Search results -->
        <div v-if="searchHits.length || searchRan" class="explorer-search-results">
          <div class="search-meta">
            {{ searchHits.length }} hit<span v-if="searchHits.length !== 1">s</span>
            <span v-if="searchTruncated" class="search-meta-truncated">(truncated)</span>
          </div>
          <div
            v-for="(hit, i) in searchHits"
            :key="i"
            class="search-hit"
            @click="openFile(hit.path)"
          >
            <div class="search-hit-path">{{ hit.path }}<span class="search-hit-line">:{{ hit.line }}</span></div>
            <div class="search-hit-preview">{{ hit.preview }}</div>
          </div>
          <div v-if="!searchHits.length && searchRan" class="search-empty">No matches.</div>
        </div>

        <!-- Tree view -->
        <div v-else class="explorer-tree">
          <TreeNode
            v-for="node in rootEntries"
            :key="node.path"
            :node="node"
            :project-id="activeProject.id"
            :open-map="treeOpenMap"
            :children-map="childrenMap"
            :selected-path="selectedPath"
            @toggle="onToggle"
            @open="openFile"
          />
          <div v-if="!rootEntries.length && !rootLoading" class="explorer-empty">
            Empty folder.
          </div>
          <div v-if="rootLoading" class="explorer-empty">Loading…</div>
        </div>
      </div>

      <!-- ── Open Folder Button (when no project) ────────────────── -->
      <div v-else class="sidebar-actions">
        <button class="btn-new" @click="newConversation()">
          <span>＋</span> New conversation
        </button>
        <button
          class="btn-new btn-open-folder"
          title="Register a folder on disk as a project"
          @click="openFolder"
        >
          <span>📁</span> Open Folder…
        </button>
      </div>

      <!-- ── Conversations ───────────────────────────────────────── -->
      <div class="conv-section">
        <div class="conv-section-header">
          <span>Conversations</span>
          <button class="btn-new-icon-small" title="New conversation" @click="newConversation()">＋</button>
        </div>
        <div class="conv-list">
          <div
            v-for="c in conversations"
            :key="c.id"
            class="conv-item"
            :class="{ active: activeId === c.id }"
            @click="selectConversation(c.id)"
          >
            <span class="conv-preview">{{ c.preview || 'New conversation' }}</span>
            <button class="conv-delete" title="Delete" @click.stop="deleteConversation(c.id)">✕</button>
          </div>
        </div>
      </div>
    </template>

    <template v-else>
      <div class="collapsed-actions">
        <button class="btn-new-icon" title="New conversation" @click="newConversation()">＋</button>
        <button
          class="btn-theme"
          :title="isDark ? 'Switch to light mode' : 'Switch to dark mode'"
          @click="toggleTheme"
        >
          {{ isDark ? '☀️' : '🌙' }}
        </button>
      </div>
    </template>
  </aside>
</template>

<script setup lang="ts">
import { computed, ref, onMounted, watch } from 'vue'
import type { Conversation } from '../composables/useChat'
import { useProjects, type Project, type TreeEntry, type SearchHit } from '../composables/useProjects'
import TreeNode from './TreeNode.vue'

const props = withDefaults(defineProps<{
  conversations: Conversation[]
  activeId?: string | null
  isDark: boolean
  isCollapsed?: boolean
}>(), {
  activeId: null,
  isCollapsed: false,
})

const emit = defineEmits<{
  new: [projectId?: string | null]
  select: [id: string]
  delete: [id: string]
  'toggle-theme': []
  'toggle-collapse': []
  'open-file': [path: string]
}>()

const { projects, refresh, createProject, deleteProject, listTree, searchProject } = useProjects()

// ── Active project ─────────────────────────────────────────────────
const activeProject = computed<Project | null>(() => {
  const activeConv = props.conversations.find(c => c.id === props.activeId)
  if (!activeConv?.projectId) return null
  return projects.value.find(p => p.id === activeConv.projectId) || null
})

function closeProject(): void {
  // Switch to a non-project conversation or create new one
  const nonProjectConv = props.conversations.find(c => !c.projectId)
  if (nonProjectConv) {
    selectConversation(nonProjectConv.id)
  } else {
    newConversation()
  }
}

// ── File tree state ────────────────────────────────────────────────
const rootEntries = ref<TreeEntry[]>([])
const rootLoading = ref(false)
const childrenMap = ref<Record<string, TreeEntry[]>>({})
const treeOpenMap = ref<Record<string, boolean>>({})
const selectedPath = ref<string | null>(null)

async function loadRoot(): Promise<void> {
  if (!activeProject.value) return
  rootLoading.value = true
  try {
    rootEntries.value = await listTree(activeProject.value.id, '')
  } finally {
    rootLoading.value = false
  }
}

async function onToggle(path: string): Promise<void> {
  const willOpen = !treeOpenMap.value[path]
  treeOpenMap.value = { ...treeOpenMap.value, [path]: willOpen }
  if (willOpen && !childrenMap.value[path]) {
    if (!activeProject.value) return
    const kids = await listTree(activeProject.value.id, path)
    childrenMap.value = { ...childrenMap.value, [path]: kids }
  }
}

async function reloadTree(): Promise<void> {
  childrenMap.value = {}
  await loadRoot()
}

watch(() => activeProject.value?.id, () => {
  rootEntries.value = []
  childrenMap.value = {}
  treeOpenMap.value = {}
  loadRoot()
})

onMounted(() => {
  if (activeProject.value) loadRoot()
})

// ── Search ─────────────────────────────────────────────────────────
const searchQuery = ref('')
const searchHits = ref<SearchHit[]>([])
const searchTruncated = ref(false)
const searchRan = ref(false)

async function runSearch(): Promise<void> {
  if (!activeProject.value) return
  const q = searchQuery.value.trim()
  if (!q) {
    clearSearch()
    return
  }
  const hits = await searchProject(activeProject.value.id, q, { maxResults: 200 })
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

// ── File operations ────────────────────────────────────────────────
function openFile(path: string): void {
  selectedPath.value = path
  emit('open-file', path)
}

// ── Conversation operations ────────────────────────────────────────
function newConversation(projectId: string | null = null): void {
  emit('new', projectId)
}

function selectConversation(id: string): void { emit('select', id) }
function deleteConversation(id: string): void { emit('delete', id) }
function toggleTheme(): void { emit('toggle-theme') }

// ── Project operations ─────────────────────────────────────────────
async function openFolder(): Promise<void> {
  const root = window.prompt(
    'Enter the absolute path of the folder to open as a project:\n\n' +
    'e.g.  D:\\code\\my-project   or   /home/me/code/my-project',
  )
  if (!root) return
  const defaultName = root.replace(/[\\/]+$/, '').split(/[\\/]/).pop() || 'project'
  const name = window.prompt('Project name:', defaultName)
  if (name === null) return
  const proj = await createProject(name.trim() || defaultName, root.trim())
  if (proj) {
    newConversation(proj.id)
  } else {
    window.alert('Failed to register project. Check the path exists.')
  }
}
</script>
