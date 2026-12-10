<!--
  训练页 / 训练详情页。
  /session/new?day_id=3 → 开一次训练（后端铺好模板组），随后 replace 成 /session/:id
  /session/:id          → 进行中就记录，已结束就只读展示

  【为什么输入框用 @change 而不是 @input】
  每敲一个数字就 PATCH 会把网络打满，而且输入 12 的过程中会先发一次 1。
  失焦 / 回车时才保存，输入过程只在本地更新。
-->
<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api } from '@/api/client'
import AppSheet from '@/components/AppSheet.vue'
import ExercisePicker from '@/components/ExercisePicker.vue'
import { useAppStore } from '@/stores/app'
import type { Exercise, SessionDetail, SessionExercise, WorkSet } from '@/types'
import { fmtDate, fmtClock, fmtDuration, fmtVolume, fmtWeight, fmtTime } from '@/utils/format'

const route = useRoute()
const router = useRouter()
const store = useAppStore()

const detail = ref<SessionDetail | null>(null)
const loading = ref(true)
const error = ref('')
const toast = ref('')
const pickerOpen = ref(false)
const finishOpen = ref(false)
const finishNote = ref('')
const finishing = ref(false)
const busySet = ref(0)
const addingExercise = ref(false)

const now = ref(Date.now())
let ticker: number | null = null
let toastTimer: number | null = null

const finished = computed(() => Boolean(detail.value?.finished))
const startedMs = computed(() => (detail.value ? new Date(detail.value.started_at).getTime() : 0))
const elapsed = computed(() => {
  if (!detail.value) return 0
  const end = detail.value.finished_at ? new Date(detail.value.finished_at).getTime() : now.value
  return Math.max(0, Math.floor((end - startedMs.value) / 1000))
})

/** 本地实时汇总：输入过程中数字就跟着变，不用等下一次请求 */
const liveVolume = computed(() => {
  if (!detail.value) return 0
  let sum = 0
  for (const group of detail.value.exercises) {
    for (const set of group.sets) sum += Number(set.weight || 0) * Number(set.reps || 0)
  }
  return Math.round(sum)
})
const liveSets = computed(() => {
  if (!detail.value) return 0
  return detail.value.exercises.reduce(
    (sum, group) => sum + group.sets.filter((s) => Number(s.reps) > 0).length,
    0,
  )
})

const rest = reactive({ total: 0, left: 0, name: '', active: false })
let restTimer: number | null = null

/**
 * 动作卡右上角的角标：显示这个动作的最大重量。
 * 别用容量（重量×次数）—— 那个数字带 kg 单位会有歧义，45kg×8 组写成 360 kg 很像笔误。
 * 一组都没记时返回「—」，比 0 kg 干净。
 */
function topWeight(group: SessionExercise): string {
  let max = 0
  for (const set of group.sets) {
    const weight = Number(set.weight || 0)
    if (weight > max) max = weight
  }
  return max > 0 ? `${fmtWeight(max)} kg` : '—'
}

onMounted(async () => {
  ticker = window.setInterval(() => {
    now.value = Date.now()
  }, 1000)
  await bootstrap()
})

onBeforeUnmount(() => {
  if (ticker !== null) window.clearInterval(ticker)
  if (restTimer !== null) window.clearInterval(restTimer)
  if (toastTimer !== null) window.clearTimeout(toastTimer)
})

async function bootstrap() {
  try {
    if (route.name === 'session-new') {
      const dayId = Number(route.query.day_id || 0)
      const res = await api.post<{ session: SessionDetail }>(
        '/api/sessions',
        dayId ? { day_id: dayId } : { name: '自由训练' },
      )
      detail.value = res.session
      finishNote.value = res.session.note
      // replace：避免用户从训练页返回时又触发一次「开始训练」
      await router.replace(`/session/${res.session.id}`)
      if (res.session.exercises.length === 0) pickerOpen.value = true
    } else {
      const id = Number(route.params.id)
      detail.value = await api.get<SessionDetail>(`/api/sessions/${id}`)
      finishNote.value = detail.value.note
    }
    if (detail.value.exercises.length) await store.fetchExercises()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '训练加载失败'
  } finally {
    loading.value = false
  }
}

function showToast(text: string, ms = 2200) {
  toast.value = text
  if (toastTimer !== null) window.clearTimeout(toastTimer)
  toastTimer = window.setTimeout(() => {
    toast.value = ''
    toastTimer = null
  }, ms)
}

async function refresh() {
  if (!detail.value) return
  detail.value = await api.get<SessionDetail>(`/api/sessions/${detail.value.id}`)
}

async function saveField(set: WorkSet, field: 'weight' | 'reps') {
  if (!detail.value || finished.value) return
  try {
    await api.patch(`/api/sessions/${detail.value.id}/sets/${set.id}`, {
      [field]: Number(set[field] || 0),
    })
  } catch (e) {
    showToast(e instanceof Error ? e.message : '保存失败', 3000)
    await refresh().catch(() => undefined)
  }
}

async function toggleDone(group: SessionExercise, set: WorkSet) {
  if (!detail.value || finished.value || busySet.value) return
  busySet.value = set.id
  const next = !set.done
  try {
    await api.patch(`/api/sessions/${detail.value.id}/sets/${set.id}`, { done: next })
    set.done = next
    if (next) startRest(group)
    else if (rest.name === group.name) stopRest()
  } catch (e) {
    showToast(e instanceof Error ? e.message : '勾选失败', 3000)
  } finally {
    busySet.value = 0
  }
}

async function removeSet(set: WorkSet) {
  if (!detail.value || finished.value) return
  try {
    await api.del(`/api/sessions/${detail.value.id}/sets/${set.id}`)
    await refresh()
  } catch (e) {
    showToast(e instanceof Error ? e.message : '删除失败', 3000)
  }
}

async function addSet(group: SessionExercise) {
  if (!detail.value || finished.value) return
  try {
    await api.post(`/api/sessions/${detail.value.id}/sets`, { exercise_id: group.exercise_id })
    await refresh()
  } catch (e) {
    showToast(e instanceof Error ? e.message : '加组失败', 3000)
  }
}

async function onPickExercise(exercise: Exercise) {
  if (!detail.value || finished.value) return
  addingExercise.value = true
  try {
    await api.post(`/api/sessions/${detail.value.id}/exercises`, {
      exercise_id: exercise.id,
    })
    await refresh()
  } catch (e) {
    showToast(e instanceof Error ? e.message : '添加动作失败', 3000)
  } finally {
    addingExercise.value = false
  }
}

function startRest(group: SessionExercise) {
  const total = group.rest_sec || 90
  if (restTimer !== null) window.clearInterval(restTimer)
  rest.total = total
  rest.left = total
  rest.name = group.name
  rest.active = true
  restTimer = window.setInterval(() => {
    rest.left -= 1
    if (rest.left <= 0) stopRest()
  }, 1000)
}

function stopRest() {
  if (restTimer !== null) {
    window.clearInterval(restTimer)
    restTimer = null
  }
  rest.active = false
  rest.left = 0
}

function openFinish() {
  if (liveSets.value === 0) {
    showToast('至少记录一组（填了次数）才能结束', 3000)
    return
  }
  finishOpen.value = true
}

async function finish() {
  if (!detail.value || finishing.value) return
  finishing.value = true
  try {
    detail.value = await api.post<SessionDetail>(`/api/sessions/${detail.value.id}/finish`, {
      note: finishNote.value.trim(),
    })
    finishOpen.value = false
    stopRest()
    store.fetchStats().catch(() => undefined)
    showToast('训练已保存')
  } catch (e) {
    showToast(e instanceof Error ? e.message : '结束失败', 3000)
  } finally {
    finishing.value = false
  }
}

async function removeSession() {
  if (!detail.value) return
  if (!window.confirm('删除这条训练记录？删了就找不回来了。')) return
  try {
    await api.del(`/api/sessions/${detail.value.id}`)
    store.fetchStats().catch(() => undefined)
    await router.replace('/history')
  } catch (e) {
    showToast(e instanceof Error ? e.message : '删除失败', 3000)
  }
}
</script>

<template>
  <section>
    <header class="page-head">
      <div class="page-head-left">
        <button class="back" type="button" aria-label="返回" @click="router.back()">‹</button>
        <div style="min-width: 0">
          <h1 class="title" style="font-size: 1.5rem">{{ detail?.name || '训练' }}</h1>
          <p v-if="detail" class="subtitle">
            {{ fmtDate(detail.started_at.slice(0, 10)) }} {{ fmtTime(detail.started_at) }}
            · {{ finished ? `用时 ${fmtDuration(detail.duration_min)}` : '进行中' }}
          </p>
        </div>
      </div>
      <span v-if="!finished" class="session-timer">{{ fmtClock(elapsed) }}</span>
    </header>

    <p v-if="loading" class="state">加载中…</p>
    <p v-else-if="error" class="state state-error">{{ error }}</p>

    <template v-else-if="detail">
      <!-- 实时汇总 -->
      <div class="card">
        <div class="kpi-row" style="margin: 0; border-top: none">
          <div class="kpi">
            <p class="kpi-value">{{ liveSets }}</p>
            <p class="kpi-label">有效组</p>
          </div>
          <div class="kpi">
            <p class="kpi-value">{{ fmtVolume(liveVolume) }}</p>
            <p class="kpi-label">容量 kg</p>
          </div>
          <div class="kpi">
            <p class="kpi-value">{{ detail.exercises.length }}</p>
            <p class="kpi-label">动作</p>
          </div>
          <div class="kpi">
            <p class="kpi-value">{{ finished ? detail.duration_min : Math.floor(elapsed / 60) }}</p>
            <p class="kpi-label">分钟</p>
          </div>
        </div>
      </div>

      <p v-if="detail.exercises.length === 0" class="empty-mini">
        还没有动作。点下面「添加动作」，或者结束这次训练。
      </p>

      <!-- 动作卡片 -->
      <article v-for="group in detail.exercises" :key="group.exercise_id" class="card exercise-card">
        <div class="exercise-head">
          <div style="min-width: 0">
            <p class="exercise-title">{{ group.name }}</p>
            <p class="exercise-meta">
              {{ group.muscle || '未分类' }}
              <template v-if="group.equipment"> · {{ group.equipment }}</template>
              · 休息 {{ group.rest_sec }}s
            </p>
          </div>
          <span class="badge">{{ topWeight(group) }}</span>
        </div>

        <template v-if="finished">
          <div v-for="set in group.sets" :key="set.id" class="set-row">
            <span class="set-index">{{ set.set_index }}</span>
            <span class="set-text">
              <template v-if="Number(set.reps) > 0">
                {{ fmtWeight(set.weight) }} kg × {{ set.reps }} 次
              </template>
              <template v-else>未记录</template>
            </span>
            <span class="badge" :class="{ 'badge-accent': set.done }">
              {{ set.done ? '完成' : '未勾选' }}
            </span>
          </div>
        </template>

        <template v-else>
          <div v-for="set in group.sets" :key="set.id" class="set-row">
            <span class="set-index">{{ set.set_index }}</span>
            <label class="set-field">
              <input
                v-model.number="set.weight"
                type="number"
                min="0"
                max="1000"
                step="0.5"
                inputmode="decimal"
                aria-label="重量"
                @change="saveField(set, 'weight')"
              />
              <span class="set-unit">kg</span>
            </label>
            <label class="set-field">
              <input
                v-model.number="set.reps"
                type="number"
                min="0"
                max="200"
                inputmode="numeric"
                aria-label="次数"
                @change="saveField(set, 'reps')"
              />
              <span class="set-unit">次</span>
            </label>
            <button
              class="set-check"
              :class="{ 'is-done': set.done }"
              type="button"
              :aria-label="set.done ? '取消完成' : '完成这一组'"
              @click="toggleDone(group, set)"
            >
              <svg viewBox="0 0 24 24"><path d="M5 12.5 10 17l9-10" /></svg>
            </button>
            <button class="set-del" type="button" aria-label="删除这一组" @click="removeSet(set)">
              ×
            </button>
          </div>

          <div class="add-row">
            <button class="btn" type="button" @click="addSet(group)">+ 加一组</button>
          </div>
        </template>
      </article>

      <p v-if="detail.note" class="settings-note" style="margin-top: 14px">
        备注：{{ detail.note }}
      </p>

      <div v-if="finished" class="danger-zone">
        <button class="btn btn-danger-text btn-block" type="button" @click="removeSession">
          删除这条记录
        </button>
      </div>
    </template>

    <!-- 休息倒计时 -->
    <div v-if="rest.active" class="rest-bar" role="status" aria-live="polite">
      <span class="rest-icon">
        <svg viewBox="0 0 24 24"><circle cx="12" cy="13" r="8" /><path d="M12 9v4l3 2M9 2h6" /></svg>
      </span>
      <div class="rest-body">
        <p class="rest-title">{{ rest.name }} · 组间休息</p>
        <p class="rest-time">{{ fmtClock(rest.left) }}</p>
        <div class="rest-progress">
          <span :style="{ width: `${rest.total ? (rest.left / rest.total) * 100 : 0}%` }" />
        </div>
      </div>
      <button class="btn btn-sm" type="button" @click="stopRest">跳过</button>
    </div>

    <!-- 底部操作条 -->
    <div v-if="detail && !finished" class="form-bar">
      <button class="btn" type="button" :disabled="addingExercise" @click="pickerOpen = true">
        添加动作
      </button>
      <button class="btn btn-primary" type="button" @click="openFinish">结束训练</button>
    </div>

    <ExercisePicker :open="pickerOpen" @close="pickerOpen = false" @select="onPickExercise" />

    <AppSheet :open="finishOpen" title="结束训练" @close="finishOpen = false">
      <p class="panel-desc" style="margin: 0 0 12px">
        {{ liveSets }} 组 · {{ fmtVolume(liveVolume) }} kg 容量 · 用时
        {{ Math.floor(elapsed / 60) }} 分钟
      </p>
      <div class="form-group">
        <div class="field">
          <label class="field-label">备注（可选）</label>
          <input v-model="finishNote" maxlength="500" placeholder="今天状态、动作调整、下次注意什么" />
        </div>
      </div>
      <button class="btn btn-primary btn-block" type="button" :disabled="finishing" @click="finish">
        {{ finishing ? '保存中…' : '保存并结束' }}
      </button>
    </AppSheet>

    <div v-if="toast" class="toast" :class="{ 'toast-error': toast.includes('失败') }" role="status">
      {{ toast }}
    </div>
  </section>
</template>

<style scoped>
.set-text {
  flex: 1;
  min-width: 0;
  font-size: 0.9375rem;
  font-variant-numeric: tabular-nums;
}
</style>
