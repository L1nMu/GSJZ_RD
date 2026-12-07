import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'

import type { Role } from '@/api/types'
import AdminLayout from '@/layouts/AdminLayout.vue'
import { useAuthStore } from '@/stores/auth'

import { resolveGuard } from './guard'

declare module 'vue-router' {
  interface RouteMeta {
    title?: string
    public?: boolean
    roles?: Role[]
  }
}

const DISPATCH: Role[] = ['dispatcher', 'admin']
const ADMIN_ONLY: Role[] = ['admin']
const Placeholder = () => import('@/views/PlaceholderView.vue')

export const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/LoginView.vue'),
    meta: { public: true, title: '登录' },
  },
  {
    path: '/',
    component: AdminLayout,
    children: [
      {
        path: 'change-password',
        name: 'change-password',
        component: () => import('@/views/ChangePasswordView.vue'),
        meta: { title: '修改密码' },
      },
      { path: 'dashboard', name: 'dashboard', component: Placeholder, meta: { title: '工作台', roles: DISPATCH } },
      { path: 'tickets', name: 'tickets', component: Placeholder, meta: { title: '工单台账', roles: DISPATCH } },
      {
        path: 'config/departments',
        name: 'departments',
        component: Placeholder,
        meta: { title: '部门管理', roles: ADMIN_ONLY },
      },
      {
        path: 'config/buildings',
        name: 'buildings',
        component: Placeholder,
        meta: { title: '楼栋楼层', roles: ADMIN_ONLY },
      },
      {
        path: 'config/categories',
        name: 'categories',
        component: Placeholder,
        meta: { title: '隐患类型', roles: ADMIN_ONLY },
      },
      {
        path: 'config/settings',
        name: 'settings',
        component: Placeholder,
        meta: { title: '系统参数', roles: ADMIN_ONLY },
      },
      { path: 'users', name: 'users', component: Placeholder, meta: { title: '用户与权限', roles: ADMIN_ONLY } },
      {
        path: 'audit-logs',
        name: 'audit-logs',
        component: Placeholder,
        meta: { title: '操作日志', roles: ADMIN_ONLY },
      },
      {
        path: 'forbidden',
        name: 'forbidden',
        component: () => import('@/views/ForbiddenView.vue'),
        meta: { title: '无权限' },
      },
    ],
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('@/views/NotFoundView.vue'),
    meta: { public: true, title: '页面不存在' },
  },
]

export function createAppRouter(base = import.meta.env.BASE_URL) {
  const router = createRouter({ history: createWebHistory(base), routes })
  router.beforeEach((to) => resolveGuard(to, useAuthStore()))
  router.afterEach((to) => {
    document.title = to.meta.title ? `${to.meta.title} · 隐患处置管理端` : '隐患处置管理端'
  })
  return router
}
