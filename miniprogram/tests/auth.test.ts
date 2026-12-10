import { describe, expect, it, vi } from 'vitest'

import { errorResp, makeUser, tokenResp } from './fixtures'
import { fakeUni, pageStack, server, storage, type FakeRequest } from './setup'

const load = () => import('@/stores/auth')

/** 模拟后端：openid 是否已绑定、登录凭证是否有效 */
function backend(opts: { bound: boolean; user?: ReturnType<typeof makeUser>; valid?: (token: string) => boolean }) {
  let issued = 0
  const user = opts.user ?? makeUser()
  server.handle((req: FakeRequest) => {
    if (req.path === '/api/mp/auth/login') {
      if (!opts.bound) return { statusCode: 200, data: { bound: false, bind_token: `bind-${++issued}` } }
      return { statusCode: 200, data: { bound: true, ...tokenResp(`tok-${++issued}`, user) } }
    }
    const token = req.header.Authorization?.replace('Bearer ', '') ?? ''
    if (opts.valid && !opts.valid(token)) return errorResp(401, 'TOKEN_EXPIRED')
    if (req.path === '/api/mp/me') return { statusCode: 200, data: user }
    return { statusCode: 404, data: {} }
  })
}

describe('启动自动登录', () => {
  it('未绑定：保存绑定凭证并跳到绑定页（开发版用固定模拟 code）', async () => {
    backend({ bound: false })
    const auth = await load()
    await auth.bootstrap()
    expect(server.requests[0].data).toEqual({ code: 'mock:devtools' })
    expect(auth.state.bindToken).toBe('bind-1')
    expect(auth.state.token).toBeNull()
    expect(fakeUni().reLaunch).toHaveBeenCalledWith({ url: '/pages/bind/index' })
  })

  it('已绑定：保存凭证到本地，不跳转', async () => {
    backend({ bound: true })
    const auth = await load()
    await auth.bootstrap()
    expect(auth.state.token).toBe('tok-1')
    expect(storage.get(auth.STORAGE_KEY)).toMatchObject({ token: 'tok-1', user: { staff_no: '2024001' } })
    expect(fakeUni().reLaunch).not.toHaveBeenCalled()
  })

  it('本地已有凭证时直接使用，不再请求登录', async () => {
    const auth = await load()
    storage.set(auth.STORAGE_KEY, { token: 'saved', user: makeUser() })
    await auth.bootstrap()
    expect(auth.state.token).toBe('saved')
    expect(server.requests).toHaveLength(0)
  })

  it('仍是初始密码时强制跳到改密码页', async () => {
    backend({ bound: true, user: makeUser({ must_change_password: true }) })
    const auth = await load()
    await auth.bootstrap()
    expect(fakeUni().reLaunch).toHaveBeenCalledWith({ url: '/pages/change-password/index?force=1' })
  })

  it('并发触发登录时只请求一次', async () => {
    backend({ bound: true })
    const auth = await load()
    const results = await Promise.all([auth.login(), auth.login(), auth.login()])
    expect(results).toEqual(['bound', 'bound', 'bound'])
    expect(server.paths()).toEqual(['POST /api/mp/auth/login'])
  })

  it('关闭模拟登录时使用真实 wx.login 的 code', async () => {
    vi.doMock('@/config', () => ({ config: { apiBase: 'http://localhost:8000', mockLoginId: '' } }))
    backend({ bound: true })
    const auth = await load()
    await auth.login()
    expect(fakeUni().login).toHaveBeenCalledOnce()
    expect(server.requests[0].data).toEqual({ code: 'real-wx-code' })
    vi.doUnmock('@/config')
  })
})

describe('凭证失效自动恢复', () => {
  it('凭证过期：业务请求自动重新登录并重试', async () => {
    backend({ bound: true, valid: (t) => t !== 'stale' })
    const auth = await load()
    storage.set(auth.STORAGE_KEY, { token: 'stale', user: makeUser() })
    auth.restore()
    const me = await auth.fetchMe()
    expect(me.staff_no).toBe('2024001')
    expect(auth.state.token).toBe('tok-1')
    expect(server.paths()).toEqual(['GET /api/mp/me', 'POST /api/mp/auth/login', 'GET /api/mp/me'])
  })

  it('账号已被解绑（如管理员强制解绑）：清除本地登录并跳到绑定页', async () => {
    backend({ bound: false, valid: () => false })
    const auth = await load()
    storage.set(auth.STORAGE_KEY, { token: 'revoked', user: makeUser() })
    auth.restore()
    await expect(auth.fetchMe()).rejects.toMatchObject({ code: 'NOT_BOUND' })
    expect(auth.state.token).toBeNull()
    expect(storage.has(auth.STORAGE_KEY)).toBe(false)
    expect(pageStack).toEqual(['/pages/bind/index'])
  })
})

describe('绑定', () => {
  async function unboundAuth() {
    backend({ bound: false })
    const auth = await load()
    await auth.bootstrap()
    server.requests = []
    return auth
  }

  it('成功后保存凭证', async () => {
    const auth = await unboundAuth()
    server.handle(() => ({ statusCode: 200, data: tokenResp('tok-bound') }))
    const user = await auth.bind({ staffNo: ' 2024001 ', password: 'Hazard@2026', newPassword: 'NewPass123' })
    expect(user.name).toBe('学生甲')
    expect(server.requests[0].data).toEqual({
      bind_token: 'bind-1',
      staff_no: '2024001',
      password: 'Hazard@2026',
      new_password: 'NewPass123',
    })
    expect(auth.state).toMatchObject({ token: 'tok-bound', bindToken: null })
    expect(storage.get(auth.STORAGE_KEY)).toMatchObject({ token: 'tok-bound' })
  })

  it('需要修改初始密码时把错误码交给页面处理，不弹提示', async () => {
    const auth = await unboundAuth()
    server.handle(() => errorResp(400, 'PASSWORD_CHANGE_REQUIRED', '首次绑定需要修改初始密码'))
    await expect(auth.bind({ staffNo: '2024001', password: 'x' })).rejects.toMatchObject({
      code: 'PASSWORD_CHANGE_REQUIRED',
    })
    expect(server.requests[0].data).toMatchObject({ new_password: null })
    expect(fakeUni().showToast).not.toHaveBeenCalled()
    expect(auth.state.token).toBeNull()
  })

  it('密码错误不重试', async () => {
    const auth = await unboundAuth()
    server.handle(() => errorResp(401, 'INVALID_CREDENTIALS', '学工号或密码错误'))
    await expect(auth.bind({ staffNo: '2024001', password: 'bad' })).rejects.toMatchObject({
      code: 'INVALID_CREDENTIALS',
    })
    expect(server.requests).toHaveLength(1)
  })

  it('绑定凭证过期时换新凭证再试一次', async () => {
    const auth = await unboundAuth()
    server.handle((req) => {
      if (req.path === '/api/mp/auth/login') return { statusCode: 200, data: { bound: false, bind_token: 'bind-new' } }
      const body = req.data as { bind_token: string }
      return body.bind_token === 'bind-new'
        ? { statusCode: 200, data: tokenResp('tok-bound') }
        : errorResp(401, 'TOKEN_EXPIRED')
    })
    await auth.bind({ staffNo: '2024001', password: 'p' })
    expect(server.paths()).toEqual(['POST /api/mp/auth/bind', 'POST /api/mp/auth/login', 'POST /api/mp/auth/bind'])
    expect(auth.state.token).toBe('tok-bound')
  })
})

describe('账号操作', () => {
  it('修改密码后换用新凭证', async () => {
    const auth = await load()
    storage.set(auth.STORAGE_KEY, { token: 'old', user: makeUser({ must_change_password: true }) })
    auth.restore()
    server.handle(() => ({ statusCode: 200, data: tokenResp('tok-new') }))
    await auth.changePassword('Hazard@2026', 'NewPass123')
    expect(server.requests[0]).toMatchObject({
      path: '/api/mp/auth/change-password',
      header: { Authorization: 'Bearer old' },
      data: { old_password: 'Hazard@2026', new_password: 'NewPass123' },
    })
    expect(auth.state.token).toBe('tok-new')
    expect(auth.state.user?.must_change_password).toBe(false)
  })

  it('解除绑定后清除本地登录并回到绑定页', async () => {
    const auth = await load()
    storage.set(auth.STORAGE_KEY, { token: 't', user: makeUser() })
    auth.restore()
    server.handle((req) =>
      req.path === '/api/mp/auth/unbind'
        ? { statusCode: 204, data: '' }
        : { statusCode: 200, data: { bound: false, bind_token: 'bind-x' } },
    )
    await auth.unbind()
    expect(server.paths()).toEqual(['POST /api/mp/auth/unbind', 'POST /api/mp/auth/login'])
    expect(storage.has(auth.STORAGE_KEY)).toBe(false)
    expect(auth.state.bindToken).toBe('bind-x')
    expect(pageStack).toEqual(['/pages/bind/index'])
  })

  it('isHandler 跟随用户角色', async () => {
    const auth = await load()
    expect(auth.isHandler.value).toBe(false)
    storage.set(auth.STORAGE_KEY, { token: 't', user: makeUser({ roles: ['reporter', 'handler'] }) })
    auth.restore()
    expect(auth.isHandler.value).toBe(true)
  })
})
