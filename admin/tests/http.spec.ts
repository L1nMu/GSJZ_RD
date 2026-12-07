import type { AxiosAdapter, AxiosResponse, InternalAxiosRequestConfig } from 'axios'
import { AxiosError } from 'axios'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const messageError = vi.fn()
vi.mock('element-plus', () => ({ ElMessage: { error: (m: string) => messageError(m) } }))

const { ApiError, createHttp, setHttpHooks } = await import('@/api/http')

function respond(status: number, data: unknown): AxiosAdapter {
  return async (config: InternalAxiosRequestConfig) => {
    const response = { data, status, statusText: '', headers: {}, config } as AxiosResponse
    if (status >= 400) {
      throw new AxiosError('fail', String(status), config, null, response)
    }
    return response
  }
}

const hooks = {
  getToken: vi.fn<() => string | null>(() => 'tok-1'),
  onUnauthorized: vi.fn(),
  onPasswordChangeRequired: vi.fn(),
}

beforeEach(() => {
  vi.clearAllMocks()
  hooks.getToken.mockReturnValue('tok-1')
  setHttpHooks(hooks)
})

describe('http', () => {
  it('附带登录凭证，baseURL 为 /api/admin', async () => {
    const http = createHttp()
    let seen: InternalAxiosRequestConfig | undefined
    http.defaults.adapter = async (config) => {
      seen = config
      return respond(200, { ok: 1 })(config)
    }
    const resp = await http.get('/me')
    expect(resp.data).toEqual({ ok: 1 })
    expect(seen?.baseURL).toBe('/api/admin')
    expect(seen?.headers.get('Authorization')).toBe('Bearer tok-1')
  })

  it('解析统一错误格式并弹出提示', async () => {
    const http = createHttp()
    http.defaults.adapter = respond(409, { error: { code: 'ILLEGAL_TRANSITION', message: '状态不允许' } })
    const err = await http.get('/x').catch((e: unknown) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err).toMatchObject({ code: 'ILLEGAL_TRANSITION', message: '状态不允许', status: 409 })
    expect(messageError).toHaveBeenCalledWith('状态不允许')
    expect(hooks.onUnauthorized).not.toHaveBeenCalled()
  })

  it('silent 请求不弹提示', async () => {
    const http = createHttp()
    http.defaults.adapter = respond(400, { error: { code: 'X', message: 'm' } })
    await http.get('/x', { silent: true }).catch(() => {})
    expect(messageError).not.toHaveBeenCalled()
  })

  it('带凭证的请求返回 401 → 触发登录失效处理', async () => {
    const http = createHttp()
    http.defaults.adapter = respond(401, { error: { code: 'TOKEN_REVOKED', message: '登录已失效' } })
    await http.get('/me').catch(() => {})
    expect(hooks.onUnauthorized).toHaveBeenCalledOnce()
  })

  it('未带凭证（如登录接口）返回 401 不触发登录失效处理', async () => {
    hooks.getToken.mockReturnValue(null)
    const http = createHttp()
    http.defaults.adapter = respond(401, { error: { code: 'INVALID_CREDENTIALS', message: '学工号或密码错误' } })
    const err = await http.post('/auth/login', {}).catch((e: unknown) => e)
    expect(err).toMatchObject({ code: 'INVALID_CREDENTIALS' })
    expect(hooks.onUnauthorized).not.toHaveBeenCalled()
  })

  it('须修改初始密码 → 触发跳转', async () => {
    const http = createHttp()
    http.defaults.adapter = respond(403, { error: { code: 'PASSWORD_CHANGE_REQUIRED', message: '请先修改初始密码' } })
    await http.get('/x').catch(() => {})
    expect(hooks.onPasswordChangeRequired).toHaveBeenCalledOnce()
  })

  it('网络错误和非统一格式错误', async () => {
    const http = createHttp()
    http.defaults.adapter = async (config) => {
      throw new AxiosError('Network Error', 'ERR_NETWORK', config)
    }
    expect(await http.get('/x').catch((e: unknown) => e)).toMatchObject({ code: 'NETWORK_ERROR' })
    http.defaults.adapter = respond(502, '<html>Bad Gateway</html>')
    expect(await http.get('/x').catch((e: unknown) => e)).toMatchObject({ code: 'HTTP_ERROR', status: 502 })
  })
})
