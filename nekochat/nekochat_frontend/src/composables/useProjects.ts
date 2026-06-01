import { ref, computed, onMounted } from 'vue'

// ── Types matching backend payloads ─────────────────────────────────

export interface Project {
  id: string
  name: string
  root: string
  created_at: string
  exists: boolean
}

export interface TreeEntry {
  name: string
  path: string
  type: 'dir' | 'file'
  size: number | null
}

export interface SearchHit {
  path: string
  line: number
  preview: string
}

// ── Module-level singleton state ────────────────────────────────────
//
// We keep a single Project list shared across components so that the
// Sidebar (grouping) and the Workspace (file tree) stay in sync without
// the App.vue having to thread props down.

const projects = ref<Project[]>([])
const loading = ref(false)
const error = ref<string | null>(null)

async function refresh(): Promise<void> {
  loading.value = true
  error.value = null
  try {
    const res = await fetch('/api/projects')
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const data = (await res.json()) as { projects?: Project[] }
    projects.value = data.projects || []
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    loading.value = false
  }
}

async function createProject(name: string, root: string): Promise<Project | null> {
  error.value = null
  try {
    const res = await fetch('/api/projects', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, root }),
    })
    if (!res.ok) {
      const data = (await res.json().catch(() => ({}))) as { error?: string }
      throw new Error(data.error || `HTTP ${res.status}`)
    }
    const proj = (await res.json()) as Project
    // Replace or append in the local cache.
    const idx = projects.value.findIndex(p => p.id === proj.id)
    if (idx >= 0) projects.value[idx] = proj
    else projects.value = [proj, ...projects.value]
    return proj
  } catch (e) {
    error.value = (e as Error).message
    return null
  }
}

async function deleteProject(id: string): Promise<boolean> {
  error.value = null
  try {
    const res = await fetch(`/api/projects/${id}`, { method: 'DELETE' })
    if (!res.ok) {
      const data = (await res.json().catch(() => ({}))) as { error?: string }
      throw new Error(data.error || `HTTP ${res.status}`)
    }
    projects.value = projects.value.filter(p => p.id !== id)
    return true
  } catch (e) {
    error.value = (e as Error).message
    return false
  }
}

async function renameProject(id: string, name: string): Promise<Project | null> {
  try {
    const res = await fetch(`/api/projects/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name }),
    })
    if (!res.ok) return null
    const proj = (await res.json()) as Project
    const idx = projects.value.findIndex(p => p.id === proj.id)
    if (idx >= 0) projects.value[idx] = proj
    return proj
  } catch {
    return null
  }
}

async function bindConversation(
  conversationId: string,
  projectId: string | null,
): Promise<boolean> {
  try {
    const res = await fetch(`/api/conversations/${conversationId}/project`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ project_id: projectId }),
    })
    return res.ok
  } catch {
    return false
  }
}

async function listTree(
  projectId: string,
  path = '',
  showHidden = false,
): Promise<TreeEntry[]> {
  const q = new URLSearchParams()
  if (path) q.set('path', path)
  if (showHidden) q.set('hidden', '1')
  const res = await fetch(`/api/projects/${projectId}/tree?${q.toString()}`)
  if (!res.ok) return []
  const data = (await res.json()) as { entries?: TreeEntry[] }
  return data.entries || []
}

async function readFile(projectId: string, path: string): Promise<string | null> {
  const q = new URLSearchParams({ path })
  const res = await fetch(`/api/projects/${projectId}/file?${q.toString()}`)
  if (!res.ok) return null
  const data = (await res.json()) as { content?: string }
  return data.content ?? null
}

async function writeFile(
  projectId: string,
  path: string,
  content: string,
): Promise<boolean> {
  const q = new URLSearchParams({ path })
  const res = await fetch(`/api/projects/${projectId}/file?${q.toString()}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ content }),
  })
  return res.ok
}

async function searchProject(
  projectId: string,
  pattern: string,
  options: { caseSensitive?: boolean; maxResults?: number } = {},
): Promise<SearchHit[]> {
  const res = await fetch(`/api/projects/${projectId}/search`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      pattern,
      case_sensitive: !!options.caseSensitive,
      max_results: options.maxResults ?? 200,
    }),
  })
  if (!res.ok) return []
  const data = (await res.json()) as { hits?: SearchHit[] }
  return data.hits || []
}

// ── Composable handle ──────────────────────────────────────────────

export function useProjects() {
  const byId = computed<Record<string, Project>>(() => {
    const map: Record<string, Project> = {}
    for (const p of projects.value) map[p.id] = p
    return map
  })

  onMounted(() => {
    if (!projects.value.length && !loading.value) {
      refresh()
    }
  })

  return {
    projects,
    byId,
    loading,
    error,
    refresh,
    createProject,
    deleteProject,
    renameProject,
    bindConversation,
    listTree,
    readFile,
    writeFile,
    searchProject,
  }
}
