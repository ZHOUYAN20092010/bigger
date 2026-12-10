<!--
  计划列表。
  每张卡显示：计划名、训练日的胶囊、动作总数；点进去编辑。
  这里不做展开，编辑页才是唯一的入口——避免两处都能改结构。
-->
<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { useAppStore } from '@/stores/app'
import type { Routine } from '@/types'

const store = useAppStore()
const loading = ref(true)
const error = ref('')

onMounted(async () => {
  try {
    await store.fetchRoutines(true)
  } catch (e) {
    error.value = e instanceof Error ? e.message : '计划加载失败'
  } finally {
    loading.value = false
  }
})

function dayNames(routine: Routine): string {
  return routine.days.map((d) => d.name).join(' · ')
}
</script>

<template>
  <section>
    <header class="page-head">
      <div>
        <h1 class="title">计划</h1>
        <p class="subtitle">把常练的组合存下来，开练时直接照着做</p>
      </div>
    </header>

    <p v-if="loading" class="state">加载中…</p>
    <p v-else-if="error" class="state state-error">{{ error }}</p>

    <div v-else-if="store.routines.length === 0" class="empty">
      <div class="empty-icon">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M4 7h16M4 12h16M4 17h10" />
        </svg>
      </div>
      <p class="empty-title">还没有计划</p>
      <p class="empty-hint">从「推 / 拉 / 腿」开始，比每天临场想练什么容易坚持。</p>
      <RouterLink class="btn btn-primary btn-block" to="/routine/new">新建第一个计划</RouterLink>
    </div>

    <ul v-else class="item-list">
      <li v-for="routine in store.routines" :key="routine.id">
        <RouterLink :to="`/routine/${routine.id}`" class="card item">
          <div class="item-main">
            <p class="item-name">{{ routine.name }}</p>
            <p class="item-meta">
              <span>{{ routine.day_count }} 个训练日</span>
              <span>{{ routine.exercise_count }} 个动作</span>
            </p>
            <p v-if="dayNames(routine)" class="item-note">{{ dayNames(routine) }}</p>
            <p v-else class="item-note">还没排训练日</p>
          </div>
          <span class="chev" aria-hidden="true" />
        </RouterLink>
      </li>
    </ul>

    <RouterLink v-if="store.routines.length" class="fab" to="/routine/new" aria-label="新建计划">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>
    </RouterLink>
  </section>
</template>
