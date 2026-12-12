<!--
  动作库。
  - 搜索 + 肌群筛选（本地过滤，动作库通常几十到两三百条，一次拉完更跟手）
  - 点一行打开编辑弹层，右上角新建
  - 有训练记录的动作不允许删除，后端会回 409，这里把提示原样展示
-->
<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'

import { api } from '@/api/client'
import AppSheet from '@/components/AppSheet.vue'
import { useAppStore } from '@/stores/app'
import type { Exercise } from '@/types'
import { assetUrl } from '@/utils/base'
import { shrinkImage, uploadName } from '@/utils/image'

const store = useAppStore()
const keyword = ref('')
const muscle = ref('全部')
const loading = ref(true)
const error = ref('')
const toast = ref('')
const sheetOpen = ref(false)
const editing = ref<Exercise | null>(null)
const saving = ref(false)
const uploading = ref(false)

const form = reactive({
  name: '',
  muscle: '胸',
  equipment: '杠铃',
  note: '',
})

let toastTimer: number | null = null

const filtered = computed(() => {
  const q = keyword.value.trim()
  return store.exercises.filter((item) => {
    if (muscle.value !== '全部' && item.muscle !== muscle.value) return false
    if (!q) return true
    return item.name.includes(q) || item.note.includes(q) || item.equipment.includes(q)
  })
})

const grouped = computed(() => {
  const map = new Map<string, Exercise[]>()
  for (const item of filtered.value) {
    const key = item.muscle || '未分类'
    if (!map.has(key)) map.set(key, [])
    map.get(key)!.push(item)
  }
  return [...map.entries()]
})

onMounted(async () => {
  try {
    await store.fetchExercises(true)
  } catch (e) {
    error.value = e instanceof Error ? e.message : '动作库加载失败'
  } finally {
    loading.value = false
  }
})

function showToast(text: string) {
  toast.value = text
  if (toastTimer !== null) window.clearTimeout(toastTimer)
  toastTimer = window.setTimeout(() => {
    toast.value = ''
    toastTimer = null
  }, 2600)
}

function openNew() {
  editing.value = null
  form.name = ''
  form.muscle = '胸'
  form.equipment = '杠铃'
  form.note = ''
  sheetOpen.value = true
}

function openEdit(item: Exercise) {
  editing.value = item
  form.name = item.name
  form.muscle = item.muscle || '胸'
  form.equipment = item.equipment || '杠铃'
  form.note = item.note
  sheetOpen.value = true
}

async function save() {
  const name = form.name.trim()
  if (!name) {
    showToast('动作名不能为空')
    return
  }
  saving.value = true
  try {
    if (editing.value) {
      await api.patch(`/api/exercises/${editing.value.id}`, {
        name,
        muscle: form.muscle,
        equipment: form.equipment,
        note: form.note.trim(),
      })
    } else {
      await api.post('/api/exercises', {
        name,
        muscle: form.muscle,
        equipment: form.equipment,
        note: form.note.trim(),
      })
    }
    sheetOpen.value = false
    await store.fetchExercises(true)
    showToast('已保存')
  } catch (e) {
    showToast(e instanceof Error ? e.message : '保存失败')
  } finally {
    saving.value = false
  }
}

async function remove() {
  if (!editing.value) return
  if (!window.confirm(`删除动作「${editing.value.name}」？`)) return
  try {
    await api.del(`/api/exercises/${editing.value.id}`)
    sheetOpen.value = false
    await store.fetchExercises(true)
    showToast('已删除')
  } catch (e) {
    showToast(e instanceof Error ? e.message : '删除失败')
  }
}

/**
 * 上传示意图。
 * 只对「已经存过的动作」开放：新动作还没有 id，先保存再传图。
 * 图片先在浏览器里压到长边 1400，再走 multipart 上传。
 */
async function uploadImage(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file || !editing.value) return
  uploading.value = true
  try {
    const blob = await shrinkImage(file)
    const form = new FormData()
    form.append('file', blob, uploadName('ex'))
    const updated = await api.upload<Exercise>(`/api/exercises/${editing.value.id}/image`, form)
    editing.value = updated
    await store.fetchExercises(true)
    showToast('示意图已更新')
  } catch (e) {
    showToast(e instanceof Error ? e.message : '上传失败')
  } finally {
    uploading.value = false
    // 清空 value，否则选同一张图不会再触发 change
    input.value = ''
  }
}

async function clearImage() {
  if (!editing.value) return
  if (!window.confirm('删除这个动作的示意图？')) return
  try {
    const updated = await api.del<Exercise>(`/api/exercises/${editing.value.id}/image`)
    editing.value = updated
    await store.fetchExercises(true)
    showToast('已删除示意图')
  } catch (e) {
    showToast(e instanceof Error ? e.message : '删除失败')
  }
}
</script>

<template>
  <section>
    <header class="page-head">
      <div class="page-head-left">
        <button class="back" type="button" aria-label="返回" @click="$router.back()">‹</button>
        <div>
          <h1 class="title">动作库</h1>
          <p class="subtitle">{{ store.exercises.length }} 个动作</p>
        </div>
      </div>
    </header>

    <label class="search-field" style="margin-bottom: 10px">
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <circle cx="11" cy="11" r="7" />
        <path d="M16.5 16.5 21 21" />
      </svg>
      <input v-model="keyword" type="search" placeholder="搜索动作、器械、要点" aria-label="搜索动作" />
    </label>

    <div class="chips" style="margin-bottom: 12px">
      <button
        v-for="m in ['全部', ...store.muscles]"
        :key="m"
        class="chip chip-sm"
        :class="{ 'is-active': muscle === m }"
        type="button"
        @click="muscle = m"
      >
        {{ m }}
      </button>
    </div>

    <p v-if="loading" class="state">加载中…</p>
    <p v-else-if="error" class="state state-error">{{ error }}</p>

    <div v-else-if="filtered.length === 0" class="empty-mini">
      没找到动作。换个词，或者点右下角新建一个。
    </div>

    <template v-else>
      <template v-for="[muscleName, items] in grouped" :key="muscleName">
        <div class="list-caption">
          <span>{{ muscleName }}</span>
          <span>{{ items.length }}</span>
        </div>

        <ul class="item-list" style="margin-bottom: 4px">
          <li v-for="item in items" :key="item.id">
            <button class="card item" type="button" style="width: 100%; text-align: left" @click="openEdit(item)">
              <img
                v-if="item.image"
                class="ex-thumb"
                :src="assetUrl(`/media/${item.image}`)"
                alt=""
                loading="lazy"
              />
              <span v-else class="ex-thumb ex-thumb-empty" aria-hidden="true">
                <svg viewBox="0 0 24 24"><path d="M4 6h16v12H4zM4 17l5-5 4 4 3-3 4 4" /></svg>
              </span>
              <div class="item-main">
                <p class="item-name">{{ item.name }}</p>
                <p class="item-meta">
                  <span>{{ item.equipment || '未填器械' }}</span>
                  <span v-if="item.note">{{ item.note }}</span>
                </p>
              </div>
              <span class="chev" aria-hidden="true" />
            </button>
          </li>
        </ul>
      </template>
    </template>

    <button class="fab" type="button" aria-label="新建动作" @click="openNew">
      <svg viewBox="0 0 24 24"><path d="M12 5v14M5 12h14" /></svg>
    </button>

    <AppSheet :open="sheetOpen" :title="editing ? '编辑动作' : '新建动作'" @close="sheetOpen = false">
      <div class="form-group">
        <div class="field">
          <label class="field-label">动作名 <em>*</em></label>
          <input v-model="form.name" maxlength="60" placeholder="比如 绳索夹胸" />
        </div>
        <div class="field-row">
          <div class="field field-grow">
            <label class="field-label">肌群</label>
            <select v-model="form.muscle">
              <option v-for="m in store.muscles" :key="m" :value="m">{{ m }}</option>
            </select>
          </div>
          <div class="field field-grow">
            <label class="field-label">器械</label>
            <select v-model="form.equipment">
              <option v-for="e in store.equipments" :key="e" :value="e">{{ e }}</option>
            </select>
          </div>
        </div>
        <!-- 示意图：只在已保存的动作上能传（新动作还没有 id） -->
        <div v-if="editing" class="field">
          <label class="field-label">示意图</label>
          <div class="image-edit">
            <img
              v-if="editing.image"
              class="image-preview"
              :src="assetUrl(`/media/${editing.image}`)"
              alt="动作示意图"
            />
            <span v-else class="image-empty">还没上传</span>
            <div class="image-actions">
              <label class="btn btn-sm" :class="{ 'is-busy': uploading }">
                {{ uploading ? '上传中…' : editing.image ? '换一张' : '上传图片' }}
                <input type="file" accept="image/*" hidden :disabled="uploading" @change="uploadImage" />
              </label>
              <button
                v-if="editing.image"
                class="btn btn-sm btn-danger-text"
                type="button"
                @click="clearImage"
              >
                删除
              </button>
            </div>
          </div>
        </div>
        <p v-else class="field-hint">示意图要等动作保存后才能上传，先保存再回来加。</p>

        <div class="field">
          <label class="field-label">动作要点</label>
          <textarea v-model="form.note" maxlength="500" placeholder="姿势提示、常见错误、自己的感受" />
        </div>
      </div>

      <button class="btn btn-primary btn-block" type="button" :disabled="saving" @click="save">
        {{ saving ? '保存中…' : '保存' }}
      </button>
      <button
        v-if="editing"
        class="btn btn-danger-text btn-block"
        type="button"
        @click="remove"
      >
        删除这个动作
      </button>
    </AppSheet>

    <div v-if="toast" class="toast" role="status">{{ toast }}</div>
  </section>
</template>

<style scoped>
/* 列表里的缩略图：44 见方，没图时显示灰底图标，行高保持一致 */
.ex-thumb {
  width: 44px;
  height: 44px;
  border-radius: 10px;
  object-fit: cover;
  flex: 0 0 auto;
  background: var(--fill);
}

.ex-thumb-empty {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: var(--text-3);
}

.ex-thumb-empty svg {
  width: 20px;
  height: 20px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.6;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.image-edit {
  display: flex;
  align-items: center;
  gap: 12px;
}

.image-preview {
  width: 88px;
  height: 88px;
  border-radius: 12px;
  object-fit: cover;
  background: var(--fill);
}

.image-empty {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 88px;
  height: 88px;
  border-radius: 12px;
  background: var(--fill);
  color: var(--text-3);
  font-size: 0.75rem;
}

.image-actions {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.image-actions .btn {
  cursor: pointer;
}

.image-actions .btn.is-busy {
  opacity: 0.6;
}
</style>
