<!--
  进度照片（wger 的 photo log）。

  用途不是「好看的相册」，而是横向对比：同一姿势隔几周拍一张，
  摆在一起才看得出腰围/肩宽的变化。所以：
  - 上传时指定日期和姿势（正面/侧面/背面/其他）
  - 默认按时间倒序平铺，按月分组
  - 点「对比」选两张，并排显示 + 相隔天数

  图片存在后端 /data/media，前端只拿文件名拼 /media 前缀（ingress 下也能用）。
-->
<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { api } from '@/api/client'
import type { ProgressPhoto } from '@/types'
import { assetUrl } from '@/utils/base'
import { fmtDate, todayISO } from '@/utils/format'
import { shrinkImage, uploadName } from '@/utils/image'

const router = useRouter()

const POSES = ['正面', '侧面', '背面', '其他']

const photos = ref<ProgressPhoto[]>([])
const loading = ref(true)
const error = ref('')
const toast = ref('')
const uploading = ref(false)
const compare = ref(false)
const picked = ref<number[]>([])
let toastTimer: number | null = null

const form = reactive({
  day: todayISO(),
  pose: '正面',
  note: '',
})

const grouped = computed(() => {
  const map = new Map<string, ProgressPhoto[]>()
  for (const photo of photos.value) {
    const key = photo.day.slice(0, 7)
    if (!map.has(key)) map.set(key, [])
    map.get(key)!.push(photo)
  }
  return [...map.entries()].map(([month, items]) => ({ month, items }))
})

/** 对比用的两张，按选中的先后顺序 */
const pair = computed(() =>
  picked.value
    .map((id) => photos.value.find((p) => p.id === id))
    .filter((p): p is ProgressPhoto => Boolean(p)),
)

const gapDays = computed(() => {
  if (pair.value.length !== 2) return 0
  const [a, b] = pair.value
  const first = new Date(`${a.day}T00:00:00`).getTime()
  const second = new Date(`${b.day}T00:00:00`).getTime()
  return Math.round(Math.abs(second - first) / 86_400_000)
})

onMounted(load)

async function load() {
  loading.value = true
  error.value = ''
  try {
    const data = await api.get<{ photos: ProgressPhoto[] }>('/api/photos')
    photos.value = data.photos
  } catch (e) {
    error.value = e instanceof Error ? e.message : '照片加载失败'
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
  }, 2600)
}

async function upload(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  uploading.value = true
  error.value = ''
  try {
    const blob = await shrinkImage(file)
    const body = new FormData()
    body.append('file', blob, uploadName('photo'))
    body.append('day', form.day)
    body.append('pose', form.pose)
    body.append('note', form.note.trim())
    await api.upload<ProgressPhoto>('/api/photos', body)
    form.note = ''
    await load()
    showToast('已上传')
  } catch (e) {
    error.value = e instanceof Error ? e.message : '上传失败'
  } finally {
    uploading.value = false
    input.value = ''
  }
}

async function remove(photo: ProgressPhoto) {
  if (!window.confirm(`删除 ${fmtDate(photo.day)} 的这张照片？`)) return
  try {
    await api.del(`/api/photos/${photo.id}`)
    picked.value = picked.value.filter((id) => id !== photo.id)
    await load()
    showToast('已删除')
  } catch (e) {
    showToast(e instanceof Error ? e.message : '删除失败')
  }
}

function togglePick(photo: ProgressPhoto) {
  if (!compare.value) return
  const index = picked.value.indexOf(photo.id)
  if (index >= 0) {
    picked.value.splice(index, 1)
  } else if (picked.value.length < 2) {
    picked.value.push(photo.id)
  } else {
    // 已经选了两张：再点就把最早选的那张换掉，比「请先取消」少一步
    picked.value = [picked.value[1], photo.id]
  }
}

function toggleCompare() {
  compare.value = !compare.value
  picked.value = []
}
</script>

<template>
  <section>
    <header class="page-head">
      <div class="page-head-left">
        <button class="back" type="button" aria-label="返回" @click="router.back()">‹</button>
        <div>
          <h1 class="title">进度照片</h1>
          <p class="subtitle">{{ photos.length }} 张 · 同一姿势隔几周对比最直观</p>
        </div>
      </div>
      <button class="head-link" type="button" @click="toggleCompare">
        {{ compare ? '退出对比' : '对比' }}
      </button>
    </header>

    <!-- 上传：对比时收起，把屏幕让给对比面板 -->
    <div v-if="!compare" class="card uploader">
      <div class="uploader-row">
        <div class="field">
          <label class="field-label">日期</label>
          <input v-model="form.day" type="date" />
        </div>
        <div class="field">
          <label class="field-label">姿势</label>
          <div class="chips">
            <button
              v-for="pose in POSES"
              :key="pose"
              class="chip chip-sm"
              :class="{ 'is-active': form.pose === pose }"
              type="button"
              @click="form.pose = pose"
            >
              {{ pose }}
            </button>
          </div>
        </div>
      </div>
      <div class="field">
        <label class="field-label">备注（可选）</label>
        <input v-model="form.note" maxlength="200" placeholder="早起空腹 / 练后充血" />
      </div>
      <label class="btn btn-primary btn-block upload-btn">
        {{ uploading ? '上传中…' : '选择照片并上传' }}
        <input type="file" accept="image/*" hidden :disabled="uploading" @change="upload" />
      </label>
    </div>

    <p v-if="loading" class="state">加载中…</p>
    <p v-else-if="error" class="state state-error">{{ error }}</p>

    <div v-else-if="photos.length === 0" class="empty">
      <div class="empty-icon">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M4 6h16v12H4zM4 17l5-5 4 4 3-3 4 4" />
        </svg>
      </div>
      <p class="empty-title">还没有进度照片</p>
      <p class="empty-hint">每周同一时间、同一姿势拍一张，三个月后回看变化很明显。</p>
    </div>

    <template v-else>
      <p v-if="compare" class="field-hint compare-hint">
        点两张照片并排对比，再点一下取消。
      </p>

      <template v-for="group in grouped" :key="group.month">
        <div class="list-caption">
          <span>{{ group.month.replace('-', ' 年 ') }} 月</span>
          <span class="caption-count">{{ group.items.length }} 张</span>
        </div>
        <div class="photo-grid">
          <button
            v-for="photo in group.items"
            :key="photo.id"
            class="photo-card"
            type="button"
            :class="{ 'is-picked': picked.includes(photo.id) }"
            @click="togglePick(photo)"
          >
            <img
              class="photo-img"
              :src="assetUrl(`/media/${photo.file}`)"
              :alt="`${photo.day} ${photo.pose}`"
              loading="lazy"
            />
            <span class="photo-meta">
              <span class="photo-day">{{ fmtDate(photo.day) }}</span>
              <span class="photo-pose">{{ photo.pose }}</span>
            </span>
            <span v-if="compare" class="photo-pick">
              {{ picked.includes(photo.id) ? picked.indexOf(photo.id) + 1 : '' }}
            </span>
            <span
              v-if="!compare"
              class="photo-del"
              role="button"
              tabindex="0"
              aria-label="删除这张照片"
              @click.stop.prevent="remove(photo)"
              @keydown.enter.stop.prevent="remove(photo)"
            >
              ×
            </span>
          </button>
        </div>
      </template>
    </template>

    <!-- 对比面板：选满两张才出现 -->
    <div v-if="compare && pair.length === 2" class="compare-bar">
      <div class="compare-side">
        <img :src="assetUrl(`/media/${pair[0].file}`)" :alt="pair[0].day" />
        <p class="compare-cap">{{ fmtDate(pair[0].day) }} · {{ pair[0].pose }}</p>
      </div>
      <div class="compare-side">
        <img :src="assetUrl(`/media/${pair[1].file}`)" :alt="pair[1].day" />
        <p class="compare-cap">{{ fmtDate(pair[1].day) }} · {{ pair[1].pose }}</p>
      </div>
      <p v-if="gapDays" class="compare-gap">相隔 {{ gapDays }} 天</p>
    </div>

    <div v-if="toast" class="toast" role="status">{{ toast }}</div>
  </section>
</template>

<style scoped>
.uploader {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-bottom: 16px;
}

.uploader-row {
  display: flex;
  gap: 12px;
}

.uploader-row > .field {
  flex: 1;
  min-width: 0;
}

.uploader-row .chips {
  flex-wrap: wrap;
}

/* 窄屏：日期独占一行，四个姿势 chip 均分一行。
   两列并排时姿势会被挤成 2×2，白占一截屏幕高度 */
@media (max-width: 560px) {
  .uploader-row {
    flex-direction: column;
    gap: 10px;
  }

  .uploader-row .chips {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    flex-wrap: nowrap;
  }
}

.upload-btn {
  cursor: pointer;
}

.photo-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
  margin-bottom: 6px;
}

@media (min-width: 640px) {
  .photo-grid {
    grid-template-columns: repeat(4, 1fr);
  }
}

.photo-card {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 5px;
  padding: 0;
  border: none;
  background: none;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.photo-img {
  width: 100%;
  aspect-ratio: 3 / 4;
  border-radius: 12px;
  object-fit: cover;
  background: var(--fill);
}

.photo-card.is-picked .photo-img {
  box-shadow: 0 0 0 2.5px var(--accent);
}

.photo-meta {
  display: flex;
  flex-direction: column;
  gap: 1px;
  padding: 0 2px;
}

.photo-day {
  color: var(--text);
  font-size: 0.75rem;
  font-variant-numeric: tabular-nums;
}

.photo-pose {
  color: var(--text-3);
  font-size: 0.6875rem;
}

.photo-pick {
  position: absolute;
  top: 6px;
  left: 6px;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: var(--accent);
  color: var(--accent-contrast);
  font-size: 0.6875rem;
  font-weight: 700;
  line-height: 20px;
  text-align: center;
  box-shadow: var(--shadow-card);
}

.photo-del {
  position: absolute;
  top: 6px;
  right: 6px;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: var(--glass);
  color: var(--text-2);
  font-size: 0.875rem;
  line-height: 20px;
  text-align: center;
  backdrop-filter: blur(6px);
}

.compare-hint {
  margin: -6px 0 10px;
}

.compare-bar {
  position: sticky;
  bottom: calc(12px + env(safe-area-inset-bottom, 0px));
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  margin-top: 14px;
  padding: 10px;
  border-radius: var(--radius-lg);
  background: var(--glass);
  box-shadow: var(--shadow-float);
  backdrop-filter: blur(18px);
}

.compare-side img {
  width: 100%;
  /* 对比时网格还要能看见、能换图，所以图片必须限高：
     之前按 3/4 撑满宽度，两个面板能吃掉大半屏，把网格全遮住 */
  height: clamp(110px, 22vh, 200px);
  border-radius: 12px;
  object-fit: contain;
  background: var(--fill);
}

.compare-cap {
  margin: 5px 0 0;
  color: var(--text-2);
  font-size: 0.6875rem;
  text-align: center;
}

.compare-gap {
  grid-column: 1 / -1;
  margin: 2px 0 0;
  color: var(--text-2);
  font-size: 0.75rem;
  text-align: center;
}
</style>
