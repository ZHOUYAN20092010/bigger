<!--
  通用底部弹层。
  - Teleport 到 body：避免被 .app-shell 的 max-width / overflow 裁掉
  - 点遮罩关闭，Esc 关闭
  - 内容区可滚动，底部固定（slot 里自己放按钮）
-->
<script setup lang="ts">
import { onBeforeUnmount, watch } from 'vue'

const props = defineProps<{ open: boolean; title?: string }>()
const emit = defineEmits<{ close: [] }>()

function onKey(event: KeyboardEvent) {
  if (event.key === 'Escape') emit('close')
}

watch(
  () => props.open,
  (open) => {
    if (open) document.addEventListener('keydown', onKey)
    else document.removeEventListener('keydown', onKey)
  },
)

onBeforeUnmount(() => document.removeEventListener('keydown', onKey))
</script>

<template>
  <Teleport to="body">
    <template v-if="open">
      <div class="sheet-mask" @click="emit('close')" />
      <div class="sheet" role="dialog" aria-modal="true" :aria-label="title">
        <div class="sheet-grip" />
        <header class="sheet-head">
          <h2 class="sheet-title">{{ title }}</h2>
          <button class="sheet-close" type="button" aria-label="关闭" @click="emit('close')">
            ✕
          </button>
        </header>
        <div class="sheet-body">
          <slot />
        </div>
        <div v-if="$slots.footer" class="sheet-foot">
          <slot name="footer" />
        </div>
      </div>
    </template>
  </Teleport>
</template>
