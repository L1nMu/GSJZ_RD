/**
 * 运行配置，来自构建时环境变量（见 .env.example）。
 *
 * - VITE_API_BASE：后端地址（不含 /api/mp）。开发版默认 http://localhost:8000，发布版必填 HTTPS。
 * - VITE_MOCK_LOGIN_ID：开发版的模拟微信登录标识。后端模拟模式下 code "mock:<标识>" 固定对应
 *   同一个 openid，绑定才能保持；开发版默认 "devtools"，设为空字符串则改用真实 wx.login。
 *   发布版一律使用真实 wx.login。
 */
export interface AppConfig {
  apiBase: string
  mockLoginId: string
}

export interface EnvLike {
  DEV: boolean
  VITE_API_BASE?: string
  VITE_MOCK_LOGIN_ID?: string
}

export function resolveConfig(env: EnvLike): AppConfig {
  const apiBase = (env.VITE_API_BASE || (env.DEV ? 'http://localhost:8000' : '')).replace(/\/+$/, '')
  const mockLoginId = env.DEV ? (env.VITE_MOCK_LOGIN_ID ?? 'devtools').trim() : ''
  return { apiBase, mockLoginId }
}

export const config: AppConfig = resolveConfig(import.meta.env as unknown as EnvLike)
