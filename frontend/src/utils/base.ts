/**
 * 运行环境前缀探测。
 *
 * 同一份构建产物要跑在三种入口下，路径规则完全不同：
 *
 * | 入口 | 页面 URL | 请求前缀 |
 * |---|---|---|
 * | 加载项直连 / 独立反代域名 | `/`、`/session/1` | 空 |
 * | HA ingress 面板 | `/api/hassio_ingress/<token>/...` | `/api/hassio_ingress/<token>` |
 *
 * ingress 下如果把请求写成绝对路径 `/api/sessions`，浏览器会打到 HA Core 上，
 * 拿到 404 或一段 HTML，页面看起来就是「能打开但全是空的」。
 * token 由 Supervisor 生成，容器重启后会变，只能运行时从 location.pathname 里取。
 */
export const INGRESS_PREFIX = (() => {
  const matched = location.pathname.match(/^\/api\/hassio_ingress\/[^/]+/)
  return matched ? matched[0] : ''
})()

/** 把后端返回的绝对路径转成当前入口下可用的地址；http/data/blob 原样返回。 */
export function assetUrl(path: string | null | undefined): string {
  if (!path) return ''
  if (/^(https?:|data:|blob:)/i.test(path)) return path
  const normalized = path.startsWith('/') ? path : `/${path}`
  return `${INGRESS_PREFIX}${normalized}`
}
