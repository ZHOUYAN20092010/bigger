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
import type { Exercise, Measure, RoutineDetail } from '@/types'
import { fmtWeight } from '@/utils/format'

/** 计量方式的中文名，列表行和弹层都用这一份 */
const MEASURE_LABEL: Record<Measure, string> = {
  weight: '重量 × 次数',
  time: '每组时长',
  distance: '每组距离',
}

const WEEKDAYS = [
  { value: 0, label: '不排期' },
  { value: 1, label: '周一' },
  { value: 2, label: '周二' },
  { value: 3, label: '周三' },
  { value: 4, label: '周四' },
  { value: 5, label: '周五' },
  { value: 6, label: '周六' },
  { value: 7, label: '周日' },
]

interface EditItem {
  exercise_id: number
  name: string
  muscle: string
  equipment: string
  image: string
  measure: Measure
  sets: number
  reps: number
  weight: number
  duration_sec: number
  distance_m: number
  rest_sec: number
  note: string
}

interface EditDay {
  key: number
  name: string
  /** 0 = 不排期；1~7 = 周一~周日 */
  weekday: number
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
          weekday: day.weekday || 0,
          items: day.exercises.map((item) => ({
            exercise_id: item.exercise_id,
            name: item.name,
            muscle: item.muscle,
            equipment: item.equipment,
            image: item.image || '',
            measure: item.measure || 'weight',
            sets: item.sets,
            reps: item.reps,
            weight: item.weight,
            duration_sec: item.duration_sec,
            distance_m: item.distance_m,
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
  days.push({ key: nextKey(), name: `第 ${days.length + 1} 天`, weekday: 0, items: [] })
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
  // 有氧动作默认按「时长」计：跑步机上填 20 分钟比填 20 次更接近事实。
  const measure: Measure = exercise.muscle === '有氧' ? 'time' : 'weight'
  day.items.push({
    exercise_id: exercise.id,
    name: exercise.name,
    muscle: exercise.muscle,
    equipment: exercise.equipment,
    image: exercise.image || '',
    measure,
    sets: 3,
    reps: measure === 'weight' ? 10 : 0,
    weight: 0,
    duration_sec: measure === 'time' ? 600 : 0,
    distance_m: 0,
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

/** 秒 → 「10 分」/「45 秒」；列表行空间小，不写 00:10:00 */
function fmtSecs(value: number): string {
  if (!value) return '—'
  if (value >= 60 && value % 60 === 0) return `${value / 60} 分`
  return `${value} 秒`
}

/** 米 → 「2 km」/「800 m」 */
function fmtDist(value: number): string {
  if (!value) return '—'
  if (value >= 1000) return `${Number((value / 1000).toFixed(2))} km`
  return `${value} m`
}

/** 切换计量方式时把另外两种清零，免得统计读到残留值 */
function setMeasure(item: EditItem, measure: Measure) {
  item.measure = measure
  if (measure === 'weight') {
    item.duration_sec = 0
    item.distance_m = 0
    if (!item.reps) item.reps = 10
  } else if (measure === 'time') {
    item.reps = 0
    item.weight = 0
    item.distance_m = 0
    if (!item.duration_sec) item.duration_sec = 600
  } else {
    item.reps = 0
    item.weight = 0
    item.duration_sec = 0
  }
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
      weekday: day.weekday,
      exercises: day.items.map((item) => ({
        exercise_id: item.exercise_id,
        measure: item.measure,
        sets: item.sets,
        reps: item.reps,
        weight: item.weight,
        duration_sec: item.duration_sec,
        distance_m: item.distance_m,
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

            <!-- 排期：绑到星期几，日历和首页的「今天该练」都靠它 -->
            <label class="day-weekday">
              <span>排在</span>
              <select v-model.number="day.weekday" :aria-label="`${day.name} 排期`">
                <option v-for="w in WEEKDAYS" :key="w.value" :value="w.value">{{ w.label }}</option>
              </select>
            </label>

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
                  <template v-if="item.measure === 'time'">
                    {{ item.sets }} 组 × {{ fmtSecs(item.duration_sec) }}
                  </template>
                  <template v-else-if="item.measure === 'distance'">
                    {{ item.sets }} 组 × {{ fmtDist(item.distance_m) }}
                  </template>
                  <template v-else>
                    {{ item.sets }} 组 × {{ item.reps }} 次
                    <template v-if="item.weight > 0"> · {{ fmtWeight(item.weight) }} kg</template>
                  </template>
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

        <!-- 计量方式三选一：力量动作按重量，核心静态按秒，有氧按距离 -->
        <div class="chips" style="margin-bottom: 12px">
          <button
            v-for="(label, key) in MEASURE_LABEL"
            :key="key"
            class="chip chip-sm"
            :class="{ 'is-active': currentItem.measure === key }"
            type="button"
            @click="setMeasure(currentItem, key)"
          >
            {{ label }}
          </button>
        </div>

        <div class="form-group">
          <div class="field-row">
            <div class="field field-grow">
              <label class="field-label">目标组数</label>
              <input v-model.number="currentItem.sets" type="number" min="1" max="30" inputmode="numeric" />
            </div>
            <div v-if="currentItem.measure === 'weight'" class="field field-grow">
              <label class="field-label">每组次数</label>
              <input v-model.number="currentItem.reps" type="number" min="1" max="200" inputmode="numeric" />
            </div>
            <div v-else-if="currentItem.measure === 'time'" class="field field-grow">
              <label class="field-label">每组时长 秒</label>
              <input v-model.number="currentItem.duration_sec" type="number" min="0" max="7200" step="15" inputmode="numeric" />
            </div>
            <div v-else class="field field-grow">
              <label class="field-label">每组距离 米</label>
              <input v-model.number="currentItem.distance_m" type="number" min="0" max="100000" step="100" inputmode="numeric" />
            </div>
          </div>
          <div class="field-row">
            <div v-if="currentItem.measure === 'weight'" class="field field-grow">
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
          <template v-if="currentItem.measure === 'weight'">
            重量填 0 表示自重或先不设目标，训练时再改实际重量。
          </template>
          <template v-else-if="currentItem.measure === 'time'">
            按秒填，1800 = 30 分钟。训练时可以直接改实际完成时长。
          </template>
          <template v-else>
            按米填，2000 = 2 km。划船机、跑步机这类按距离记更直观。
          </template>
        </p>
        <button class="btn btn-primary btn-block" type="button" @click="paramOpen = false">
          完成
        </button>
      </template>
    </AppSheet>
  </section>
</template>

<style scoped>
/* 排期单独一行：和名称挤在一行时，窄屏上 select 会把名称输入压成一小截 */
.day-weekday {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 8px;
  color: var(--text-2);
  font-size: 0.8125rem;
}

.day-weekday select {
  padding: 5px 10px;
  border: none;
  border-radius: 9px;
  background: var(--fill);
  color: var(--text);
  font: inherit;
  font-size: 0.8125rem;
}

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
