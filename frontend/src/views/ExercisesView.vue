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

const store = useAppStore()
const keyword = ref('')
const muscle = ref('全部')
const loading = ref(true)
const error = ref('')
const toast = ref('')
const sheetOpen = ref(false)
const editing = ref<Exercise | null>(null)
const saving = ref(false)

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
