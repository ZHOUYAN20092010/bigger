/**
 * 路由表。五个一级路由对应底部五个 tab。
 *
 * 【加一个页面】
 * 1. 在 src/views/ 下建 XxxView.vue；
 * 2. 在 routes 里加一条（照着现有的懒加载写法）；
 * 3. 需要底部入口的话，再去 components/TabBar.vue 的 tabs 里加一项。
 */
import { createRouter, createWebHistory } from 'vue-router'

import { INGRESS_PREFIX } from '@/utils/base'

const router = createRouter({
  // ingress 面板下页面前缀是 /api/hassio_ingress/<token>，
  // 路由 base 必须跟着走，否则点一下 tab 就跳到 HA Core 的路径上去了。
  history: createWebHistory(INGRESS_PREFIX || '/'),
  routes: [
    {
      path: '/',
      name: 'home',
      component: () => import('@/views/HomeView.vue'),
      meta: { title: '今日' },
    },
    {
      path: '/routines',
      name: 'routines',
      component: () => import('@/views/RoutinesView.vue'),
      meta: { title: '计划' },
    },
    {
      path: '/history',
      name: 'history',
      component: () => import('@/views/HistoryView.vue'),
      meta: { title: '记录' },
    },
    {
      path: '/stats',
      name: 'stats',
      component: () => import('@/views/StatsView.vue'),
      meta: { title: '统计' },
    },
    {
      path: '/settings',
      name: 'settings',
      component: () => import('@/views/SettingsView.vue'),
      meta: { title: '我的' },
    },
    // 计划编辑：新建和编辑共用一个组件，靠路径上有没有 id 区分
    {
      path: '/routine/new',
      name: 'routine-new',
      component: () => import('@/views/RoutineEditView.vue'),
      meta: { title: '新建计划', hideTab: true },
    },
    {
      path: '/routine/:id',
      name: 'routine-edit',
      component: () => import('@/views/RoutineEditView.vue'),
      meta: { title: '编辑计划', hideTab: true },
    },
    // 训练页：/session/new?day_id=3 直接在页面里开一次训练，成功后 replace 成 /session/:id
    {
      path: '/session/new',
      name: 'session-new',
      component: () => import('@/views/SessionView.vue'),
      meta: { title: '训练中', hideTab: true },
    },
    {
      path: '/session/:id',
      name: 'session',
      component: () => import('@/views/SessionView.vue'),
      meta: { title: '训练', hideTab: true },
    },
    {
      path: '/exercises',
      name: 'exercises',
      component: () => import('@/views/ExercisesView.vue'),
      meta: { title: '动作库' },
    },
    {
      path: '/body',
      name: 'body',
      component: () => import('@/views/BodyView.vue'),
      meta: { title: '身体数据' },
    },
    // 下面三页对应 wger 的日历 / 照片日志 / 饮食记录。
    // 手机底部只放五个一级入口，它们从首页和「我的」点进去，桌面侧栏也有直连。
    {
      path: '/calendar',
      name: 'calendar',
      component: () => import('@/views/CalendarView.vue'),
      meta: { title: '训练日历' },
    },
    {
      path: '/photos',
      name: 'photos',
      component: () => import('@/views/PhotosView.vue'),
      meta: { title: '进度照片' },
    },
    {
      path: '/nutrition',
      name: 'nutrition',
      component: () => import('@/views/NutritionView.vue'),
      meta: { title: '饮食记录' },
    },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
  scrollBehavior: () => ({ top: 0 }),
})

router.afterEach((to) => {
  const title = to.meta.title as string | undefined
  document.title = title ? `${title} · 我的奋斗` : '我的奋斗'
})

export default router
