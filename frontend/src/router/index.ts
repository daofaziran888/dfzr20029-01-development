import { createRouter, createWebHistory } from 'vue-router'

import WorkbenchView from '@/views/WorkbenchView.vue'
import Overview from '@/views/Overview.vue'

// 根地址是轻量研判入口（public/desk）。完整工作台只从 workbench.html 加载，
// 旧书签 /source 等模块路径仍能打开同一模块，刷新时地址栏保持不变。
const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
