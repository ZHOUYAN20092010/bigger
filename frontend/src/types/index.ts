/**
 * 跨端类型定义。后端字段是 snake_case，这里保持一致，不做驼峰转换——
 * 少一层映射就少一类「接口改了前端没跟上」的 bug。
 */

export type Muscle = '胸' | '背' | '腿' | '肩' | '手臂' | '核心' | '有氧'
export type Equipment = '杠铃' | '哑铃' | '器械' | '自重' | '弹力带' | '壶铃' | '其他'

/** 动作计量方式：重量×次数 / 每组时长 / 每组距离 */
export type Measure = 'weight' | 'time' | 'distance'

export interface Exercise {
  id: number
  name: string
  muscle: string
  equipment: string
  note: string
  /** 示意图文件名（/media 下），空 = 没传 */
  image: string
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

export interface RoutineDay {
  id: number
  name: string
  /** 0 = 不排期，1~7 = 周一~周日 */
  weekday: number
  sort: number
  exercises: PlanItem[]
  exercise_count: number
}

export interface RoutineDayLite {
  id: number
  name: string
  weekday: number
  sort: number
  /** 这个训练日自己的动作数（不是计划总数） */
  exercise_count: number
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
  duration_sec: number
  distance_m: number
  done: boolean
}

/** 加重建议：上次同训练日全达标才给 */
export interface ProgressionHint {
  from_weight: number
  suggest_weight: number
  reason: string
  prev_day: string
}

export interface SessionExercise {
  exercise_id: number
  name: string
  muscle: string
  equipment: string
  image: string
  rest_sec: number
  sets: WorkSet[]
  volume: number
  top_weight: number
  done_count: number
  recorded_count: number
  /** 只在「正在练」时返回 */
  progression?: ProgressionHint | null
}

export interface SessionSummary {
  id: number
  routine_id: number
  day_id: number
  name: string
  started_at: string
  finished_at: string
  note: string
  /** 主观强度 1~10，0 = 没评 */
  rpe: number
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
  /** 平均主观强度，只统计评过的训练 */
  avg_rpe: number
  series: ReportPoint[]
  muscles: MuscleSlice[]
  prs: PrRow[]
  lifetime_sessions: number
  lifetime_volume: number
}

/** 日历里的一天 */
export interface CalendarSession {
  id: number
  name: string
  started_at: string
  finished_at: string
  finished: boolean
  volume: number
  set_count: number
  duration_min: number
  rpe: number
}

export interface CalendarPlan {
  day_id: number
  day_name: string
  routine_id: number
  routine_name: string
  exercise_count: number
}

export interface CalendarDay {
  day: string
  /** 1 = 周一 … 7 = 周日 */
  weekday: number
  sessions: CalendarSession[]
  planned: CalendarPlan[]
  photos: number
}

export interface CalendarResult {
  start: string
  end: string
  today: string
  weekday: number
  days: CalendarDay[]
  today_plan: CalendarPlan[]
  today_sessions: CalendarSession[]
  totals: {
    sessions: number
    training_days: number
    volume: number
    sets: number
    planned_days: number
    avg_rpe: number
  }
}

/** 进度照片 */
export interface ProgressPhoto {
  id: number
  day: string
  pose: string
  file: string
  note: string
  created_at: string
}

/** 饮食记录：一条 = 一次吃的东西 */
export interface NutritionEntry {
  id: number
  day: string
  name: string
  kcal: number
  protein: number
  carb: number
  fat: number
  created_at: string
}

export interface NutritionTotals {
  kcal: number
  protein: number
  carb: number
  fat: number
}

export interface FoodPreset {
  id: number
  name: string
  kcal: number
  protein: number
  carb: number
  fat: number
  sort: number
  created_at: string
}

export interface NutritionDay {
  day: string
  entries: NutritionEntry[]
  totals: NutritionTotals
  goals: { kcal: number; protein: number }
  presets: FoodPreset[]
}

export interface NutritionPoint extends NutritionTotals {
  day: string
}

export interface NutritionReport {
  days: number
  start: string
  end: string
  logged_days: number
  series: NutritionPoint[]
  avg: NutritionTotals
  goals: { kcal: number; protein: number }
}
