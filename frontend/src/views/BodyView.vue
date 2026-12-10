<!--
  身体数据页：体重 / 体脂 / 围度。
  一天一条（后端按 day UPSERT），所以同一天改两次是覆盖，不会堆出重复点。
  折线图只画体重，其余指标在列表里看数值。
-->
<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'

import { api } from '@/api/client'
import type { BodyMetric } from '@/types'
import { fmtDate, fmtWeight, todayISO } from '@/utils/format'

const metrics = ref<BodyMetric[]>([])
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const toast = ref('')
let toastTimer: number | null = null

const form = reactive({
  day: todayISO(),
  weight: '',
  body_fat: '',
  waist: '',
  chest: '',
  arm: '',
  thigh: '',
  note: '',
})

const latest = computed(() => {
  const list = metrics.value.filter((m) => m.weight > 0)
  return list.length ? list[list.length - 1] : null
})

const change = computed(() => {
  const list = metrics.value.filter((m) => m.weight > 0)
  if (list.length < 2) return null
  return Math.round((list[list.length - 1].weight - list[list.length - 2].weight) * 10) / 10
})

/** 折线图几何：viewBox 固定 300×140，坐标在 computed 里算好，模板只负责画 */
const chart = computed(() => {
  const points = metrics.value.filter((m) => m.weight > 0).slice(-30)
  if (!points.length) return null

  const W = 300
  const H = 140
  const padX = 10
  const padTop = 12
  const padBottom = 24

  const values = points.map((p) => p.weight)
  let min = Math.min(...values)
  let max = Math.max(...values)
  if (max - min < 2) {
    min -= 1
    max += 1
  }
  const xAt = (index: number) =>
    points.length === 1 ? W / 2 : padX + (index * (W - padX * 2)) / (points.length - 1)
  const yAt = (value: number) => padTop + (1 - (value - min) / (max - min)) * (H - padTop - padBottom)

  const coords = points.map((point, index) => ({
    x: Number(xAt(index).toFixed(1)),
    y: Number(yAt(point.weight).toFixed(1)),
    day: point.day,
    value: point.weight,
  }))
  // 只有一个点时画不出折线和面积：polyline 单点不可见，三角形面积还会糊住底部。
  // 这时改成「一条水平虚线 + 大圆点 + 数值」，比一根看不见的线更像图表。
  const single = coords.length === 1
  const line = coords.map((c) => `${c.x},${c.y}`).join(' ')
  const area = single
    ? ''
    : `M${coords[0].x},${H - padBottom} ` +
      coords.map((c) => `L${c.x},${c.y}`).join(' ') +
      ` L${coords[coords.length - 1].x},${H - padBottom} Z`

  return {
    coords,
    single,
    line,
    area,
    padX,
    min: Math.round(min * 10) / 10,
    max: Math.round(max * 10) / 10,
    firstDay: coords[0].day,
    lastDay: coords[coords.length - 1].day,
    bottom: H - padBottom,
    width: W,
    height: H,
  }
})

const reversed = computed(() => [...metrics.value].reverse())

onMounted(load)

async function load() {
  loading.value = true
  error.value = ''
  try {
    const data = await api.get<{ metrics: BodyMetric[] }>('/api/body')
    metrics.value = data.metrics
    // 最新一条回填到表单，方便在昨天的数字上改
    const last = data.metrics[data.metrics.length - 1]
    if (last) {
      form.day = todayISO()
      form.weight = last.weight ? String(last.weight) : ''
      form.body_fat = last.body_fat ? String(last.body_fat) : ''
      form.waist = last.waist ? String(last.waist) : ''
      form.chest = last.chest ? String(last.chest) : ''
      form.arm = last.arm ? String(last.arm) : ''
      form.thigh = last.thigh ? String(last.thigh) : ''
    }
  } catch (e) {
    error.value = e instanceof Error ? e.message : '身体数据加载失败'
  } finally {
    loading.value = false
  }
}

function showToast(text: string) {
  toast.value = text
  if (toastTimer !== null) window.clearTimeout(toastTimer)
  toastTimer = window.setTimeout(() => {
    toast.value = ''
    toastTimer = null
  }, 2400)
}

async function save() {
  if (saving.value) return
  saving.value = true
  error.value = ''
  try {
    await api.post('/api/body', {
      day: form.day,
      weight: form.weight,
      body_fat: form.body_fat,
      waist: form.waist,
      chest: form.chest,
      arm: form.arm,
      thigh: form.thigh,
      note: form.note,
    })
    await load()
    showToast('已记录')
  } catch (e) {
    error.value = e instanceof Error ? e.message : '保存失败'
  } finally {
    saving.value = false
  }
}

async function remove(metric: BodyMetric) {
  if (!window.confirm(`删除 ${fmtDate(metric.day)} 的身体数据？`)) return
  try {
    await api.del(`/api/body/${metric.id}`)
    await load()
  } catch (e) {
    showToast(e instanceof Error ? e.message : '删除失败')
  }
}

function girths(metric: BodyMetric): string {
  const parts: string[] = []
  if (metric.body_fat) parts.push(`体脂 ${metric.body_fat}%`)
  if (metric.waist) parts.push(`腰 ${fmtWeight(metric.waist)}`)
  if (metric.chest) parts.push(`胸 ${fmtWeight(metric.chest)}`)
  if (metric.arm) parts.push(`臂 ${fmtWeight(metric.arm)}`)
  if (metric.thigh) parts.push(`腿 ${fmtWeight(metric.thigh)}`)
  return parts.join(' · ')
}
</script>

<template>
  <section>
    <header class="page-head">
      <div class="page-head-left">
        <button class="back" type="button" aria-label="返回" @click="$router.back()">‹</button>
        <div>
          <h1 class="title">身体数据</h1>
          <p class="subtitle">
            <template v-if="latest">
              最近 {{ fmtWeight(latest.weight) }} kg
              <template v-if="change !== null"> · 较上次 {{ change > 0 ? '+' : '' }}{{ change }} kg</template>
            </template>
            <template v-else>记录体重和围度，看长期趋势</template>
          </p>
        </div>
      </div>
    </header>

    <p v-if="loading" class="state">加载中…</p>

    <template v-else>
      <!-- 体重趋势 -->
      <div class="card">
        <div class="card-head">
          <p class="card-title">体重趋势</p>
          <span class="card-note">{{ chart ? `最近 ${chart.coords.length} 次` : '暂无数据' }}</span>
        </div>

        <svg
          v-if="chart"
          class="line-chart"
          :viewBox="`0 0 ${chart.width} ${chart.height}`"
          preserveAspectRatio="none"
          role="img"
          aria-label="体重趋势折线图"
        >
          <line class="line-grid" x1="0" :y1="chart.bottom" :x2="chart.width" :y2="chart.bottom" />
          <template v-if="chart.single">
            <line
              class="line-dash"
              :x1="chart.padX"
              :y1="chart.coords[0].y"
              :x2="chart.width - chart.padX"
              :y2="chart.coords[0].y"
            />
            <circle class="line-dot" :cx="chart.coords[0].x" :cy="chart.coords[0].y" r="4.5" />
            <text
              class="line-label"
              :x="chart.coords[0].x"
              :y="chart.coords[0].y - 11"
              text-anchor="middle"
            >
              {{ chart.coords[0].value }} kg
            </text>
          </template>
          <template v-else>
            <path class="line-area" :d="chart.area" />
            <polyline class="line-path" :points="chart.line" />
            <circle
              v-for="(point, index) in chart.coords"
              :key="index"
              class="line-dot"
              :cx="point.x"
              :cy="point.y"
              r="2.6"
            />
          </template>
          <text class="line-label" x="2" :y="chart.height - 8">{{ chart.firstDay.slice(5) }}</text>
          <text class="line-label" :x="chart.width - 2" :y="chart.height - 8" text-anchor="end">
            {{ chart.lastDay.slice(5) }}
          </text>
          <text class="line-label" :x="chart.width - 2" y="12" text-anchor="end">
            {{ chart.max }} kg
          </text>
        </svg>
        <div v-else class="empty-mini">记一次体重，这里就会出现趋势。</div>
      </div>

      <!-- 录入 -->
      <div class="list-caption"><span>记录一次</span></div>
      <div class="form-group">
        <div class="field">
          <label class="field-label">日期</label>
          <input v-model="form.day" type="date" />
        </div>
        <div class="field-row">
          <div class="field field-grow">
            <label class="field-label">体重 kg</label>
            <input v-model="form.weight" type="number" min="0" max="500" step="0.1" inputmode="decimal" placeholder="72.5" />
          </div>
          <div class="field field-grow">
            <label class="field-label">体脂 %</label>
            <input v-model="form.body_fat" type="number" min="0" max="70" step="0.1" inputmode="decimal" placeholder="18.2" />
          </div>
        </div>
        <div class="metric-grid">
          <div class="field">
            <label class="field-label">腰围 cm</label>
            <input v-model="form.waist" type="number" min="0" max="300" step="0.5" inputmode="decimal" placeholder="82" />
          </div>
          <div class="field">
            <label class="field-label">胸围 cm</label>
            <input v-model="form.chest" type="number" min="0" max="300" step="0.5" inputmode="decimal" placeholder="104" />
          </div>
          <div class="field">
            <label class="field-label">臂围 cm</label>
            <input v-model="form.arm" type="number" min="0" max="300" step="0.5" inputmode="decimal" placeholder="37" />
          </div>
          <div class="field">
            <label class="field-label">腿围 cm</label>
            <input v-model="form.thigh" type="number" min="0" max="300" step="0.5" inputmode="decimal" placeholder="58" />
          </div>
        </div>
        <div class="field">
          <label class="field-label">备注</label>
          <input v-model="form.note" maxlength="500" placeholder="早上空腹 / 训练后" />
        </div>
      </div>

      <button class="btn btn-primary btn-block" type="button" :disabled="saving" @click="save">
        {{ saving ? '保存中…' : '保存' }}
      </button>
      <p v-if="error" class="state state-error">{{ error }}</p>

      <!-- 历史 -->
      <template v-if="reversed.length">
        <div class="list-caption">
          <span>历史</span>
          <span>{{ reversed.length }} 条</span>
        </div>
        <ul class="item-list">
          <li v-for="metric in reversed" :key="metric.id">
            <div class="card item">
              <div class="item-main">
                <p class="item-name">{{ fmtDate(metric.day) }}</p>
                <p class="item-meta">
                  <span v-if="metric.weight">{{ fmtWeight(metric.weight) }} kg</span>
                  <span v-if="girths(metric)">{{ girths(metric) }}</span>
                  <span v-if="metric.note">{{ metric.note }}</span>
                </p>
              </div>
              <button class="btn btn-danger-text btn-sm" type="button" @click="remove(metric)">
                删除
              </button>
            </div>
          </li>
        </ul>
      </template>
    </template>

    <div v-if="toast" class="toast" role="status">{{ toast }}</div>
  </section>
</template>
