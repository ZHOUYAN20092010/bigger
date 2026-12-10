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
 * PWA 只在「有自己的域名/端口」时注册。
 * ingress 的 scope 带临时 token，容器一重启 token 就变，缓存会全部失效；
 * HA App 的 WebView 对 SW 支持也不一致。ingress 里本来也不需要离线能力。
 */
if (!INGRESS_PREFIX) {
  registerSW({ immediate: true })
}
