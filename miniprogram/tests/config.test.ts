import { describe, expect, it } from 'vitest'

import { checkBuildEnv } from '../build-env'
import { resolveConfig } from '@/config'

describe('resolveConfig', () => {
  it('开发版默认连本机后端，并使用固定的模拟登录标识', () => {
    expect(resolveConfig({ DEV: true })).toEqual({ apiBase: 'http://localhost:8000', mockLoginId: 'devtools' })
  })

  it('开发版可改地址、改模拟标识，或设为空改用真实 wx.login', () => {
    expect(resolveConfig({ DEV: true, VITE_API_BASE: 'http://192.168.1.10:8000/', VITE_MOCK_LOGIN_ID: 'phone-a' }))
      .toEqual({ apiBase: 'http://192.168.1.10:8000', mockLoginId: 'phone-a' })
    expect(resolveConfig({ DEV: true, VITE_MOCK_LOGIN_ID: '' }).mockLoginId).toBe('')
  })

  it('发布版从不使用模拟登录', () => {
    const cfg = resolveConfig({ DEV: false, VITE_API_BASE: 'https://a.edu.cn', VITE_MOCK_LOGIN_ID: 'x' })
    expect(cfg).toEqual({ apiBase: 'https://a.edu.cn', mockLoginId: '' })
  })
})

describe('checkBuildEnv', () => {
  it('开发版不检查', () => {
    expect(() => checkBuildEnv('development', {})).not.toThrow()
  })

  it('发布版必须是 HTTPS 地址，且不能带模拟登录', () => {
    expect(() => checkBuildEnv('production', {})).toThrow('VITE_API_BASE')
    expect(() => checkBuildEnv('production', { VITE_API_BASE: 'http://a.edu.cn' })).toThrow('VITE_API_BASE')
    expect(() => checkBuildEnv('production', { VITE_API_BASE: 'https://a.edu.cn' })).not.toThrow()
    expect(() =>
      checkBuildEnv('production', { VITE_API_BASE: 'https://a.edu.cn', VITE_MOCK_LOGIN_ID: 'x' }),
    ).toThrow('VITE_MOCK_LOGIN_ID')
  })
})
