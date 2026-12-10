<!--
  应用外壳（根组件）。
  - 布局：主内容列 + 底部 TabBar。
  - 表单页（计划编辑、训练中）由路由 meta.hideTab 控制，藏掉底部导航并给主内容留出操作条的高度。
  - 具体页面在 src/views/，路由表在 src/router/index.ts。
-->
<script setup lang="ts">
import { computed } from 'vue'
import { RouterView, useRoute } from 'vue-router'

import TabBar from '@/components/TabBar.vue'

const route = useRoute()

// 表单类页面（meta.hideTab）走全屏：不显示底部导航，底部留出 form-bar 的高度
const showTab = computed(() => !route.meta.hideTab)
</script>

<template>
  <div class="app-shell">
    <div class="app-col">
      <main class="app-main" :class="{ 'has-bar': !showTab }">
        <RouterView />
      </main>
    </div>

    <TabBar v-if="showTab" />
  </div>
</template>
