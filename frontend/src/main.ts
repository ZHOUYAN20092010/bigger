/**
 * 应用入口：装 Pinia、装 Router、按运行环境决定要不要注册 Service Worker。
 */
import { createPinia } from 'pinia'
import { createApp } from 'vue'
import { registerSW } from 'virtual:pwa-register'

import App from './App.vue'
import router from './router'
import { INGRESS_PREFIX } from './utils/base'
import './style.css'

const app = createApp(App)

app.use(createPinia())
app.use(router)
app.mount('#app')

/**
 * 是否嵌在 HA 的 ingress 面板（iframe）里。
 *
 * 页面套在 iframe 里时不占用顶部安全区：HA ingress 侧栏面板、仪表盘 iframe
 * 卡片里，状态栏和 HA 顶栏已经由外层让开；但 iOS 在 iframe 里仍会把
 * env(safe-area-inset-top) 报成刘海高度（约 59px），照着留白顶部会多出
 * 一大块空白。打上 is-embedded 后 style.css 把 --safe-top 按 0 处理；
 * 普通浏览器直开（顶层页面）不受影响。
 */
if (window.self !== window.top) {
  document.documentElement.classList.add('is-embedded')
}

/**
 * PWA 只在「有自己的域名/端口」时注册。
 * ingress 的 scope 带临时 token，容器一重启 token 就变，缓存会全部失效；
 * HA App 的 WebView 对 SW 支持也不一致。ingress 里本来也不需要离线能力。
 */
if (!INGRESS_PREFIX) {
  registerSW({ immediate: true })
}
