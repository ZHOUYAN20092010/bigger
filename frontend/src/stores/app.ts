/**
 * 全局缓存：动作库、计划、首屏统计。
 *
 * 为什么放 store：动作选择器（训练中、计划编辑）在很多页面弹出，
 * 每次都重新拉一遍列表既慢又容易在弱网下转圈。数据变动的地方调 touch*() 失效。
 */
import { defineStore } from 'pinia'
import { ref } from 'vue'

import { api } from '@/api/client'
import type { Exercise, ExerciseList, Routine, Stats } from '@/types'

export const useAppStore = defineStore('app', () => {
  const exercises = ref<Exercise[]>([])
  const muscles = ref<string[]>([])
  const equipments = ref<string[]>([])
  const routines = ref<Routine[]>([])
  const stats = ref<Stats | null>(null)

  const exercisesLoaded = ref(false)
  const routinesLoaded = ref(false)

  async function fetchExercises(force = false) {
    if (exercisesLoaded.value && !force) return
    const data = await api.get<ExerciseList>('/api/exercises')
    exercises.value = data.exercises
    muscles.value = data.muscles
    equipments.value = data.equipments
    exercisesLoaded.value = true
  }

  async function fetchRoutines(force = false) {
    if (routinesLoaded.value && !force) return
    const data = await api.get<{ routines: Routine[] }>('/api/routines')
    routines.value = data.routines
    routinesLoaded.value = true
  }

  async function fetchStats() {
    stats.value = await api.get<Stats>('/api/stats')
  }

  function touchExercises() {
    exercisesLoaded.value = false
  }

  function touchRoutines() {
    routinesLoaded.value = false
  }

  function exerciseName(id: number): string {
    return exercises.value.find((e) => e.id === id)?.name || `动作 ${id}`
  }

  return {
    exercises,
    muscles,
    equipments,
    routines,
    stats,
    fetchExercises,
    fetchRoutines,
    fetchStats,
    touchExercises,
    touchRoutines,
    exerciseName,
  }
})
