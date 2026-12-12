<!--
  训练日历（wger 的 calendar view）。

  一个月份格子 + 一条本周计划条：
  - 格子里的实心点 = 那天练过（点开看当天每一场训练）
  - 空心点 = 计划排在那天但还没练（训练日的 weekday 字段）
  - 数字 = 当天的容量 kg，太多数字会糊，只写千位以上用 t
  日期口径一律本地时区，和后端 today_str() 一致。
-->
<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '@/api/client'
import type { CalendarDay, CalendarResult } from '@/types'
import { fmtDuration, fmtVolume, todayISO } from '@/utils/format'

const router = useRouter()

const loading = ref(true)
const error = ref('')
const month = ref<CalendarResult | null>(null)
const week = ref<CalendarResult | null>(null)
const selected = ref(todayISO())
const starting = ref(0)

const DOW = ['一', '二', '三', '四', '五', '六', '日']

function firstOfMonth(iso: string): string {
  return `${iso.slice(0, 7)}-01`
}

function nextMonth(iso: string): string {
  const [y, m] = iso.split('-').map(Number)
  const next = new Date(y, m, 1)
  return `${next.getFullYear()}-${`${next.getMonth() + 1}`.padStart(2, '0')}-01`
}

/** 本周一（ISO 周），和后端 week_start 同一口径 */
function mondayOf(iso: string): string {
  const d = new Date(`${iso}T00:00:00`)
  const offset = (d.getDay() + 6) % 7
  d.setDate(d.getDate() - offset)
  return `${d.getFullYear()}-${`${d.getMonth() + 1}`.padStart(2, '0')}-${`${d.getDate()}`.padStart(2, '0')}`
}

function addDays(iso: string, days: number): string {
  const d = new Date(`${iso}T00:00:00`)
  d.setDate(d.getDate() + days)
  return `${d.getFullYear()}-${`${d.getMonth() + 1}`.padStart(2, '0')}-${`${d.getDate()}`.padStart(2, '0')}`
}

const monthStart = computed(() => firstOfMonth(month.value?.start || selected.value))
const monthLabel = computed(() => {
  const [y, m] = monthStart.value.split('-')
  return `${y} 年 ${Number(m)} 月`
})

/** 月历前面要空几格（周一开头） */
const leading = computed(() => {
  if (!month.value) return 0
  const first = month.value.days[0]
  return first ? first.weekday - 1 : 0
})

const selectedDay = computed<CalendarDay | null>(
  () => month.value?.days.find((d) => d.day === selected.value) ?? null,
)

const weekDays = computed(() => week.value?.days ?? [])

onMounted(load)

watch(monthStart, load)

async function load() {
  loading.value = true
  error.value = ''
  const start = monthStart.value
  const end = nextMonth(start)
  const weekStart = mondayOf(todayISO())
  try {
    const [monthData, weekData] = await Promise.all([
      api.get<CalendarResult>(`/api/calendar?start=${start}&end=${end}`),
      api.get<CalendarResult>(`/api/calendar?start=${weekStart}&end=${addDays(weekStart, 7)}`),
    ])
    month.value = monthData
    week.value = weekData
    // 换月后选中的日期可能不在这个月了，落到 1 号
    if (!monthData.days.some((d) => d.day === selected.value)) {
      selected.value = monthData.days[0]?.day || start
    }
  } catch (e) {
    error.value = e instanceof Error ? e.message : '日历加载失败'
  } finally {
    loading.value = false
  }
}

function shiftMonth(delta: number) {
  const [y, m] = monthStart.value.split('-').map(Number)
  const d = new Date(y, m - 1 + delta, 1)
  selected.value = `${d.getFullYear()}-${`${d.getMonth() + 1}`.padStart(2, '0')}-01`
}

function goToday() {
  selected.value = todayISO()
  month.value = null
  void load()
}

async function startDay(dayId: number) {
  if (starting.value) return
  starting.value = dayId
  try {
    const res = await api.post<{ session: { id: number } }>('/api/sessions', { day_id: dayId })
    await router.push(`/session/${res.session.id}`)
  } catch (e) {
    error.value = e instanceof Error ? e.message : '开始训练失败'
  } finally {
    starting.value = 0
  }
}

/** 格子里的标记：练过打实心、只有计划打空心、进行中也算练着 */
function cellState(cell: CalendarDay): 'done' | 'planned' | 'active' | 'empty' {
  if (cell.sessions.some((s) => s.finished)) return 'done'
  if (cell.sessions.length) return 'active'
  if (cell.planned.length) return 'planned'
  return 'empty'
}
</script>

<template>
  <section>
    <header class="page-head">
      <div class="page-head-left">
        <button class="back" type="button" aria-label="返回" @click="router.back()">‹</button>
        <div>
          <h1 class="title">训练日历</h1>
          <p class="subtitle">
            <template v-if="month">
              本月 {{ month.totals.training_days }} 天训练 · {{ fmtVolume(month.totals.volume) }} kg
              <template v-if="month.totals.avg_rpe"> · 平均 RPE {{ month.totals.avg_rpe }}</template>
            </template>
            <template v-else>按日期看练了什么、哪天该练</template>
          </p>
        </div>
      </div>
      <button class="head-link" type="button" @click="goToday">今天</button>
    </header>

    <p v-if="loading && !month" class="state">加载中…</p>
    <p v-else-if="error" class="state state-error">{{ error }}</p>

    <template v-else-if="month">
      <!-- 本周计划：一周七天，看得到哪天该练、哪天练过 -->
      <div class="week-strip">
        <button
          v-for="cell in weekDays"
          :key="cell.day"
          class="week-pill"
          type="button"
          :class="{
            'is-today': cell.day === month.today,
            'is-done': cellState(cell) === 'done',
            'is-planned': cellState(cell) === 'planned',
            'is-selected': cell.day === selected,
          }"
          @click="selected = cell.day"
        >
          <span class="week-dow">{{ DOW[cell.weekday - 1] }}</span>
          <span class="week-num">{{ Number(cell.day.slice(8)) }}</span>
          <span class="week-mark">{{ cellState(cell) === 'done' ? '练' : cellState(cell) === 'planned' ? '待练' : '' }}</span>
        </button>
      </div>

      <!-- 月历 -->
      <div class="card cal-card">
        <div class="cal-head">
          <span>{{ monthLabel }}</span>
          <span class="cal-nav">
            <button type="button" aria-label="上个月" @click="shiftMonth(-1)">‹</button>
            <button type="button" aria-label="下个月" @click="shiftMonth(1)">›</button>
          </span>
        </div>

        <div class="cal-dow">
          <span v-for="d in DOW" :key="d">{{ d }}</span>
        </div>

        <div class="cal-grid">
          <span v-for="n in leading" :key="`pad-${n}`" class="cal-blank" />
          <button
            v-for="cell in month.days"
            :key="cell.day"
            class="cal-cell"
            type="button"
            :class="{
              'is-today': cell.day === month.today,
              'is-selected': cell.day === selected,
              'is-future': cell.day > month.today,
            }"
            @click="selected = cell.day"
          >
            <span class="cal-date">{{ Number(cell.day.slice(8)) }}</span>
            <span class="cal-marks">
              <span v-if="cell.sessions.length" class="dot dot-done" />
              <span v-else-if="cell.planned.length" class="dot dot-plan" />
              <span v-if="cell.photos" class="dot dot-photo" />
            </span>
            <span v-if="cell.sessions.length" class="cal-vol">
              {{ fmtVolume(cell.sessions.reduce((sum, s) => sum + s.volume, 0)) }}
            </span>
          </button>
        </div>

        <p class="cal-legend">
          <span><i class="dot dot-done" /> 练过</span>
          <span><i class="dot dot-plan" /> 计划</span>
          <span><i class="dot dot-photo" /> 有照片</span>
        </p>
      </div>

      <!-- 选中那天的详情 -->
      <div class="list-caption">
        <span>{{ selected }}</span>
        <span v-if="selectedDay">{{ selectedDay.sessions.length }} 场训练</span>
      </div>

      <template v-if="selectedDay">
        <div v-if="selectedDay.planned.length" class="plan-hint">
          <p class="plan-hint-title">计划该练</p>
          <div class="plan-hint-list">
            <button
              v-for="plan in selectedDay.planned"
              :key="plan.day_id"
              class="plan-chip"
              type="button"
              :disabled="starting !== 0"
              @click="startDay(plan.day_id)"
            >
              <span class="plan-chip-main">{{ plan.day_name }}</span>
              <span class="plan-chip-meta">{{ plan.routine_name }} · {{ plan.exercise_count }} 个动作</span>
              <span class="badge badge-accent">{{ starting === plan.day_id ? '…' : '开练' }}</span>
            </button>
          </div>
        </div>

        <ul v-if="selectedDay.sessions.length" class="item-list">
          <li v-for="session in selectedDay.sessions" :key="session.id">
            <RouterLink :to="`/session/${session.id}`" class="card item">
              <div class="item-main">
                <p class="item-name">
                  {{ session.name }}
                  <span v-if="!session.finished" class="badge badge-accent" style="margin-left: 6px">进行中</span>
                  <span v-else-if="session.rpe" class="badge" style="margin-left: 6px">RPE {{ session.rpe }}</span>
                </p>
                <p class="item-meta">
                  <span>{{ session.set_count }} 组</span>
                  <span>{{ fmtVolume(session.volume) }} kg</span>
                  <template v-if="session.finished">
                    <span>{{ fmtDuration(session.duration_min) }}</span>
                  </template>
                </p>
              </div>
              <span class="chev" aria-hidden="true" />
            </RouterLink>
          </li>
        </ul>

        <p v-else class="empty-mini">
          这天没有训练记录。
          <template v-if="!selectedDay.planned.length">也没有排计划，想练就来一次自由训练。</template>
        </p>

        <RouterLink v-if="selectedDay.photos" class="list-link" to="/photos">
          <span class="list-label">这天的进度照片</span>
          <span class="list-value">{{ selectedDay.photos }} 张</span>
        </RouterLink>
      </template>

      <p v-if="error" class="state state-error">{{ error }}</p>
    </template>
  </section>
</template>

<style scoped>
.week-strip {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 6px;
  margin-bottom: 14px;
}

.week-pill {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  padding: 8px 0 6px;
  border: none;
  border-radius: 14px;
  background: var(--surface);
  color: var(--text-2);
  font: inherit;
  font-size: 0.75rem;
  cursor: pointer;
  box-shadow: var(--shadow-card);
}

.week-pill.is-selected {
  box-shadow: inset 0 0 0 1.5px var(--accent);
}

.week-pill.is-today .week-num {
  color: var(--accent);
  font-weight: 700;
}

.week-pill.is-done {
  background: var(--accent-soft);
  color: var(--accent-deep, var(--accent));
}

.week-pill.is-planned:not(.is-done) {
  color: var(--text-2);
}

.week-dow {
  font-size: 0.6875rem;
  opacity: 0.75;
}

.week-num {
  font-size: 1rem;
  font-weight: 650;
  color: var(--text);
  font-variant-numeric: tabular-nums;
}

.week-mark {
  font-size: 0.625rem;
  min-height: 0.75rem;
  opacity: 0.8;
}

.cal-card {
  padding: 14px 12px 10px;
}

.cal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 0.9375rem;
  font-weight: 650;
  padding: 0 4px 8px;
}

.cal-nav {
  display: flex;
  gap: 2px;
}

.cal-nav button {
  width: 30px;
  height: 30px;
  border: none;
  border-radius: 9px;
  background: var(--fill);
  color: var(--text-2);
  font-size: 1rem;
  line-height: 1;
  cursor: pointer;
}

.cal-dow {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  padding: 0 0 4px;
  color: var(--text-3);
  font-size: 0.6875rem;
  text-align: center;
}

.cal-grid {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 2px;
}

.cal-blank {
  min-height: 46px;
}

.cal-cell {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 1px;
  /* 今天那格是「数字圆 + 标记点 + 容量」三层，46px 会顶到边，留出呼吸 */
  min-height: 50px;
  padding: 5px 0 4px;
  border: none;
  border-radius: 10px;
  background: none;
  color: var(--text);
  font: inherit;
  cursor: pointer;
}

.cal-cell.is-selected {
  background: var(--fill);
}

.cal-cell.is-today .cal-date {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: var(--accent);
  color: var(--accent-contrast);
  font-weight: 700;
}

.cal-cell.is-future {
  color: var(--text-3);
}

.cal-date {
  font-size: 0.8125rem;
  font-variant-numeric: tabular-nums;
}

.cal-marks {
  display: flex;
  gap: 2px;
  min-height: 6px;
  /* 今天的日期是 20px 实心圆，点紧贴着圆底边看着像数字的一部分 */
  margin-top: 1px;
}

.cal-vol {
  font-size: 0.5625rem;
  color: var(--text-3);
  font-variant-numeric: tabular-nums;
}

.dot {
  display: inline-block;
  width: 5px;
  height: 5px;
  border-radius: 50%;
}

.dot-done {
  background: var(--accent);
}

.dot-plan {
  box-shadow: inset 0 0 0 1.2px var(--accent);
}

.dot-photo {
  background: var(--green);
}

.cal-legend {
  display: flex;
  gap: 14px;
  margin: 8px 4px 0;
  color: var(--text-3);
  font-size: 0.6875rem;
}

.cal-legend i {
  margin-right: 4px;
  vertical-align: 1px;
}

.plan-hint {
  margin-bottom: 12px;
}

.plan-hint-title {
  margin: 0 0 6px;
  color: var(--text-2);
  font-size: 0.8125rem;
}

.plan-hint-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.plan-chip {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 14px;
  border: none;
  border-radius: var(--radius);
  background: var(--accent-soft);
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.plan-chip-main {
  font-weight: 600;
}

.plan-chip-meta {
  flex: 1;
  min-width: 0;
  color: var(--text-2);
  font-size: 0.75rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
