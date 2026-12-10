/** 展示层格式化。日期口径与后端一致：一律本地日期，不用 toISOString()。 */

export function todayISO(): string {
  const d = new Date()
  const m = `${d.getMonth() + 1}`.padStart(2, '0')
  const day = `${d.getDate()}`.padStart(2, '0')
  return `${d.getFullYear()}-${m}-${day}`
}

/** '2026-12-09' → '12月9日'；非今年带上年份 */
export function fmtDate(iso: string): string {
  if (!iso) return ''
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number)
  if (!y || !m || !d) return iso
  const now = new Date().getFullYear()
  return y === now ? `${m}月${d}日` : `${y}年${m}月${d}日`
}

export function weekdayCN(iso: string): string {
  if (!iso) return ''
  const names = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']
  const date = new Date(`${iso.slice(0, 10)}T00:00:00`)
  return Number.isNaN(date.getTime()) ? '' : names[date.getDay()]
}

/** ISO 时间戳 → 'HH:MM' */
export function fmtTime(iso: string): string {
  if (!iso || iso.length < 16) return ''
  return iso.slice(11, 16)
}

/** 所有重量：整数不带小数点，小数保留一位 */
export function fmtWeight(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  const num = Number(value)
  if (!Number.isFinite(num)) return '—'
  return Number.isInteger(num) ? String(num) : num.toFixed(1)
}

/** 容量 / 吨位：过千加千分位，上万用 t */
export function fmtVolume(value: number | null | undefined): string {
  const num = Number(value || 0)
  if (num >= 10000) return `${(num / 1000).toFixed(1)}t`
  return Math.round(num).toLocaleString('zh-CN')
}

export function fmtDuration(minutes: number): string {
  if (!minutes || minutes < 1) return '—'
  if (minutes < 60) return `${minutes} 分钟`
  const h = Math.floor(minutes / 60)
  const m = minutes % 60
  return m ? `${h} 小时 ${m} 分` : `${h} 小时`
}

/** 训练中的计时：秒 → 00:00 / 1:02:03 */
export function fmtClock(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds))
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  const s = total % 60
  const mm = `${m}`.padStart(2, '0')
  const ss = `${s}`.padStart(2, '0')
  return h > 0 ? `${h}:${mm}:${ss}` : `${mm}:${ss}`
}

/** 相对日期：今天 / 昨天 / 3 天前 / 12月1日 */
export function relativeDay(iso: string): string {
  if (!iso) return ''
  const target = new Date(`${iso.slice(0, 10)}T00:00:00`).getTime()
  const today = new Date(`${todayISO()}T00:00:00`).getTime()
  const diff = Math.round((today - target) / 86_400_000)
  if (diff === 0) return '今天'
  if (diff === 1) return '昨天'
  if (diff === 2) return '前天'
  if (diff > 2 && diff < 7) return `${diff} 天前`
  return fmtDate(iso)
}
