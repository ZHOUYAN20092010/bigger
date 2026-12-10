<!--
  底部导航。五个入口对应 router 里的五条一级路由。
  【加一个 Tab】改下面的 tabs 数组，并在 src/router/index.ts 补一条路由。
  图标是内联 SVG 的 24x24 描边路径，颜色跟随 currentColor。
-->
<script setup lang="ts">
import { RouterLink } from 'vue-router'

const tabs = [
  { to: '/', label: '今日', icon: 'M5 12h14M12 5v14M8 5h8M8 19h8' },
  {
    to: '/routines',
    label: '计划',
    icon: 'M4 6h16M4 12h16M4 18h10M18 16v4M16 18h4',
  },
  {
    to: '/history',
    label: '记录',
    icon: 'M12 8v4l3 2M21 12a9 9 0 1 1-9-9 9 9 0 0 1 9 9Z',
  },
  { to: '/stats', label: '统计', icon: 'M5 19v-7M12 19V5M19 19v-4' },
  {
    to: '/settings',
    label: '我的',
    icon: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6ZM19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.9.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.9.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.9V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1Z',
  },
]
</script>

<template>
  <nav class="tabbar" aria-label="主导航">
    <RouterLink
      v-for="tab in tabs"
      :key="tab.to"
      :to="tab.to"
      class="tab"
      exact-active-class="is-active"
    >
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path :d="tab.icon" />
      </svg>
      <span>{{ tab.label }}</span>
    </RouterLink>
  </nav>
</template>
