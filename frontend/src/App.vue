<!--
  应用外壳（根组件）。
  - 布局：左侧导航栏（≥1000px 常驻）+ 主内容列 + 底部胶囊 TabBar（窄屏）。
    两者互斥，由 style.css 的断点决定，这里不需要判断屏宽。
  - 表单页（计划编辑、训练中）由路由 meta.hideTab 控制，藏掉导航并给主内容留出操作条的高度。
  - 具体页面在 src/views/，路由表在 src/router/index.ts。
-->
<script setup lang="ts">
import { computed } from 'vue'
import { RouterView, useRoute } from 'vue-router'

import SideRail from '@/components/SideRail.vue'
import TabBar from '@/components/TabBar.vue'

const route = useRoute()

// 表单类页面（meta.hideTab）走全屏：不显示导航，底部留出 form-bar 的高度
const showTab = computed(() => !route.meta.hideTab)
</script>

<template>
  <div class="app-shell">
    <!-- 表单页不渲染侧栏：宽屏下它常驻可点，填到一半误点会直接跳走、丢掉未保存的内容 -->
    <SideRail v-if="showTab" />

    <div class="app-col">
      <main class="app-main" :class="{ 'has-bar': !showTab }">
        <RouterView />
      </main>
    </div>

    <TabBar v-if="showTab" />
  </div>
</template>
