<!--
  动作选择器。
  训练中和计划编辑都要选动作，所以抽成一个弹层：
  - 顶部搜索（本地过滤，动作库几百条以内不需要请求）
  - 肌群 chips 快速筛选
  - 底部可以顺手新建一个动作，直接选中返回

  【为什么不带分页】个人动作库通常几十到两三百条，一次拉完更简单；
  真到几千条再改后端分页，这里的接口形状不用变。
-->
<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { api } from '@/api/client'
import AppSheet from '@/components/AppSheet.vue'
import { useAppStore } from '@/stores/app'
import type { Exercise } from '@/types'

const props = defineProps<{ open: boolean }>()
const emit = defineEmits<{ close: []; select: [exercise: Exercise] }>()

const store = useAppStore()
const keyword = ref('')
const muscle = ref('全部')
const loading = ref(false)
const error = ref('')
const saving = ref(false)
const showAdd = ref(false)
const newName = ref('')
const newMuscle = ref('胸')
const newEquipment = ref('杠铃')

const filtered = computed(() => {
  const q = keyword.value.trim()
  return store.exercises.filter((item) => {
    if (muscle.value !== '全部' && item.muscle !== muscle.value) return false
    if (!q) return true
    return item.name.includes(q) || item.note.includes(q) || item.equipment.includes(q)
  })
})

watch(
  () => props.open,
  async (open) => {
    if (!open) return
    keyword.value = ''
    muscle.value = '全部'
    showAdd.value = false
    error.value = ''
    loading.value = true
    try {
      await store.fetchExercises(true)
    } catch (e) {
      error.value = e instanceof Error ? e.message : '动作库加载失败'
    } finally {
      loading.value = false
    }
  },
)

function pick(exercise: Exercise) {
  emit('select', exercise)
  emit('close')
}

async function createAndPick() {
  const name = newName.value.trim()
  if (!name) {
    error.value = '动作名不能为空'
    return
  }
  saving.value = true
  error.value = ''
  try {
    const created = await api.post<Exercise>('/api/exercises', {
      name,
      muscle: newMuscle.value,
      equipment: newEquipment.value,
    })
    store.touchExercises()
    await store.fetchExercises(true)
    newName.value = ''
    showAdd.value = false
    pick(created)
  } catch (e) {
    error.value = e instanceof Error ? e.message : '新建失败'
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <AppSheet :open="open" title="选择动作" @close="emit('close')">
    <label class="search-field" style="margin-bottom: 10px">
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <circle cx="11" cy="11" r="7" />
        <path d="M16.5 16.5 21 21" />
      </svg>
      <input v-model="keyword" type="search" placeholder="搜索动作、器械" aria-label="搜索动作" />
    </label>

    <div class="chips" style="margin-bottom: 8px">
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
      没找到动作。换个词，或者直接在下面新建一个。
    </div>

    <div v-else>
      <button
        v-for="item in filtered"
        :key="item.id"
        class="picker-item"
        type="button"
        @click="pick(item)"
      >
        <span>
          <span class="picker-name">{{ item.name }}</span>
          <span class="picker-meta">
            {{ item.muscle || '未分类' }} · {{ item.equipment || '未填器械' }}
          </span>
        </span>
        <span class="badge">选择</span>
      </button>
    </div>

    <template #footer>
      <form v-if="showAdd" class="form-group" style="padding: 12px 14px" @submit.prevent="createAndPick">
        <div class="field" style="padding: 0 0 10px">
          <label class="field-label">新动作名</label>
          <input v-model="newName" placeholder="比如 绳索夹胸" maxlength="60" />
        </div>
        <div class="field-row">
          <div class="field field-grow" style="padding: 0">
            <label class="field-label">肌群</label>
            <select v-model="newMuscle">
              <option v-for="m in store.muscles" :key="m" :value="m">{{ m }}</option>
            </select>
          </div>
          <div class="field field-grow" style="padding: 0 0 0 12px">
            <label class="field-label">器械</label>
            <select v-model="newEquipment">
              <option v-for="e in store.equipments" :key="e" :value="e">{{ e }}</option>
            </select>
          </div>
        </div>
        <div class="actions" style="margin-top: 12px">
          <button class="btn" type="button" @click="showAdd = false">取消</button>
          <button class="btn btn-primary" type="submit" :disabled="saving">
            {{ saving ? '创建中…' : '创建并选择' }}
          </button>
        </div>
      </form>
      <button v-else class="btn btn-block" type="button" @click="showAdd = true">
        + 新建一个动作
      </button>
    </template>
  </AppSheet>
</template>
