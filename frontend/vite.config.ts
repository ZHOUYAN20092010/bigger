import { fileURLToPath, URL } from 'node:url'

import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

// https://vite.dev/config/
export default defineConfig({
  // 资源用相对路径（./assets/xxx.js），配合 index.html 里的 <base href="/">
  // 同一份产物才能同时跑在「根路径直连」和「/api/hassio_ingress/<token>/」下。
  // 只写 '/' 的话，ingress 里会去 HA Core 根下找资源，直接白屏。
  base: './',
  plugins: [
    vue(),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['icon.svg'],
      // 注册改成手动（src/main.ts）：ingress 面板里不注册 SW。
      // ingress 的 scope 带临时 token，容器一重启 token 就变，
      // 旧的离线缓存会全部失效，还会和 HA 自己的缓存打架。
      injectRegister: false,
      manifest: {
        name: '我的奋斗 · 训练日志',
        short_name: '我的奋斗',
        description: '力量训练计划与记录',
        lang: 'zh-CN',
        theme_color: '#000000',
        background_color: '#000000',
        display: 'standalone',
        orientation: 'any',
        // 相对值：manifest 本身在 ingress 前缀下时，'./' 才会解析成那个前缀
        start_url: './',
        scope: './',
        icons: [
          {
            src: 'icon.svg',
            sizes: 'any',
            type: 'image/svg+xml',
            purpose: 'any',
          },
        ],
      },
      workbox: {
        globPatterns: ['**/*.{js,css,html,svg,png,ico,woff2}'],
        navigateFallback: 'index.html',
        cleanupOutdatedCaches: true,
      },
    }),
  ],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    host: true,
    port: 5174,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8102',
        changeOrigin: true,
      },
    },
  },
})
