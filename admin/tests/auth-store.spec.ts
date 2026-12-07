import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { makeToken, makeUser } from './helpers'

vi.mock('@/api/auth', () => ({
  login: vi.fn(),
  changePassword: vi.fn(),
  fetchMe: vi.fn(),
}))

const authApi = await import('@/api/auth')
const { useAuthStore } = await import('@/stores/auth')

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  vi.clearAllMocks()
})

describe('auth store', () => {
  it('登录后保存凭证，刷新页面后恢复', async () => {
    vi.mocked(authApi.login).mockResolvedValue(makeToken())
    const store = useAuthStore()
    expect(store.isLoggedIn).toBe(false)
    await store.login('d001', 'pw')
    expect(authApi.login).toHaveBeenCalledWith('d001', 'pw')
    expect(store.isLoggedIn).toBe(true)
    expect(store.token).toBe('tok-1')

    setActivePinia(createPinia()) // 模拟刷新
    const restored = useAuthStore()
    expect(restored.isLoggedIn).toBe(true)
    expect(restored.user?.name).toBe('调度员甲')
  })

  it('退出登录清除本地数据', async () => {
    vi.mocked(authApi.login).mockResolvedValue(makeToken())
    const store = useAuthStore()
    await store.login('d001', 'pw')
    store.logout()
    expect(store.isLoggedIn).toBe(false)
    expect(localStorage.length).toBe(0)
  })

  it('修改密码后替换为新凭证并解除改密要求', async () => {
    vi.mocked(authApi.login).mockResolvedValue(makeToken({ must_change_password: true }))
    vi.mocked(authApi.changePassword).mockResolvedValue(makeToken({}, 'tok-2'))
    const store = useAuthStore()
    await store.login('d001', 'pw')
    expect(store.mustChangePassword).toBe(true)
    await store.changePassword('pw', 'NewPass2026')
    expect(store.token).toBe('tok-2')
    expect(store.mustChangePassword).toBe(false)
  })

  it('hasAnyRole', async () => {
    vi.mocked(authApi.login).mockResolvedValue(makeToken({ roles: ['admin'] }))
    const store = useAuthStore()
    await store.login('a001', 'pw')
    expect(store.hasAnyRole(['admin'])).toBe(true)
    expect(store.hasAnyRole(['dispatcher'])).toBe(false)
    expect(store.hasAnyRole(undefined)).toBe(true)
  })

  it('refreshUser 更新用户信息', async () => {
    vi.mocked(authApi.login).mockResolvedValue(makeToken())
    vi.mocked(authApi.fetchMe).mockResolvedValue(makeUser({ name: '新名字' }))
    const store = useAuthStore()
    await store.login('d001', 'pw')
    await store.refreshUser()
    expect(store.user?.name).toBe('新名字')
  })

  it('本地数据损坏时视为未登录', () => {
    localStorage.setItem('hazard-admin-auth', '{not json')
    expect(useAuthStore().isLoggedIn).toBe(false)
  })
})
