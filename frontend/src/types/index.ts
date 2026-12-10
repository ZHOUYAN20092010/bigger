/**
 * 跨端类型定义。后端字段是 snake_case，这里保持一致，不做驼峰转换——
 * 少一层映射就少一类「接口改了前端没跟上」的 bug。
 */

export type Muscle = '胸' | '背' | '腿' | '肩' | '手臂' | '核心' | '有氧'
export type Equipment = '杠铃' | '哑铃' | '器械' | '自重' | '弹力带' | '壶铃' | '其他'

export interface Exercise {
  id: number
  name: string
  muscle: string
  equipment: string
  note: string
  is_preset: number
  created_at: string
}

export interface ExerciseList {
  exercises: Exercise[]
  muscles: Muscle[]
  equipments: Equipment[]
}

/** 计划里的动作安排（模板） */
export interface PlanItem {
  id: number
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

export interface RoutineDay {
  id: number
  name: string
  sort: number
  exercises: PlanItem[]
  exercise_count: number
}

export interface RoutineDayLite {
  id: number
  name: string
  sort: number
}

export interface Routine {
  id: number
  name: string
  note: string
  sort: number
  created_at: string
  updated_at: string
  day_count: number
  exercise_count: number
  days: RoutineDayLite[]
}

export interface RoutineDetail extends Omit<Routine, 'days'> {
  days: RoutineDay[]
}

/** 一组实际记录 */
export interface WorkSet {
  id: number
  set_index: number
  weight: number
  reps: number
  done: boolean
}

export interface SessionExercise {
  exercise_id: number
  name: string
  muscle: string
  equipment: string
  rest_sec: number
  sets: WorkSet[]
  volume: number
  top_weight: number
  done_count: number
}

export interface SessionSummary {
  id: number
  routine_id: number
  day_id: number
  name: string
  started_at: string
  finished_at: string
  note: string
  set_count: number
  volume: number
  exercise_count: number
  finished: boolean
  duration_min: number
}

export interface SessionDetail extends SessionSummary {
  exercises: SessionExercise[]
}

export interface BodyMetric {
  id: number
  day: string
  weight: number
  body_fat: number
  waist: number
  chest: number
  arm: number
  thigh: number
  note: string
  created_at: string
  updated_at: string
}

export interface Stats {
  week_workouts: number
  week_goal: number
  week_volume: number
  streak: number
  total_sessions: number
  total_volume: number
  total_sets: number
  weight: number | null
  weight_day: string
  weight_change: number | null
  last_training_day: string
  days_since_training: number | null
  active_session_id: number
  active_session_name: string
  today: string
}

export interface ReportPoint {
  day: string
  volume: number
}

export interface MuscleSlice {
  muscle: string
  sets: number
  volume: number
}

export interface PrRow {
  exercise_id: number
  name: string
  muscle: string
  max_weight: number
  best_1rm: number
  max_reps: number
  last_day: string
}

export interface Report {
  days: number
  start: string
  end: string
  session_count: number
  total_volume: number
  total_sets: number
  avg_duration_min: number
  series: ReportPoint[]
  muscles: MuscleSlice[]
  prs: PrRow[]
  lifetime_sessions: number
  lifetime_volume: number
}
