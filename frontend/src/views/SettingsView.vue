<!--
  我的 / 设置。
  - 训练数据的入口（动作库、身体数据）
  - 备份：导出 JSON（浏览器直接下载）、导入（全量替换，老备份缺的表会保留）
  - HA 传感器说明：加载项里自动推送，直连部署要自己填 ha_url / ha_token
-->
<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { API_BASE, api } from '@/api/client'
import { useAppStore } from '@/stores/app'
import type { Stats } from '@/types'
import { fmtVolume } from '@/utils/format'

const store = useAppStore()
const stats = ref<Stats | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
const importing = ref(false)
const message = ref('')
const messageError = ref(false)

onMounted(async () => {
  try {
    stats.value = await api.get<Stats>('/api/stats')
  } catch {
    // 统计拿不到不影响设置页
  }
})

function exportData() {
  // 直接让浏览器下载：后端带了 Content-Disposition
  window.location.href = `${API_BASE}/api/export`
}

function pickFile() {
  fileInput.value?.click()
}

async function onFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if (!window.confirm(`导入「${file.name}」会覆盖现有训练数据，确定继续？`)) return

  importing.value = true
  message.value = ''
  messageError.value = false
  try {
    const text = await file.text()
    const payload = JSON.parse(text)
    const result = await api.post<{ imported: Record<string, number> }>('/api/import', payload)
    const counts = result.imported
    message.value = `导入完成：${counts.exercises} 个动作、${counts.routines} 个计划、${counts.sessions} 次训练、${counts.body_metrics} 条身体数据`
    store.touchExercises()
    store.touchRoutines()
    stats.value = await api.get<Stats>('/api/stats')
  } catch (e) {
    messageError.value = true
    message.value = e instanceof Error ? e.message : '导入失败，文件可能不是我的奋斗的备份'
  } finally {
    importing.value = false
  }
}
</script>

<template>
  <section>
    <header class="page-head">
      <div>
        <h1 class="title">我的</h1>
        <p class="subtitle">数据、动作库和备份</p>
      </div>
    </header>

    <!-- 累计 -->
    <div class="card">
      <p class="panel-title">累计</p>
      <div class="kpi-row" style="margin-bottom: 0; border-bottom: none">
        <div class="kpi">
          <p class="kpi-value">{{ stats?.total_sessions ?? '—' }}</p>
          <p class="kpi-label">训练次数</p>
        </div>
        <div class="kpi">
          <p class="kpi-value">{{ stats ? fmtVolume(stats.total_volume) : '—' }}</p>
          <p class="kpi-label">总容量 kg</p>
        </div>
        <div class="kpi">
          <p class="kpi-value">{{ stats?.total_sets ?? '—' }}</p>
          <p class="kpi-label">总组数</p>
        </div>
        <div class="kpi">
          <p class="kpi-value">{{ stats?.streak ?? '—' }}</p>
          <p class="kpi-label">连续天数</p>
        </div>
      </div>
    </div>

    <div class="list-caption"><span>数据</span></div>
    <div class="form-group">
      <RouterLink class="list-link" to="/exercises">
        <span class="list-icon icon-blue">
          <svg viewBox="0 0 24 24"><path d="M4 9v6M7 7v10M17 7v10M20 9v6M7 12h10" /></svg>
        </span>
        <span class="list-label">动作库</span>
        <span class="list-value">{{ store.exercises.length || '' }}</span>
        <span class="chev" aria-hidden="true" />
      </RouterLink>
      <RouterLink class="list-link" to="/body">
        <span class="list-icon icon-green">
          <svg viewBox="0 0 24 24"><path d="M4 19V5M4 19h16M8 15l3-4 3 2 4-6" /></svg>
        </span>
        <span class="list-label">身体数据</span>
        <span class="list-value">体重 / 围度</span>
        <span class="chev" aria-hidden="true" />
      </RouterLink>
      <RouterLink class="list-link" to="/calendar">
        <span class="list-icon icon-blue">
          <svg viewBox="0 0 24 24"><path d="M4 7h16M4 7v12h16V7M8 3v4M16 3v4M8 12h3M13 12h3" /></svg>
        </span>
        <span class="list-label">训练日历</span>
        <span class="list-value">哪天练了 / 该练</span>
        <span class="chev" aria-hidden="true" />
      </RouterLink>
      <RouterLink class="list-link" to="/photos">
        <span class="list-icon icon-orange">
          <svg viewBox="0 0 24 24"><path d="M4 6h16v12H4zM4 17l5-5 4 4 3-3 4 4" /></svg>
        </span>
        <span class="list-label">进度照片</span>
        <span class="list-value">时间线对比</span>
        <span class="chev" aria-hidden="true" />
      </RouterLink>
      <RouterLink class="list-link" to="/nutrition">
        <span class="list-icon icon-green">
          <svg viewBox="0 0 24 24"><path d="M6 3v8a3 3 0 0 0 6 0V3M9 11v10M17 3c-1.5 2-2 4-2 6v3h4v-3c0-2-.5-4-2-6ZM17 12v9" /></svg>
        </span>
        <span class="list-label">饮食记录</span>
        <span class="list-value">热量 / 蛋白</span>
        <span class="chev" aria-hidden="true" />
      </RouterLink>
      <RouterLink class="list-link" to="/stats">
        <span class="list-icon icon-orange">
          <svg viewBox="0 0 24 24"><path d="M5 19v-7M12 19V5M19 19v-4" /></svg>
        </span>
        <span class="list-label">训练统计</span>
        <span class="list-value">容量 / PR</span>
        <span class="chev" aria-hidden="true" />
      </RouterLink>
    </div>

    <div class="list-caption"><span>备份</span></div>
    <div class="form-group">
      <button class="list-link" type="button" style="width: 100%; border: none; background: none; font: inherit; text-align: left" @click="exportData">
        <span class="list-icon icon-blue">
          <svg viewBox="0 0 24 24"><path d="M12 3v12M8 11l4 4 4-4M5 21h14" /></svg>
        </span>
        <span class="list-label">导出备份</span>
        <span class="list-value">JSON</span>
        <span class="chev" aria-hidden="true" />
      </button>
      <button
        class="list-link"
        type="button"
        style="width: 100%; border: none; background: none; font: inherit; text-align: left"
        :disabled="importing"
        @click="pickFile"
      >
        <span class="list-icon icon-orange">
          <svg viewBox="0 0 24 24"><path d="M12 21V9M8 13l4-4 4 4M5 3h14" /></svg>
        </span>
        <span class="list-label">{{ importing ? '导入中…' : '导入备份' }}</span>
        <span class="list-value">覆盖现有</span>
        <span class="chev" aria-hidden="true" />
      </button>
    </div>
    <input ref="fileInput" type="file" accept="application/json,.json" hidden @change="onFile" />
    <p v-if="message" class="settings-note" :class="{ 'settings-note-error': messageError, 'settings-note-ok': !messageError }">
      {{ message }}
    </p>
    <p class="settings-note">
      备份包含动作库、计划、训练记录、身体数据、饮食记录和照片索引。
      照片和示意图的图片文件不在 JSON 里（它们存在 /data/media），换机器时要把这个目录一起拷走。
    </p>

    <div class="list-caption"><span>Home Assistant</span></div>
    <div class="panel">
      <p class="panel-desc" style="margin-top: 0">
        作为加载项运行时，会自动推送这几个传感器（不需要手填地址和令牌）：
      </p>
      <div class="form-group">
        <div class="list-link">
          <span class="list-label">sensor.bigger_week_workouts</span>
          <span class="list-value">本周训练次数</span>
        </div>
        <div class="list-link">
          <span class="list-label">sensor.bigger_streak</span>
          <span class="list-value">连续训练天数</span>
        </div>
        <div class="list-link">
          <span class="list-label">sensor.bigger_weight</span>
          <span class="list-value">最近体重</span>
        </div>
        <div class="list-link">
          <span class="list-label">sensor.bigger_last_training</span>
          <span class="list-value">上次训练（天前）</span>
        </div>
        <div class="list-link">
          <span class="list-label">sensor.bigger_total_sessions</span>
          <span class="list-value">累计训练次数</span>
        </div>
      </div>
      <p class="settings-note">
        非加载项部署（纯 Docker）要在配置里填 <code>ha_url</code> 和长期访问令牌 <code>ha_token</code>，否则不推送。
      </p>
    </div>

    <p class="settings-note" style="margin-top: 24px; text-align: center; opacity: 0.65">
      我的奋斗 0.2.0 · 数据存在本机 SQLite，不上传任何服务器
    </p>
  </section>
</template>
