<!--
  训练记录列表。
  按月份分组（「2026 年 12 月」），每条显示日期、组数、容量、时长；点进去看详情。
  进行中的训练也会出现在最上面，带「进行中」徽章，避免用户忘了结束。
-->
<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { api } from '@/api/client'
import type { SessionSummary } from '@/types'
import { fmtDate, fmtDuration, fmtTime, fmtVolume, weekdayCN } from '@/utils/format'

const sessions = ref<SessionSummary[]>([])
const loading = ref(true)
const error = ref('')

const grouped = computed(() => {
  const map = new Map<string, SessionSummary[]>()
  for (const session of sessions.value) {
    const key = session.started_at.slice(0, 7)
    if (!map.has(key)) map.set(key, [])
    map.get(key)!.push(session)
  }
  return [...map.entries()].map(([month, items]) => ({ month, items }))
})

function monthLabel(key: string): string {
  const [y, m] = key.split('-')
  return `${y} 年 ${Number(m)} 月`
}

onMounted(async () => {
  try {
    const data = await api.get<{ sessions: SessionSummary[] }>('/api/sessions?limit=100')
    sessions.value = data.sessions
  } catch (e) {
    error.value = e instanceof Error ? e.message : '记录加载失败'
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <section>
    <header class="page-head">
      <div>
        <h1 class="title">记录</h1>
        <p class="subtitle">{{ sessions.length }} 次训练</p>
      </div>
    </header>

    <p v-if="loading" class="state">加载中…</p>
    <p v-else-if="error" class="state state-error">{{ error }}</p>

    <div v-else-if="sessions.length === 0" class="empty">
      <div class="empty-icon">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M12 8v4l3 2M21 12a9 9 0 1 1-9-9 9 9 0 0 1 9 9Z" />
        </svg>
      </div>
      <p class="empty-title">还没有训练记录</p>
      <p class="empty-hint">去「今日」开一次训练，练完这里就有数据了。</p>
      <RouterLink class="btn btn-primary btn-block" to="/">开始训练</RouterLink>
    </div>

    <!-- 标题和它那一组列表必须在同一个循环里：原来拆成两个 v-for，
         结果是三个月份标题先连着排出来、所有记录再跟在下面，
         看着像分组坏了 -->
    <template v-else>
      <template v-for="group in grouped" :key="group.month">
        <div class="list-caption">
          <span>{{ monthLabel(group.month) }}</span>
          <span class="caption-count">{{ group.items.length }} 次</span>
        </div>

        <ul class="item-list" style="margin-bottom: 4px">
          <li v-for="session in group.items" :key="session.id">
            <RouterLink :to="`/session/${session.id}`" class="card item">
              <div class="item-main">
                <p class="item-name">
                  {{ session.name }}
                  <span v-if="!session.finished" class="badge badge-accent" style="margin-left: 6px">进行中</span>
                </p>
                <p class="item-meta">
                  <span>{{ fmtDate(session.started_at.slice(0, 10)) }} {{ weekdayCN(session.started_at.slice(0, 10)) }}</span>
                  <span>{{ fmtTime(session.started_at) }}</span>
                  <span>{{ session.set_count }} 组</span>
                  <span>{{ fmtVolume(session.volume) }} kg</span>
                  <span v-if="session.finished">{{ fmtDuration(session.duration_min) }}</span>
                </p>
              </div>
              <span class="chev" aria-hidden="true" />
            </RouterLink>
          </li>
        </ul>
      </template>
    </template>
  </section>
</template>
