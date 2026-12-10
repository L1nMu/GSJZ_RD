import { describe, expect, it, vi } from 'vitest'

import type { RequestHooks } from '@/api/request'

import { errorResp } from './fixtures'
import { fakeUni, server } from './setup'

async function load(overrides: Partial<RequestHooks> = {}) {
  const mod = await import('@/api/request')
  const hooks = {
    getToken: vi.fn(() => 'tok-1' as string | null),
    relogin: vi.fn(async () => 'tok-2' as string | null),
    clearToken: vi.fn(),
    onPasswordChangeRequired: vi.fn(),
    ...overrides,
  }
  mod.setRequestHooks(hooks)
  return { ...mod, hooks }
}

describe('request', () => {
  it('拼接 /api/mp 前缀、带登录凭证并返回数据', async () => {
    const { request } = await load()
    server.handle(() => ({ statusCode: 200, data: { ok: 1 } }))
    await expect(request({ url: '/me' })).resolves.toEqual({ ok: 1 })
    const [req] = server.requests
    expect(req.url).toBe('http://localhost:8000/api/mp/me')
    expect(req.header.Authorization).toBe('Bearer tok-1')
  })

  it('还没有凭证时先自动登录', async () => {
    const { request, hooks } = await load({ getToken: vi.fn(() => null) })
    server.handle(() => ({ statusCode: 200, data: {} }))
    await request({ url: '/me' })
    expect(hooks.relogin).toHaveBeenCalledOnce()
    expect(server.requests[0].header.Authorization).toBe('Bearer tok-2')
  })

  it('未绑定时不发请求、不弹提示，返回 NOT_BOUND', async () => {
    const { request } = await load({ getToken: vi.fn(() => null), relogin: vi.fn(async () => null) })
    await expect(request({ url: '/me' })).rejects.toMatchObject({ code: 'NOT_BOUND' })
    expect(server.requests).toHaveLength(0)
    expect(fakeUni().showToast).not.toHaveBeenCalled()
  })

  it('401 时清除凭证、重新登录并重试一次', async () => {
    const { request, hooks } = await load()
    server.handle((req) =>
      req.header.Authorization === 'Bearer tok-2'
        ? { statusCode: 200, data: { ok: 1 } }
        : errorResp(401, 'TOKEN_EXPIRED'),
    )
    await expect(request({ url: '/me' })).resolves.toEqual({ ok: 1 })
    expect(hooks.clearToken).toHaveBeenCalled()
    expect(server.requests).toHaveLength(2)
  })

  it('重试后仍 401 不再循环，提示错误', async () => {
    const { request } = await load()
    server.handle(() => errorResp(401, 'TOKEN_REVOKED', '登录已失效，请重新登录'))
    await expect(request({ url: '/me' })).rejects.toMatchObject({ code: 'TOKEN_REVOKED', status: 401 })
    expect(server.requests).toHaveLength(2)
    expect(fakeUni().showToast).toHaveBeenCalledWith(expect.objectContaining({ title: '登录已失效，请重新登录' }))
  })

  it('auth: false 不带凭证，401（如密码错误）不触发重新登录', async () => {
    const { request, hooks } = await load()
    server.handle(() => errorResp(401, 'INVALID_CREDENTIALS', '学工号或密码错误'))
    await expect(
      request({ url: '/auth/bind', method: 'POST', auth: false, silent: true }),
    ).rejects.toMatchObject({ code: 'INVALID_CREDENTIALS' })
    expect(server.requests[0].header.Authorization).toBeUndefined()
    expect(hooks.relogin).not.toHaveBeenCalled()
    expect(hooks.clearToken).not.toHaveBeenCalled()
    expect(fakeUni().showToast).not.toHaveBeenCalled() // silent
  })

  it('后端要求先改初始密码时通知登录模块', async () => {
    const { request, hooks } = await load()
    server.handle(() => errorResp(403, 'PASSWORD_CHANGE_REQUIRED', '请先修改初始密码'))
    await expect(request({ url: '/files' })).rejects.toMatchObject({ code: 'PASSWORD_CHANGE_REQUIRED' })
    expect(hooks.onPasswordChangeRequired).toHaveBeenCalledOnce()
  })

  it('错误转换：后端错误体、非标准错误、网络异常', async () => {
    const { request } = await load()
    server.handle(() => errorResp(422, 'VALIDATION_ERROR', '参数错误'))
    await expect(request({ url: '/x' })).rejects.toMatchObject({ code: 'VALIDATION_ERROR', message: '参数错误', status: 422 })

    server.handle(() => ({ statusCode: 502, data: '<html>Bad Gateway</html>' }))
    await expect(request({ url: '/x' })).rejects.toMatchObject({ code: 'HTTP_ERROR', message: '请求失败（502）' })

    server.handle(() => 'network-error')
    await expect(request({ url: '/x' })).rejects.toMatchObject({ code: 'NETWORK_ERROR', status: 0 })
    expect(fakeUni().showToast).toHaveBeenCalledTimes(3)
  })
})

describe('uploadImage', () => {
  it('以 file 字段上传并解析字符串响应', async () => {
    const { uploadImage } = await load()
    server.handle(() => ({ statusCode: 201, data: { id: 'f-1', content_type: 'image/jpeg', size_bytes: 10 } }))
    await expect(uploadImage('wxfile://tmp/a.jpg')).resolves.toEqual({
      id: 'f-1',
      content_type: 'image/jpeg',
      size_bytes: 10,
    })
    const [req] = server.requests
    expect(req.url).toBe('http://localhost:8000/api/mp/files')
    expect(req.filePath).toBe('wxfile://tmp/a.jpg')
    expect(req.data).toEqual({ name: 'file' })
    expect(req.header.Authorization).toBe('Bearer tok-1')
  })

  it('上传遇到 401 同样重新登录后重试，错误体为字符串也能解析', async () => {
    const { uploadImage } = await load()
    server.handle((req) =>
      req.header.Authorization === 'Bearer tok-2'
        ? errorResp(415, 'UNSUPPORTED_FILE_TYPE', '只支持 JPG、PNG、WEBP 图片')
        : errorResp(401, 'TOKEN_EXPIRED'),
    )
    await expect(uploadImage('a.gif')).rejects.toMatchObject({ code: 'UNSUPPORTED_FILE_TYPE', status: 415 })
    expect(server.requests).toHaveLength(2)
  })
})
