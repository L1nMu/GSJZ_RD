import { describe, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import type { Role } from '@/api/types'
import { resolveGuard, type GuardAuth } from '@/router/guard'
import { routes } from '@/router/index'

const router = createRouter({ history: createMemoryHistory(), routes })
const to = (path: string) => router.resolve(path)

function auth(opts: { loggedIn?: boolean; mustChange?: boolean; roles?: Role[] } = {}): GuardAuth {
  const roles = opts.roles ?? ['dispatcher', 'reporter']
  return {
    isLoggedIn: opts.loggedIn ?? true,
    mustChangePassword: opts.mustChange ?? false,
    roles,
    hasAnyRole: (wanted) => !wanted?.length || wanted.some((r) => roles.includes(r)),
  }
}

describe('resolveGuard', () => {
  it('未登录访问受保护页面 → 登录页并记录 redirect', () => {
    expect(resolveGuard(to('/tickets'), auth({ loggedIn: false }))).toEqual({
      name: 'login',
      query: { redirect: '/tickets' },
    })
    expect(resolveGuard(to('/'), auth({ loggedIn: false }))).toEqual({ name: 'login', query: {} })
  })

  it('登录页和 404 是公开页面', () => {
    expect(resolveGuard(to('/login'), auth({ loggedIn: false }))).toBe(true)
    expect(resolveGuard(to('/no/such/page'), auth({ loggedIn: false }))).toBe(true)
  })

  it('已登录访问登录页 → 回首页', () => {
    expect(resolveGuard(to('/login'), auth())).toBe('/dashboard')
  })

  it('须修改初始密码时只能去修改密码页', () => {
    const a = auth({ mustChange: true })
    expect(resolveGuard(to('/tickets'), a)).toEqual({ name: 'change-password' })
    expect(resolveGuard(to('/change-password'), a)).toBe(true)
    // 登录页不会把须改密的用户送回首页
    expect(resolveGuard(to('/login'), a)).toBe(true)
  })

  it('根路径按角色跳转到第一个可见菜单', () => {
    expect(resolveGuard(to('/'), auth({ roles: ['dispatcher'] }))).toBe('/dashboard')
    expect(resolveGuard(to('/'), auth({ roles: ['admin'] }))).toBe('/dashboard')
  })

  it('角色不符 → 无权限页', () => {
    const dispatcher = auth({ roles: ['dispatcher', 'reporter'] })
    expect(resolveGuard(to('/tickets'), dispatcher)).toBe(true)
    expect(resolveGuard(to('/users'), dispatcher)).toEqual({ name: 'forbidden' })
    expect(resolveGuard(to('/config/departments'), dispatcher)).toEqual({ name: 'forbidden' })
    expect(resolveGuard(to('/users'), auth({ roles: ['admin'] }))).toBe(true)
  })

  it('修改密码、无权限页不限角色', () => {
    const a = auth({ roles: ['reporter'] })
    expect(resolveGuard(to('/change-password'), a)).toBe(true)
    expect(resolveGuard(to('/forbidden'), a)).toBe(true)
  })
})
