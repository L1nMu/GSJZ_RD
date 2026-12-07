import type { RouteLocationRaw, RouteMeta, RouteRecordNameGeneric } from 'vue-router'

import type { Role } from '@/api/types'

import { homePath } from './menu'

/** 守卫只用到目标路由的这几个字段 */
export interface GuardTarget {
  name?: RouteRecordNameGeneric | null
  path: string
  fullPath: string
  meta: RouteMeta
}

export interface GuardAuth {
  isLoggedIn: boolean
  mustChangePassword: boolean
  roles: readonly Role[]
  hasAnyRole: (roles: readonly Role[] | undefined) => boolean
}

/**
 * 路由守卫（纯函数，便于测试）。返回 true 放行，否则返回要跳转的位置。
 * 1. 公开页面（meta.public）直接放行；已登录访问登录页时回首页
 * 2. 未登录 → 登录页（带 redirect）
 * 3. 须修改初始密码 → 修改密码页
 * 4. 角色不符 → 无权限页
 */
export function resolveGuard(to: GuardTarget, auth: GuardAuth): true | RouteLocationRaw {
  if (to.meta.public) {
    if (to.name === 'login' && auth.isLoggedIn && !auth.mustChangePassword) {
      return homePath(auth.roles)
    }
    return true
  }
  if (!auth.isLoggedIn) {
    return { name: 'login', query: to.fullPath !== '/' ? { redirect: to.fullPath } : {} }
  }
  if (auth.mustChangePassword && to.name !== 'change-password') {
    return { name: 'change-password' }
  }
  if (to.path === '/') return homePath(auth.roles)
  if (!auth.hasAnyRole(to.meta.roles as Role[] | undefined)) {
    return { name: 'forbidden' }
  }
  return true
}
