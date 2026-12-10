<!--
  今日页。
  职责：本周概览、进行中的训练、快捷开始（计划里的训练日 / 空白训练）、最近记录。
  数据：/api/stats 和 /api/routines 的 days；不做本地派生，口径全在后端。
-->
<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '@/api/client'
import AppSheet from '@/components/AppSheet.vue'
import { useAppStore } from '@/stores/app'
import type { SessionSummary, Stats } from '@/types'
import { fmtDate, fmtVolume, fmtWeight, relativeDay, todayISO, weekdayCN } from '@/utils/format'

const store = useAppStore()
const router = useRouter()

const stats = ref<Stats | null>(null)
const recent = ref<SessionSummary[]>([])
const loading = ref(true)
const error = ref('')
const sheetOpen = ref(false)
const starting = ref(0)

/** 计划日摊平：首页只关心「点一下就能开练」。 */
const dayOptions = computed(() =>
  store.routines.flatMap((routine) =>
    routine.days.map((day) => ({
      key: day.id,
      routine: routine.name,
      name: day.name,
      count: routine.exercise_count,
    })),
  ),
)

const goalPercent = computed(() => {
  if (!stats.value) return 0
  return Math.min(100, Math.round((stats.value.week_workouts / stats.value.week_goal) * 100))
})

onMounted(async () => {
  await Promise.all([loadStats(), loadRecent(), store.fetchRoutines().catch(() => undefined)])
  loading.value = false
})

async function loadStats() {
  try {
    stats.value = await api.get<Stats>('/api/stats')
  } catch (e) {
    error.value = e instanceof Error ? e.message : '概览加载失败'
  }
}

async function loadRecent() {
  try {
    const data = await api.get<{ sessions: SessionSummary[] }>('/api/sessions?limit=3')
    recent.value = data.sessions.filter((s) => s.finished)
  } catch {
    // 最近记录只是加分项，静默失败
  }
}

async function openSession(dayId: number) {
  if (starting.value) return
  starting.value = dayId
  try {
    const res = await api.post<{ session: { id: number } }>('/api/sessions', { day_id: dayId })
    sheetOpen.value = false
    await router.push(`/session/${res.session.id}`)
  } catch (e) {
    error.value = e instanceof Error ? e.message : '开始训练失败'
  } finally {
    starting.value = 0
  }
}

async function startBlank() {
  if (starting.value) return
  starting.value = -1
  try {
    const res = await api.post<{ session: { id: number } }>('/api/sessions', {
      name: '自由训练',
    })
    sheetOpen.value = false
    await router.push(`/session/${res.session.id}`)
  } catch (e) {
    error.value = e instanceof Error ? e.message : '开始训练失败'
  } finally {
    starting.value = 0
  }
}

function goActive() {
  if (stats.value?.active_session_id) void router.push(`/session/${stats.value.active_session_id}`)
}
</script>

<template>
  <section>
    <header class="page-head">
      <div>
        <h1 class="title">今天</h1>
        <p class="subtitle">{{ fmtDate(todayISO()) }} {{ weekdayCN(todayISO()) }}</p>
      </div>
      <RouterLink class="head-link" to="/exercises">动作库</RouterLink>
    </header>

    <p v-if="loading" class="state">加载中…</p>
    <p v-else-if="error && !stats" class="state state-error">{{ error }}</p>

    <template v-else-if="stats">
      <!-- 概览三格 -->
      <div class="stat-grid">
        <div class="card stat">
          <p class="stat-value stat-total">{{ stats.week_workouts }}<span class="stat-sub-inline">/{{ stats.week_goal }}</span></p>
          <p class="stat-label">本周训练</p>
          <div class="week-progress"><span :style="{ width: `${goalPercent}%` }" /></div>
        </div>
        <div class="card stat">
          <p class="stat-value" :class="stats.streak > 0 ? 'stat-soon' : ''">{{ stats.streak }}</p>
          <p class="stat-label">连续天数</p>
          <p class="stat-sub">
            {{ stats.days_since_training === 0 ? '今天练过了' : stats.days_since_training !== null ? `${stats.days_since_training} 天前练过` : '还没开始' }}
          </p>
        </div>
        <div class="card stat">
          <p class="stat-value">{{ fmtWeight(stats.weight) }}</p>
          <p class="stat-label">体重 kg</p>
          <p class="stat-sub">
            <template v-if="stats.weight_change !== null">
              {{ stats.weight_change > 0 ? '+' : '' }}{{ stats.weight_change }} kg
            </template>
            <template v-else>{{ stats.weight_day ? fmtDate(stats.weight_day) : '去记录一次' }}</template>
          </p>
        </div>
      </div>

      <!-- 进行中的训练 -->
      <div
        v-if="stats.active_session_id"
        class="active-card"
        style="margin-top: 14px"
        role="button"
        tabindex="0"
        @click="goActive"
        @keydown.enter="goActive"
      >
        <span class="active-dot" />
        <div class="item-main">
          <p class="item-name">继续训练</p>
          <p class="item-meta">{{ stats.active_session_name || '有一次训练还没结束' }}</p>
        </div>
        <span class="badge" style="background: rgba(255, 255, 255, 0.2); color: #fff">继续</span>
      </div>

      <!-- 开始训练 -->
      <div class="list-caption">
        <span>开始训练</span>
        <RouterLink class="link" to="/routines">管理计划</RouterLink>
      </div>

      <div v-if="dayOptions.length" class="day-grid">
        <button
          v-for="day in dayOptions.slice(0, 4)"
          :key="day.key"
          class="day-btn"
          type="button"
          :disabled="starting !== 0"
          @click="openSession(day.key)"
        >
          <span class="day-badge">{{ day.name.slice(0, 1) }}</span>
          <span class="day-btn-main">
            <span class="day-btn-name">{{ day.name }}</span>
            <span class="day-btn-meta">{{ day.routine }} · {{ day.count }} 个动作</span>
          </span>
          <span class="badge badge-accent">{{ starting === day.key ? '…' : '开练' }}</span>
        </button>
      </div>

      <button
        v-if="dayOptions.length > 4"
        class="btn btn-block"
        type="button"
        @click="sheetOpen = true"
      >
        查看全部 {{ dayOptions.length }} 个训练日
      </button>

      <div v-else-if="!dayOptions.length" class="card" style="margin-top: 0">
        <p class="panel-title">还没有训练计划</p>
        <p class="panel-desc" style="margin-bottom: 0">
          建一个「推 / 拉 / 腿」之类的计划，之后每次开练就不用重新想要练什么。
        </p>
        <RouterLink class="btn btn-primary btn-block" to="/routine/new">新建计划</RouterLink>
      </div>

      <button class="btn btn-block" type="button" @click="startBlank">
        空白训练（自己加动作）
      </button>

      <!-- 最近记录 -->
      <template v-if="recent.length">
        <div class="list-caption">
          <span>最近记录</span>
          <RouterLink class="link" to="/history">全部</RouterLink>
        </div>
        <ul class="item-list">
          <li v-for="session in recent" :key="session.id">
            <RouterLink :to="`/session/${session.id}`" class="card item">
              <div class="item-main">
                <p class="item-name">{{ session.name }}</p>
                <p class="item-meta">
                  <span>{{ relativeDay(session.started_at.slice(0, 10)) }}</span>
                  <span>{{ session.set_count }} 组</span>
                  <span>{{ fmtVolume(session.volume) }} kg 容量</span>
                </p>
              </div>
              <span class="chev" aria-hidden="true" />
            </RouterLink>
          </li>
        </ul>
      </template>

      <p v-if="error" class="state state-error">{{ error }}</p>
    </template>

    <AppSheet :open="sheetOpen" title="选择训练日" @close="sheetOpen = false">
      <button
        v-for="day in dayOptions"
        :key="day.key"
        class="picker-item"
        type="button"
        :disabled="starting !== 0"
        @click="openSession(day.key)"
      >
        <span>
          <span class="picker-name">{{ day.name }}</span>
          <span class="picker-meta">{{ day.routine }}</span>
        </span>
        <span class="badge badge-accent">开练</span>
      </button>
      <button class="btn btn-block" type="button" @click="startBlank">空白训练</button>
    </AppSheet>
  </section>
</template>

<style scoped>
/* 本周训练那个 n/目标 的后半段要小一号，别和主数字抢 */
.stat-sub-inline {
  font-size: 0.875rem;
  font-weight: 600;
  color: var(--text-3);
  letter-spacing: 0;
}
</style>
