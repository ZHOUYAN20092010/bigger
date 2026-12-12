<!--
  左侧导航栏（≥1000px 才出现，窄屏 display:none）。

  为什么桌面上要有它：原来整站是一条 560 上限的手机列居中摆在浏览器中间，
  1280 的屏两侧各空 360px，底栏还缩成中间一小条，看着像没做完。
  桌面上把五个一级入口竖起来放左边，内容列就能放宽到 760，
  底栏同时隐藏（见 style.css 的 .tabbar 断点）——这是过期啦那套形态。

  窄屏不渲染任何东西：手机上的主导航仍然是底部胶囊，两边不重复。
  用 CSS 隐藏而不是 v-if，是因为这里要读统计接口，多一次请求不值当；
  组件本身在窄屏没有任何可见盒子，不影响布局。
-->
<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { RouterLink, useRoute } from 'vue-router'

import { useAppStore } from '@/stores/app'

const store = useAppStore()
const route = useRoute()

const tabs = [
  { to: '/', label: '今日', icon: 'M5 12h14M12 5v14M8 5h8M8 19h8' },
  { to: '/routines', label: '计划', icon: 'M4 6h16M4 12h16M4 18h10M18 16v4M16 18h4' },
  { to: '/history', label: '记录', icon: 'M12 8v4l3 2M21 12a9 9 0 1 1-9-9 9 9 0 0 1 9 9Z' },
  { to: '/stats', label: '统计', icon: 'M5 19v-7M12 19V5M19 19v-4' },
  {
    to: '/settings',
    label: '我的',
    icon: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6ZM19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.9.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.9.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.9V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1Z',
  },
]

/** 不在底栏、但桌面上值得直连的几页。手机上它们从首页/我的点进去。 */
const extras = [
  { to: '/calendar', label: '训练日历', icon: 'M4 7h16M4 7v12h16V7M8 3v4M16 3v4M8 12h3M13 12h3M8 16h3' },
  { to: '/photos', label: '进度照片', icon: 'M4 6h16v12H4zM8 10a1.5 1.5 0 1 0 0-.01M4 17l5-5 4 4 3-3 4 4' },
  { to: '/nutrition', label: '饮食记录', icon: 'M6 3v8a3 3 0 0 0 6 0V3M9 11v10M17 3c-1.5 2-2 4-2 6v3h4v-3c0-2-.5-4-2-6ZM17 12v9' },
  { to: '/exercises', label: '动作库', icon: 'M6.5 6.5v11M17.5 6.5v11M9 9h6v6H9z' },
  { to: '/body', label: '身体数据', icon: 'M4 19V9M10 19V5M16 19v-6M22 19h-2' },
]

const stats = computed(() => store.stats)
const percent = computed(() => {
  const s = stats.value
  if (!s || !s.week_goal) return 0
  return Math.min(100, Math.round((s.week_workouts / s.week_goal) * 100))
})

/** 一级页按路径前缀高亮：/routine/:id 这类表单页不属于任何一级页 */
function isActive(to: string): boolean {
  return to === '/' ? route.path === '/' : route.path.startsWith(to)
}

onMounted(() => {
  // 侧栏常驻，进度卡要能自己取到数；失败就让卡片显示占位，不弹错
  void store.fetchStats().catch(() => undefined)
})
</script>

<template>
  <aside class="app-rail" aria-label="主导航">
    <div class="rail-brand">
      <span class="rail-logo">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M2.5 12h3M18.5 12h3M6.5 7.5v9M17.5 7.5v9M9.5 5.5v13M14.5 5.5v13" />
        </svg>
      </span>
      <span>
        <span class="rail-name">我的奋斗</span>
        <span class="rail-sub">训练日志</span>
      </span>
    </div>

    <div class="rail-scroll">
      <nav class="rail-nav">
        <RouterLink
          v-for="tab in tabs"
          :key="tab.to"
          :to="tab.to"
          class="rail-item"
          :class="{ 'is-active': isActive(tab.to) }"
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path :d="tab.icon" />
          </svg>
          <span>{{ tab.label }}</span>
          <!-- 有没结束的训练时，在「今日」后面点一个小绿点：
               手机上是靠首页横幅提醒的，桌面不进首页就看不见 -->
          <span
            v-if="tab.to === '/' && stats?.active_session_id"
            class="rail-dot"
            aria-label="有进行中的训练"
          />
        </RouterLink>
      </nav>

      <p class="rail-group">资料</p>
      <nav class="rail-nav">
        <RouterLink
          v-for="link in extras"
          :key="link.to"
          :to="link.to"
          class="rail-item"
          :class="{ 'is-active': isActive(link.to) }"
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path :d="link.icon" />
          </svg>
          <span>{{ link.label }}</span>
        </RouterLink>
      </nav>

      <div v-if="stats" class="rail-card">
        <p class="rail-card-title">
          <span>本周训练</span>
          <span>{{ stats.week_goal }} 次目标</span>
        </p>
        <p class="rail-card-value">
          {{ stats.week_workouts }}<small>/ {{ stats.week_goal }}</small>
        </p>
        <div class="week-progress">
          <span :style="{ width: `${percent}%` }" />
        </div>
        <p v-if="stats.streak" class="rail-card-title" style="margin-top: 10px">
          <span>连续</span>
          <span>{{ stats.streak }} 天</span>
        </p>
      </div>
    </div>
  </aside>
</template>
