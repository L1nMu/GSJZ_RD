import { flushPromises, mount } from '@vue/test-utils'
import ElementPlus from 'element-plus'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import { makeToken } from './helpers'

vi.mock('@/api/auth', () => ({ login: vi.fn(), changePassword: vi.fn(), fetchMe: vi.fn() }))

const authApi = await import('@/api/auth')
const { ApiError } = await import('@/api/http')
const { routes } = await import('@/router/index')
const { resolveGuard } = await import('@/router/guard')
const { useAuthStore } = await import('@/stores/auth')
const LoginView = (await import('@/views/LoginView.vue')).default

async function setup(path = '/login') {
  const pinia = createPinia()
  setActivePinia(pinia)
  const router = createRouter({ history: createMemoryHistory(), routes })
  router.beforeEach((to) => resolveGuard(to, useAuthStore()))
  await router.push(path)
  const wrapper = mount(LoginView, { global: { plugins: [pinia, router, ElementPlus] } })
  return { wrapper, router }
}

async function fillAndSubmit(wrapper: Awaited<ReturnType<typeof setup>>['wrapper']) {
  await wrapper.find('input[data-test="staff-no"]').setValue('d001')
  await wrapper.find('input[data-test="password"]').setValue('Hazard@2026')
  await wrapper.find('form').trigger('submit')
  await flushPromises()
}

beforeEach(() => {
  localStorage.clear()
  vi.clearAllMocks()
})

describe('LoginView', () => {
  it('登录成功后进入首页', async () => {
    vi.mocked(authApi.login).mockResolvedValue(makeToken())
    const { wrapper, router } = await setup()
    await fillAndSubmit(wrapper)
    expect(authApi.login).toHaveBeenCalledWith('d001', 'Hazard@2026')
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/dashboard'))
  })

  it('登录成功后回到 redirect 指定的页面', async () => {
    vi.mocked(authApi.login).mockResolvedValue(makeToken())
    const { wrapper, router } = await setup('/login?redirect=/tickets')
    await fillAndSubmit(wrapper)
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/tickets'))
  })

  it('须修改初始密码时跳转修改密码页', async () => {
    vi.mocked(authApi.login).mockResolvedValue(makeToken({ must_change_password: true }))
    const { wrapper, router } = await setup()
    await fillAndSubmit(wrapper)
    await vi.waitFor(() => expect(router.currentRoute.value.name).toBe('change-password'))
  })

  it('登录失败显示后端提示', async () => {
    vi.mocked(authApi.login).mockRejectedValue(new ApiError('INVALID_CREDENTIALS', '学工号或密码错误', 401))
    const { wrapper, router } = await setup()
    await fillAndSubmit(wrapper)
    expect(wrapper.text()).toContain('学工号或密码错误')
    expect(router.currentRoute.value.name).toBe('login')
  })

  it('必填项为空时不提交', async () => {
    const { wrapper } = await setup()
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    expect(authApi.login).not.toHaveBeenCalled()
  })
})
