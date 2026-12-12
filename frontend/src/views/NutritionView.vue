<!--
  饮食记录（wger 的 nutrition plan 轻量版）。

  wger 走的是「200 万食物库 + 配方」，家里用不上：常吃的就那十几样。
  这里的做法是「条目 + 常用食物」：
  - 一条 = 一次吃的东西（名字 + 热量 + 蛋白/碳水/脂肪），当天合计是求和
  - 常吃的存成「常用食物」，下次点一下就是一条，顺带把数字带进当天
  - 目标值（热量 / 蛋白质）来自加载项配置，不在页面上改，避免和 HA 选项两处打架
-->
<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '@/api/client'
import type { FoodPreset, NutritionDay, NutritionReport } from '@/types'
import { fmtDate, todayISO } from '@/utils/format'

const router = useRouter()

const TREND_DAYS = 14

const day = ref(todayISO())
const data = ref<NutritionDay | null>(null)
const report = ref<NutritionReport | null>(null)
const loading = ref(true)
const error = ref('')
const toast = ref('')
const saving = ref(false)
let toastTimer: number | null = null

const form = reactive({
  name: '',
  kcal: '',
  protein: '',
  carb: '',
  fat: '',
})

const totals = computed(() => data.value?.totals ?? { kcal: 0, protein: 0, carb: 0, fat: 0 })
const goals = computed(() => data.value?.goals ?? { kcal: 2200, protein: 140 })

const kcalPercent = computed(() =>
  Math.min(100, Math.round((totals.value.kcal / Math.max(1, goals.value.kcal)) * 100)),
)
const proteinPercent = computed(() =>
  Math.min(100, Math.round((totals.value.protein / Math.max(1, goals.value.protein)) * 100)),
)
const kcalLeft = computed(() => goals.value.kcal - totals.value.kcal)

/** 趋势图：近 14 天，按最大热量归一；没记的那天柱子留 3px，看得出断档 */
const trend = computed(() => report.value?.series ?? [])
const maxKcal = computed(() => Math.max(1, ...trend.value.map((p) => p.kcal)))

function barHeight(value: number): string {
  if (value <= 0) return '3px'
  return `${Math.max(4, Math.round((value / maxKcal.value) * 100))}%`
}

onMounted(load)
watch(day, load)

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [dayData, reportData] = await Promise.all([
      api.get<NutritionDay>(`/api/nutrition?day=${day.value}`),
      api.get<NutritionReport>(`/api/nutrition/report?days=${TREND_DAYS}`),
    ])
    data.value = dayData
    report.value = reportData
  } catch (e) {
    error.value = e instanceof Error ? e.message : '饮食数据加载失败'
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

function shiftDay(delta: number) {
  const d = new Date(`${day.value}T00:00:00`)
  d.setDate(d.getDate() + delta)
  day.value = `${d.getFullYear()}-${`${d.getMonth() + 1}`.padStart(2, '0')}-${`${d.getDate()}`.padStart(2, '0')}`
}

async function addEntry() {
  if (saving.value) return
  const hasNumber =
    Number(form.kcal) > 0 || Number(form.protein) > 0 || Number(form.carb) > 0 || Number(form.fat) > 0
  if (!hasNumber) {
    error.value = '热量和三大营养素至少填一项'
    return
  }
  saving.value = true
  error.value = ''
  try {
    data.value = await api.post<NutritionDay>('/api/nutrition/entries', {
      day: day.value,
      name: form.name.trim(),
      kcal: form.kcal,
      protein: form.protein,
      carb: form.carb,
      fat: form.fat,
    })
    form.name = ''
    form.kcal = ''
    form.protein = ''
    form.carb = ''
    form.fat = ''
    await refreshReport()
    showToast('已记录')
  } catch (e) {
    error.value = e instanceof Error ? e.message : '保存失败'
  } finally {
    saving.value = false
  }
}

async function removeEntry(id: number) {
  try {
    data.value = await api.del<NutritionDay>(`/api/nutrition/entries/${id}`)
    await refreshReport()
  } catch (e) {
    showToast(e instanceof Error ? e.message : '删除失败')
  }
}

/** 点常用食物 = 往当天加一条同样的记录 */
async function applyPreset(preset: FoodPreset) {
  if (saving.value) return
  saving.value = true
  try {
    data.value = await api.post<NutritionDay>('/api/nutrition/entries', {
      day: day.value,
      name: preset.name,
      kcal: preset.kcal,
      protein: preset.protein,
      carb: preset.carb,
      fat: preset.fat,
    })
    await refreshReport()
    showToast(`加了「${preset.name}」`)
  } catch (e) {
    showToast(e instanceof Error ? e.message : '添加失败')
  } finally {
    saving.value = false
  }
}

/** 把当前填的数字存成常用食物，下次一点就有 */
async function savePreset() {
  const name = form.name.trim()
  if (!name) {
    error.value = '先填个名字（比如 鸡胸 200g），再存成常用'
    return
  }
  try {
    const res = await api.post<{ presets: FoodPreset[] }>('/api/nutrition/presets', {
      name,
      kcal: form.kcal,
      protein: form.protein,
      carb: form.carb,
      fat: form.fat,
    })
    if (data.value) data.value.presets = res.presets
    showToast('已存为常用')
  } catch (e) {
    showToast(e instanceof Error ? e.message : '保存失败')
  }
}

async function removePreset(preset: FoodPreset) {
  if (!window.confirm(`删除常用「${preset.name}」？已记的条目不受影响。`)) return
  try {
    const res = await api.del<{ presets: FoodPreset[] }>(`/api/nutrition/presets/${preset.id}`)
    if (data.value) data.value.presets = res.presets
  } catch (e) {
    showToast(e instanceof Error ? e.message : '删除失败')
  }
}

async function refreshReport() {
  report.value = await api.get<NutritionReport>(`/api/nutrition/report?days=${TREND_DAYS}`)
}
</script>

<template>
  <section>
    <header class="page-head">
      <div class="page-head-left">
        <button class="back" type="button" aria-label="返回" @click="router.back()">‹</button>
        <div>
          <h1 class="title">饮食记录</h1>
          <p class="subtitle">
            目标 {{ goals.kcal }} kcal · 蛋白 {{ goals.protein }} g
          </p>
        </div>
      </div>
    </header>

    <!-- 日期切换 -->
    <div class="day-switch">
      <button type="button" aria-label="前一天" @click="shiftDay(-1)">‹</button>
      <input v-model="day" type="date" aria-label="日期" />
      <button type="button" aria-label="后一天" @click="shiftDay(1)">›</button>
      <button v-if="day !== todayISO()" class="btn btn-sm" type="button" @click="day = todayISO()">
        今天
      </button>
    </div>

    <p v-if="loading && !data" class="state">加载中…</p>
    <p v-else-if="error" class="state state-error">{{ error }}</p>

    <template v-else-if="data">
      <!-- 当天合计 -->
      <div class="card kcal-card">
        <div class="kcal-head">
          <p class="kcal-value">{{ totals.kcal }}<span class="kcal-unit">kcal</span></p>
          <p class="kcal-goal">目标 {{ goals.kcal }}</p>
        </div>
        <div class="week-progress"><span :style="{ width: `${kcalPercent}%` }" /></div>
        <p class="kcal-note">
          <template v-if="kcalLeft >= 0">还可以吃 {{ kcalLeft }} kcal</template>
          <template v-else>超出 {{ -kcalLeft }} kcal</template>
          · {{ fmtDate(day) }}
        </p>

        <div class="macro-row">
          <div class="macro">
            <p class="macro-value">{{ totals.protein }}<small>g</small></p>
            <p class="macro-label">蛋白质</p>
            <div class="week-progress"><span :style="{ width: `${proteinPercent}%` }" /></div>
            <p class="macro-goal">目标 {{ goals.protein }} g</p>
          </div>
          <div class="macro">
            <p class="macro-value">{{ totals.carb }}<small>g</small></p>
            <p class="macro-label">碳水</p>
          </div>
          <div class="macro">
            <p class="macro-value">{{ totals.fat }}<small>g</small></p>
            <p class="macro-label">脂肪</p>
          </div>
        </div>
      </div>

      <!-- 常用食物 -->
      <template v-if="data.presets.length">
        <div class="list-caption">
          <span>常用食物</span>
          <span class="caption-count">点一下加一条</span>
        </div>
        <div class="preset-row">
          <span v-for="preset in data.presets" :key="preset.id" class="preset-chip">
            <button class="preset-main" type="button" :disabled="saving" @click="applyPreset(preset)">
              {{ preset.name }}
              <small>{{ preset.kcal }} kcal</small>
            </button>
            <button
              class="preset-del"
              type="button"
              :aria-label="`删除常用 ${preset.name}`"
              @click="removePreset(preset)"
            >
              ×
            </button>
          </span>
        </div>
      </template>

      <!-- 当天条目 -->
      <div class="list-caption">
        <span>{{ fmtDate(day) }} 吃了什么</span>
        <span class="caption-count">{{ data.entries.length }} 条</span>
      </div>

      <ul v-if="data.entries.length" class="item-list">
        <li v-for="entry in data.entries" :key="entry.id">
          <div class="card item">
            <div class="item-main">
              <p class="item-name">{{ entry.name || '未命名' }}</p>
              <p class="item-meta">
                <span>{{ entry.kcal }} kcal</span>
                <span>蛋白 {{ entry.protein }}g</span>
                <span>碳水 {{ entry.carb }}g</span>
                <span>脂肪 {{ entry.fat }}g</span>
              </p>
            </div>
            <button class="btn btn-danger-text btn-sm" type="button" @click="removeEntry(entry.id)">
              删除
            </button>
          </div>
        </li>
      </ul>
      <div v-else class="empty-mini">这天还没记东西。</div>

      <!-- 新增 -->
      <div class="list-caption"><span>记一条</span></div>
      <div class="form-group">
        <div class="field">
          <label class="field-label">吃了什么</label>
          <input v-model="form.name" maxlength="60" placeholder="鸡胸 200g / 米饭一碗" />
        </div>
        <div class="field-row">
          <div class="field field-grow">
            <label class="field-label">热量 kcal</label>
            <input v-model="form.kcal" type="number" min="0" max="10000" inputmode="numeric" placeholder="330" />
          </div>
          <div class="field field-grow">
            <label class="field-label">蛋白质 g</label>
            <input v-model="form.protein" type="number" min="0" max="1000" step="0.1" inputmode="decimal" placeholder="62" />
          </div>
        </div>
        <div class="field-row">
          <div class="field field-grow">
            <label class="field-label">碳水 g</label>
            <input v-model="form.carb" type="number" min="0" max="1000" step="0.1" inputmode="decimal" placeholder="0" />
          </div>
          <div class="field field-grow">
            <label class="field-label">脂肪 g</label>
            <input v-model="form.fat" type="number" min="0" max="1000" step="0.1" inputmode="decimal" placeholder="7" />
          </div>
        </div>
      </div>
      <div class="actions">
        <button class="btn" type="button" @click="savePreset">存为常用</button>
        <button class="btn btn-primary" type="button" :disabled="saving" @click="addEntry">
          {{ saving ? '保存中…' : '加进当天' }}
        </button>
      </div>

      <!-- 趋势 -->
      <div class="card chart-card">
        <div class="card-head">
          <p class="card-title">近 {{ TREND_DAYS }} 天热量</p>
          <span class="card-note">{{ report?.logged_days ?? 0 }} 天有记录</span>
        </div>
        <div v-if="report && report.logged_days" class="bar-chart">
          <div v-for="(point, index) in trend" :key="index" class="bar-col">
            <span
              class="bar-fill-col"
              :class="{ 'is-empty': point.kcal <= 0 }"
              :style="{ height: barHeight(point.kcal) }"
              :title="`${point.day}：${point.kcal} kcal`"
            />
          </div>
        </div>
        <div v-if="report && report.logged_days" class="chart-axis">
          <span>{{ trend[0]?.day.slice(5) }}</span>
          <span>{{ trend[trend.length - 1]?.day.slice(5) }}</span>
        </div>
        <div v-else class="empty-mini">记几天，这里就有趋势了。</div>
        <p class="card-hint">
          平均 {{ report?.avg.kcal ?? 0 }} kcal · 蛋白 {{ report?.avg.protein ?? 0 }} g（只算记过的天）
        </p>
      </div>
    </template>

    <div v-if="toast" class="toast" role="status">{{ toast }}</div>
  </section>
</template>

<style scoped>
.day-switch {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 14px;
}

.day-switch > button[aria-label] {
  width: 34px;
  height: 34px;
  border: none;
  border-radius: 10px;
  background: var(--fill);
  color: var(--text-2);
  font-size: 1.125rem;
  line-height: 1;
  cursor: pointer;
}

.day-switch input {
  flex: 1;
  min-width: 0;
  height: 34px;
  padding: 0 10px;
  border: none;
  border-radius: 10px;
  background: var(--surface);
  color: var(--text);
  font: inherit;
  font-size: 0.875rem;
  box-shadow: var(--shadow-card);
}

.kcal-card {
  margin-bottom: 4px;
}

.kcal-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
}

.kcal-value {
  margin: 0;
  font-size: 2rem;
  font-weight: 700;
  letter-spacing: -0.02em;
  font-variant-numeric: tabular-nums;
}

.kcal-unit {
  margin-left: 4px;
  color: var(--text-2);
  font-size: 0.8125rem;
  font-weight: 500;
  letter-spacing: 0;
}

.kcal-goal {
  margin: 0;
  color: var(--text-3);
  font-size: 0.75rem;
}

.kcal-note {
  margin: 8px 0 0;
  color: var(--text-2);
  font-size: 0.75rem;
}

.macro-row {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
  margin-top: 14px;
  padding-top: 12px;
  border-top: 0.5px solid var(--separator);
}

.macro-value {
  margin: 0;
  font-size: 1.125rem;
  font-weight: 650;
  font-variant-numeric: tabular-nums;
}

.macro-value small {
  margin-left: 2px;
  color: var(--text-3);
  font-size: 0.6875rem;
  font-weight: 500;
}

.macro-label {
  margin: 1px 0 5px;
  color: var(--text-2);
  font-size: 0.6875rem;
}

.macro-goal {
  margin: 4px 0 0;
  color: var(--text-3);
  font-size: 0.625rem;
}

.preset-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 6px;
}

.preset-chip {
  display: inline-flex;
  align-items: center;
  border-radius: 999px;
  background: var(--accent-soft);
  overflow: hidden;
}

.preset-main {
  padding: 7px 4px 7px 12px;
  border: none;
  background: none;
  color: var(--accent);
  font: inherit;
  font-size: 0.8125rem;
  cursor: pointer;
}

.preset-main small {
  margin-left: 3px;
  opacity: 0.7;
  font-size: 0.6875rem;
}

.preset-del {
  width: 24px;
  padding: 0;
  border: none;
  background: none;
  color: var(--accent);
  opacity: 0.5;
  font-size: 0.875rem;
  line-height: 1;
  cursor: pointer;
}
</style>
