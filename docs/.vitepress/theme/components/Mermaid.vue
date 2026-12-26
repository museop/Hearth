<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useData } from 'vitepress'

const props = defineProps<{
  code: string
}>()

const { isDark } = useData()
const svg = ref('')
const error = ref('')

let renderSeq = 0

async function renderDiagram() {
  if (typeof window === 'undefined') return
  const source = decodeURIComponent(props.code)
  try {
    const mermaid = (await import('mermaid')).default
    mermaid.initialize({
      startOnLoad: false,
      theme: isDark.value ? 'dark' : 'neutral',
      securityLevel: 'loose',
      fontFamily: '"Pretendard Variable", Pretendard, -apple-system, BlinkMacSystemFont, sans-serif',
    })
    const id = `mermaid-${Date.now()}-${++renderSeq}`
    const result = await mermaid.render(id, source)
    svg.value = result.svg
    error.value = ''
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  }
}

onMounted(renderDiagram)
watch(isDark, renderDiagram)
</script>

<template>
  <div class="mermaid-box">
    <div v-if="svg" class="mermaid-svg" v-html="svg" />
    <pre v-else-if="error" class="mermaid-error">{{ error }}</pre>
    <div v-else class="mermaid-loading">다이어그램 렌더링 중...</div>
  </div>
</template>
