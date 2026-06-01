<template>
  <div class="tree-node">
    <div
      class="tree-row"
      :class="{ 'is-dir': node.type === 'dir', 'is-selected': isSelected }"
      @click="onClick"
    >
      <span class="tree-indent" :style="{ width: (depth * 12) + 'px' }"></span>
      <span v-if="node.type === 'dir'" class="tree-caret" :class="{ open: isOpen }">
        <svg width="10" height="10" viewBox="0 0 16 16" fill="none">
          <polyline points="5,3 11,8 5,13" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
        </svg>
      </span>
      <span v-else class="tree-caret-spacer"></span>
      <span class="tree-icon">{{ node.type === 'dir' ? (isOpen ? '📂' : '📁') : '📄' }}</span>
      <span class="tree-name">{{ node.name }}</span>
    </div>

    <div v-if="node.type === 'dir' && isOpen" class="tree-children">
      <TreeNode
        v-for="child in children"
        :key="child.path"
        :node="child"
        :project-id="projectId"
        :open-map="openMap"
        :children-map="childrenMap"
        :selected-path="selectedPath"
        :depth="depth + 1"
        @toggle="(p) => $emit('toggle', p)"
        @open="(p) => $emit('open', p)"
      />
      <div v-if="!children.length" class="tree-empty">
        <span class="tree-indent" :style="{ width: ((depth + 1) * 12) + 'px' }"></span>
        <span class="tree-name dim">(empty)</span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { TreeEntry } from '../composables/useProjects'

const props = withDefaults(defineProps<{
  node: TreeEntry
  projectId: string
  openMap: Record<string, boolean>
  childrenMap: Record<string, TreeEntry[]>
  selectedPath?: string | null
  depth?: number
}>(), {
  depth: 0,
  selectedPath: null,
})

const emit = defineEmits<{
  toggle: [path: string]
  open: [path: string]
}>()

const isOpen = computed(() => !!props.openMap[props.node.path])
const isSelected = computed(() => props.selectedPath === props.node.path)
const children = computed(() => props.childrenMap[props.node.path] || [])

function onClick(): void {
  if (props.node.type === 'dir') emit('toggle', props.node.path)
  else emit('open', props.node.path)
}
</script>
