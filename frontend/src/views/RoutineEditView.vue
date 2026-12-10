<!--
  计划编辑（新建 / 修改共用）。
  保存是「整份结构覆盖」：名称、备注、训练日、每个训练日的动作安排一次提交。
  后端 update_routine 收到 days 就整体替换，比逐条 diff 简单可靠。

  【为什么动作参数放在弹层】手机上 4 个数字输入挤在列表行里会互相压，
  点行打开弹层改，列表行只做展示。
-->
<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'

import { api } from '@/api/client'
import AppSheet from '@/components/AppSheet.vue'
import ExercisePicker from '@/components/ExercisePicker.vue'
import { useAppStore } from '@/stores/app'
import type { Exercise, RoutineDetail } from '@/types'
import { fmtWeight } from '@/utils/format'

interface EditItem {
  exercise_id: number
  name: string
  muscle: string
  equipment: string
  sets: number
  reps: number
  weight: number
  rest_sec: number
  note: string
}

interface EditDay {
  key: number
  name: string
  items: EditItem[]
}

const route = useRoute()
const router = useRouter()
const store = useAppStore()

const routineId = computed(() => Number(route.params.id || 0))
const isNew = computed(() => !routineId.value)

const name = ref('')
const note = ref('')
const days = reactive<EditDay[]>([])
const loading = ref(!isNew.value)
const saving = ref(false)
const error = ref('')
const pickerOpen = ref(false)
const pickerDay = ref(-1)
const paramOpen = ref(false)
const paramDay = ref(-1)
const paramIndex = ref(-1)
const saved = ref(false)

let keySeed = 1
function nextKey() {
  return keySeed++
}

const currentItem = computed<EditItem | null>(() => {
  const day = days[paramDay.value]
  if (!day) return null
  return day.items[paramIndex.value] || null
})

const totalExercises = computed(() => days.reduce((sum, day) => sum + day.items.length, 0))

onMounted(async () => {
  try {
    await store.fetchExercises()
    if (!isNew.value) {
      const data = await api.get<RoutineDetail>(`/api/routines/${routineId.value}`)
      name.value = data.name
      note.value = data.note
      days.length = 0
      for (const day of data.days) {
        days.push({
          key: nextKey(),
          name: day.name,
          items: day.exercises.map((item) => ({
            exercise_id: item.exercise_id,
            name: item.name,
            muscle: item.muscle,
            equipment: item.equipment,
            sets: item.sets,
            reps: item.reps,
            weight: item.weight,
            rest_sec: item.rest_sec,
            note: item.note,
          })),
        })
      }
    }
    if (days.length === 0) addDay()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '计划加载失败'
  } finally {
    loading.value = false
  }
})

onBeforeRouteLeave(() => {
  if (saved.value || loading.value) return true
  return window.confirm('还有没保存的修改，确定离开？')
})

function addDay() {
  days.push({ key: nextKey(), name: `第 ${days.length + 1} 天`, items: [] })
}

function removeDay(index: number) {
  if (days.length <= 1) {
    error.value = '至少保留一个训练日'
    return
  }
  if (!window.confirm(`删除「${days[index].name}」？`)) return
  days.splice(index, 1)
}

function openPicker(dayIndex: number) {
  pickerDay.value = dayIndex
  pickerOpen.value = true
}

function onPick(exercise: Exercise) {
  const day = days[pickerDay.value]
  if (!day) return
  day.items.push({
    exercise_id: exercise.id,
    name: exercise.name,
    muscle: exercise.muscle,
    equipment: exercise.equipment,
    sets: 3,
    reps: 10,
    weight: 0,
    rest_sec: 90,
    note: '',
  })
}

function openParams(dayIndex: number, itemIndex: number) {
  paramDay.value = dayIndex
  paramIndex.value = itemIndex
  paramOpen.value = true
}

function removeItem(dayIndex: number, itemIndex: number) {
  days[dayIndex].items.splice(itemIndex, 1)
}

function moveItem(dayIndex: number, itemIndex: number, delta: number) {
  const items = days[dayIndex].items
  const target = itemIndex + delta
  if (target < 0 || target >= items.length) return
  const [item] = items.splice(itemIndex, 1)
  items.splice(target, 0, item)
}

async function save() {
  if (saving.value) return
  const planName = name.value.trim()
  if (!planName) {
    error.value = '计划名不能为空'
    return
  }
  const payload = {
    name: planName,
    note: note.value.trim(),
    days: days.map((day) => ({
      name: day.name.trim() || '训练日',
      exercises: day.items.map((item) => ({
        exercise_id: item.exercise_id,
        sets: item.sets,
        reps: item.reps,
        weight: item.weight,
        rest_sec: item.rest_sec,
        note: item.note,
      })),
    })),
  }
  saving.value = true
  error.value = ''
  try {
    if (isNew.value) {
      await api.post<RoutineDetail>('/api/routines', payload)
    } else {
      await api.put<RoutineDetail>(`/api/routines/${routineId.value}`, payload)
    }
    // 保存成功后放行路由守卫，直接回列表
    saved.value = true
    store.touchRoutines()
    await router.push('/routines')
  } catch (e) {
    error.value = e instanceof Error ? e.message : '保存失败'
  } finally {
    saving.value = false
  }
}

async function removeRoutine() {
  if (!window.confirm(`删除计划「${name.value}」？历史训练记录会保留。`)) return
  try {
    await api.del(`/api/routines/${routineId.value}`)
    saved.value = true
    store.touchRoutines()
    await router.replace('/routines')
  } catch (e) {
    error.value = e instanceof Error ? e.message : '删除失败'
  }
}
</script>

<template>
  <section>
    <header class="page-head">
      <div class="page-head-left">
        <button class="back" type="button" aria-label="返回" @click="router.back()">‹</button>
        <div>
          <h1 class="title">{{ isNew ? '新建计划' : '编辑计划' }}</h1>
          <p class="subtitle">{{ days.length }} 个训练日 · {{ totalExercises }} 个动作</p>
        </div>
      </div>
    </header>

    <p v-if="loading" class="state">加载中…</p>

    <template v-else>
      <div class="form">
        <section class="form-section">
          <div class="form-group">
            <div class="field">
              <label class="field-label">计划名 <em>*</em></label>
              <input v-model="name" maxlength="60" placeholder="比如 推拉腿 / 五分化" />
            </div>
            <div class="field">
              <label class="field-label">说明</label>
              <input v-model="note" maxlength="500" placeholder="每周三练，练完跑步 20 分钟" />
            </div>
          </div>
        </section>

        <section class="form-section">
          <p class="form-section-title">训练日</p>

          <div v-for="(day, dayIndex) in days" :key="day.key" class="card day-card">
            <div class="day-head">
              <input v-model="day.name" class="day-name-input" maxlength="30" aria-label="训练日名称" />
              <span class="badge">{{ day.items.length }} 个动作</span>
              <button
                class="icon-btn icon-btn-danger"
                type="button"
                aria-label="删除训练日"
                @click="removeDay(dayIndex)"
              >
                <svg viewBox="0 0 24 24"><path d="M5 7h14M9 7V5h6v2M8 7l1 12h6l1-12" /></svg>
              </button>
            </div>

            <div v-if="day.items.length === 0" class="empty-mini" style="margin-top: 10px">
              这个训练日还没有动作，点下面「添加动作」。
            </div>

            <div
              v-for="(item, itemIndex) in day.items"
              :key="`${item.exercise_id}-${itemIndex}`"
              class="plan-item"
            >
              <button class="plan-item-main" type="button" @click="openParams(dayIndex, itemIndex)">
                <span class="plan-item-name">{{ item.name }}</span>
                <span class="plan-item-params">
                  {{ item.sets }} 组 × {{ item.reps }} 次
                  <template v-if="item.weight > 0"> · {{ fmtWeight(item.weight) }} kg</template>
                  · 休息 {{ item.rest_sec }}s
                </span>
              </button>
              <button
                class="icon-btn"
                type="button"
                aria-label="上移"
                :disabled="itemIndex === 0"
                @click="moveItem(dayIndex, itemIndex, -1)"
              >
                <svg viewBox="0 0 24 24"><path d="M6 14l6-6 6 6" /></svg>
              </button>
              <button
                class="icon-btn icon-btn-danger"
                type="button"
                aria-label="移除动作"
                @click="removeItem(dayIndex, itemIndex)"
              >
                <svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6 6 18" /></svg>
              </button>
            </div>

            <div class="add-row">
              <button class="btn" type="button" @click="openPicker(dayIndex)">+ 添加动作</button>
            </div>
          </div>

          <button class="btn btn-block" type="button" @click="addDay">+ 添加训练日</button>
        </section>
      </div>

      <p v-if="error" class="state state-error">{{ error }}</p>

      <div v-if="!isNew" class="danger-zone">
        <button class="btn btn-danger-text btn-block" type="button" @click="removeRoutine">
          删除这个计划
        </button>
      </div>
    </template>

    <div class="form-bar">
      <button class="btn" type="button" @click="router.back()">取消</button>
      <button class="btn btn-primary" type="button" :disabled="saving || loading" @click="save">
        {{ saving ? '保存中…' : '保存计划' }}
      </button>
    </div>

    <ExercisePicker
      :open="pickerOpen"
      @close="pickerOpen = false"
      @select="onPick"
    />

    <AppSheet :open="paramOpen" title="动作参数" @close="paramOpen = false">
      <template v-if="currentItem">
        <p class="panel-desc" style="margin: 0 0 12px">
          {{ currentItem.name }} · {{ currentItem.muscle || '未分类' }}
        </p>
        <div class="form-group">
          <div class="field-row">
            <div class="field field-grow">
              <label class="field-label">目标组数</label>
              <input v-model.number="currentItem.sets" type="number" min="1" max="30" inputmode="numeric" />
            </div>
            <div class="field field-grow">
              <label class="field-label">每组次数</label>
              <input v-model.number="currentItem.reps" type="number" min="1" max="200" inputmode="numeric" />
            </div>
          </div>
          <div class="field-row">
            <div class="field field-grow">
              <label class="field-label">重量 kg</label>
              <input v-model.number="currentItem.weight" type="number" min="0" max="1000" step="0.5" inputmode="decimal" />
            </div>
            <div class="field field-grow">
              <label class="field-label">组间休息 s</label>
              <input v-model.number="currentItem.rest_sec" type="number" min="0" max="600" step="15" inputmode="numeric" />
            </div>
          </div>
        </div>
        <p class="field-hint">
          重量填 0 表示自重或先不设目标，训练时再改实际重量。
        </p>
        <button class="btn btn-primary btn-block" type="button" @click="paramOpen = false">
          完成
        </button>
      </template>
    </AppSheet>
  </section>
</template>

<style scoped>
.plan-item-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
  padding: 0;
  border: none;
  background: none;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
}
</style>
