<!--
  统计页。
  数据全部来自 /api/stats/report：容量序列、肌群分布、个人纪录（PR）。
  区间切换只是换查询参数，后端按天补齐，前端不做日期计算（除了把长区间折成周）。
-->
<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'

import { api } from '@/api/client'
import type { Report } from '@/types'
import { fmtDate, fmtDuration, fmtVolume, fmtWeight } from '@/utils/format'
import SegThumb from '@/components/SegThumb.vue'

const range = ref(28)
const report = ref<Report | null>(null)
const loading = ref(true)
const error = ref('')

const ranges = [
  { days: 28, label: '4 周' },
  { days: 84, label: '12 周' },
  { days: 182, label: '26 周' },
]

interface Bar {
  label: string
  value: number
}

/**
 * 4 周按天画；更长区间折成周，否则 180 根柱子会糊成一片。
 * 从区间起点每 7 天切一块，最后一小块也保留。
 */
const bars = computed<Bar[]>(() => {
  const data = report.value
  if (!data) return []
  if (data.days <= 31) {
    return data.series.map((point) => ({ label: point.day.slice(5), value: point.volume }))
  }
  const result: Bar[] = []
  for (let i = 0; i < data.series.length; i += 7) {
    const chunk = data.series.slice(i, i + 7)
    if (!chunk.length) continue
    result.push({
      label: chunk[0].day.slice(5),
      value: chunk.reduce((sum, point) => sum + point.volume, 0),
    })
  }
  return result
})

const maxVolume = computed(() => Math.max(1, ...bars.value.map((bar) => bar.value)))
const maxMuscleSets = computed(() =>
  Math.max(1, ...(report.value?.muscles.map((m) => m.sets) || [1])),
)

function barHeight(value: number): string {
  if (value <= 0) return '3px'
  return `${Math.max(4, Math.round((value / maxVolume.value) * 100))}%`
}

const hasVolume = computed(() => bars.value.some((bar) => bar.value > 0))

async function load() {
  loading.value = true
  error.value = ''
  try {
    report.value = await api.get<Report>(`/api/stats/report?days=${range.value}`)
  } catch (e) {
    error.value = e instanceof Error ? e.message : '统计加载失败'
  } finally {
    loading.value = false
  }
}

onMounted(load)
watch(range, load)
</script>

<template>
  <section>
    <header class="page-head">
      <div>
        <h1 class="title">统计</h1>
        <p class="subtitle">
          <template v-if="report">{{ report.start }} ~ {{ report.end }}</template>
          <template v-else>最近训练情况</template>
        </p>
      </div>
    </header>

    <div class="segmented" role="tablist" aria-label="统计区间">
      <SegThumb />
      <button
        v-for="item in ranges"
        :key="item.days"
        class="chip"
        type="button"
        role="tab"
        :aria-selected="range === item.days"
        :class="{ 'is-active': range === item.days }"
        @click="range = item.days"
      >
        {{ item.label }}
      </button>
    </div>

    <p v-if="loading" class="state">加载中…</p>
    <p v-else-if="error" class="state state-error">{{ error }}</p>

    <template v-else-if="report">
      <!-- 四个指标 -->
      <div class="card" style="margin-top: 12px">
        <div class="kpi-row" style="margin: 0; border-top: none">
          <div class="kpi">
            <p class="kpi-value">{{ report.session_count }}</p>
            <p class="kpi-label">训练次数</p>
          </div>
          <div class="kpi">
            <p class="kpi-value">{{ fmtVolume(report.total_volume) }}</p>
            <p class="kpi-label">总容量 kg</p>
          </div>
          <div class="kpi">
            <p class="kpi-value">{{ report.total_sets }}</p>
            <p class="kpi-label">总组数</p>
          </div>
          <div class="kpi">
            <p class="kpi-value">{{ report.avg_duration_min || '—' }}</p>
            <p class="kpi-label">平均分钟</p>
          </div>
        </div>
      </div>

      <!-- 容量趋势 -->
      <div class="card chart-card">
        <div class="card-head">
          <p class="card-title">训练容量</p>
          <span class="card-note">{{ report.days <= 31 ? '每天' : '每周' }}</span>
        </div>

        <div v-if="hasVolume" class="bar-chart">
          <div v-for="(bar, index) in bars" :key="index" class="bar-col">
            <span
              class="bar-fill-col"
              :class="{ 'is-empty': bar.value <= 0 }"
              :style="{ height: barHeight(bar.value) }"
              :title="`${bar.label}：${Math.round(bar.value)} kg`"
            />
          </div>
        </div>
        <div v-if="hasVolume" class="chart-axis">
          <span>{{ bars[0]?.label }}</span>
          <span>{{ bars[bars.length - 1]?.label }}</span>
        </div>
        <div v-else class="empty-mini">这个区间还没有完成的训练。</div>
        <p class="card-hint">容量 = 重量 × 次数，只统计已经结束的训练。</p>
      </div>

      <!-- 肌群分布 -->
      <div class="card chart-card">
        <div class="card-head">
          <p class="card-title">肌群组数</p>
          <span class="card-note">按有效组统计</span>
        </div>
        <ul v-if="report.muscles.length" class="bar-list">
          <li v-for="slice in report.muscles" :key="slice.muscle" class="bar-row">
            <span class="bar-name">{{ slice.muscle }}</span>
            <span class="bar-track">
              <span
                class="bar-fill"
                :style="{ width: `${Math.round((slice.sets / maxMuscleSets) * 100)}%` }"
              />
            </span>
            <span class="bar-value">{{ slice.sets }} 组</span>
          </li>
        </ul>
        <div v-else class="empty-mini">还没有可以统计的组。</div>
        <p class="card-hint">看有没有一直漏练的肌群，比只看总容量更有用。</p>
      </div>

      <!-- 个人纪录 -->
      <div class="card chart-card">
        <div class="card-head">
          <p class="card-title">个人纪录</p>
          <span class="card-note">历史最佳</span>
        </div>
        <div v-if="report.prs.length">
          <div v-for="pr in report.prs" :key="pr.exercise_id" class="pr-row">
            <div class="pr-main">
              <p class="pr-name">{{ pr.name }}</p>
              <p class="pr-meta">{{ pr.muscle || '未分类' }} · {{ pr.last_day }}</p>
            </div>
            <div class="pr-value">
              <p class="pr-weight">
                <template v-if="pr.max_weight > 0">
                  {{ fmtWeight(pr.max_weight) }}<span class="pr-unit">kg</span>
                </template>
                <template v-else>{{ pr.max_reps }}<span class="pr-unit">次</span></template>
              </p>
              <p v-if="pr.best_1rm > 0" class="pr-1rm">估算 1RM {{ fmtWeight(pr.best_1rm) }} kg</p>
            </div>
          </div>
        </div>
        <div v-else class="empty-mini">练几组之后，这里会自动算出各动作的最好成绩。</div>
      </div>

      <!-- 身体数据入口 -->
      <RouterLink class="card chart-card list-link" to="/body" style="margin-top: 12px">
        <span class="list-icon icon-green">
          <svg viewBox="0 0 24 24"><path d="M4 19V5M4 19h16M8 15l3-4 3 2 4-6" /></svg>
        </span>
        <span class="list-label">身体数据</span>
        <span class="list-value">体重与围度</span>
        <span class="chev" aria-hidden="true" />
      </RouterLink>

      <p class="settings-note">
        累计 {{ report.lifetime_sessions }} 次训练 · {{ fmtVolume(report.lifetime_volume) }} kg 容量
        <template v-if="report.avg_duration_min"> · 平均 {{ fmtDuration(report.avg_duration_min) }}</template>
        <template v-if="report.avg_rpe"> · 平均 RPE {{ report.avg_rpe }}</template>
      </p>
      <p class="settings-note" style="opacity: 0.7">数据自 {{ fmtDate(report.start) }} 起</p>
    </template>
  </section>
</template>
