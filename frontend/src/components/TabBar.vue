<!--
  底部导航。五个入口对应 router 里的五条一级路由。
  【加一个 Tab】改下面的 tabs 数组，并在 src/router/index.ts 补一条路由；
  桌面侧栏（SideRail.vue）里另有一份入口表，两处要一起加。
  图标是内联 SVG 的 24x24 描边路径，颜色跟随 currentColor。
-->
<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'

const route = useRoute()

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

const active = computed(() => route.path)

const bar = ref<HTMLElement | null>(null)
const indicator = ref({ left: 0, top: 0, width: 0, height: 0, ready: false })
const fading = ref(false)
const shaking = ref(false)
let observer: ResizeObserver | undefined
let fadeTimer: ReturnType<typeof setTimeout> | undefined
let shakeTimer: ReturnType<typeof setTimeout> | undefined
let frame = 0

function measure() {
  const el = bar.value
  if (!el) return
  const index = tabs.findIndex((t) => t.to === active.value)
  const link = el.querySelectorAll<HTMLElement>('a.tab')[index]
  if (!link) return
  indicator.value = {
    left: link.offsetLeft,
    top: link.offsetTop,
    width: link.offsetWidth,
    height: link.offsetHeight,
    ready: true,
  }
}

function triggerFade() {
  fading.value = false
  if (fadeTimer) clearTimeout(fadeTimer)
  requestAnimationFrame(() => {
    fading.value = true
    fadeTimer = setTimeout(() => (fading.value = false), 680)
  })
}

function shake() {
  shaking.value = false
  if (shakeTimer) clearTimeout(shakeTimer)
  cancelAnimationFrame(frame)
  frame = requestAnimationFrame(() => {
    shaking.value = true
    shakeTimer = setTimeout(() => (shaking.value = false), 460)
  })
}

function onTabClick(to: string, event: MouseEvent) {
  if (to !== active.value) return
  event.preventDefault()
  shake()
}

watch(active, () => {
  triggerFade()
  void nextTick(measure)
})

onMounted(() => {
  void nextTick(measure)
  observer = new ResizeObserver(measure)
  if (bar.value) observer.observe(bar.value)
  void document.fonts.ready.then(measure)
})
onBeforeUnmount(() => {
  observer?.disconnect()
  if (fadeTimer) clearTimeout(fadeTimer)
  if (shakeTimer) clearTimeout(shakeTimer)
  cancelAnimationFrame(frame)
})
</script>

<template>
  <!-- 垫层必须和浮岛同一层级、且在它之前渲染：浮岛离底 12px，
       那 12px 的缝里会露出滚过去的半行字，靠这层底色渐变吃掉 -->
  <div class="tabbar-scrim" aria-hidden="true" />
  <nav ref="bar" class="tabbar" :class="{ 'is-shaking': shaking }" aria-label="主导航">
    <span
      class="tab-indicator"
      :class="{ 'is-ready': indicator.ready, 'is-fading': fading }"
      :style="{
        width: `${indicator.width}px`,
        height: `${indicator.height}px`,
        transform: `translate(${indicator.left}px, ${indicator.top}px)`,
      }"
      aria-hidden="true"
    />
    <RouterLink
      v-for="tab in tabs"
      :key="tab.to"
      :to="tab.to"
      class="tab"
      :class="{ 'is-active': active === tab.to, 'is-shaking': shaking && active === tab.to }"
      @click="onTabClick(tab.to, $event)"
    >
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path :d="tab.icon" />
      </svg>
      <span>{{ tab.label }}</span>
    </RouterLink>
  </nav>
</template>
