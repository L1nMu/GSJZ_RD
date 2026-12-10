/**
 * 登录状态与登录流程。
 *
 * 启动时自动登录：wx.login 取 code → POST /auth/login。
 * - 已绑定：保存登录凭证；凭证过期后由请求封装自动重新登录。
 * - 未绑定：保存绑定凭证，跳到绑定页用学工号 + 密码绑定。
 * 登录凭证和用户信息存本地，下次打开直接使用。
 */
import { computed, reactive, toRaw } from 'vue'

import { request, setRequestHooks } from '@/api/request'
import type { MpLoginResponse, TokenResponse, User } from '@/api/types'
import { config } from '@/config'
import { canHandle } from '@/utils/roles'
import { goBind, goChangePassword } from '@/utils/routes'

export const STORAGE_KEY = 'hazard-mp-auth'

interface Persisted {
  token: string
  user: User
}

export const state = reactive<{
  token: string | null
  user: User | null
  /** 未绑定时的绑定凭证（10 分钟有效） */
  bindToken: string | null
}>({ token: null, user: null, bindToken: null })

export const isHandler = computed(() => canHandle(state.user))

function persist(): void {
  try {
    if (state.token && state.user) {
      // 存原始对象，不存响应式代理
      const data: Persisted = { token: state.token, user: toRaw(state.user) }
      uni.setStorageSync(STORAGE_KEY, data)
    } else {
      uni.removeStorageSync(STORAGE_KEY)
    }
  } catch {
    // 本地存储不可用时只影响下次免登录
  }
}

export function restore(): void {
  try {
    const saved = uni.getStorageSync(STORAGE_KEY) as Partial<Persisted> | ''
    if (saved && saved.token && saved.user) {
      state.token = saved.token
      state.user = saved.user
    }
  } catch {
    // 忽略损坏的本地数据
  }
}

function setSession(resp: { access_token: string; user: User }): void {
  state.token = resp.access_token
  state.user = resp.user
  state.bindToken = null
  persist()
}

export function clearSession(): void {
  state.token = null
  state.user = null
  persist()
}

/** 取微信登录 code。开发版用固定的模拟 code，让后端模拟模式下绑定能保持。 */
export function getLoginCode(): Promise<string> {
  if (config.mockLoginId) return Promise.resolve(`mock:${config.mockLoginId}`)
  return new Promise((resolve, reject) => {
    uni.login({
      provider: 'weixin',
      success: (res) => (res.code ? resolve(res.code) : reject(new Error('wx.login 未返回 code'))),
      fail: (err) => reject(new Error(err.errMsg)),
    })
  })
}

export type LoginResult = 'bound' | 'unbound'

let pending: Promise<LoginResult> | null = null

/** 用微信身份登录。并发调用共用同一次登录。 */
export function login(): Promise<LoginResult> {
  pending ??= (async () => {
    try {
      const code = await getLoginCode()
      const resp = await request<MpLoginResponse>({
        url: '/auth/login',
        method: 'POST',
        data: { code },
        auth: false,
      })
      if (resp.bound && resp.access_token && resp.user) {
        setSession({ access_token: resp.access_token, user: resp.user })
        return 'bound'
      }
      clearSession()
      state.bindToken = resp.bind_token
      return 'unbound'
    } finally {
      pending = null
    }
  })()
  return pending
}

/** 重新登录并返回新凭证；未绑定时跳到绑定页并返回 null */
async function relogin(): Promise<string | null> {
  const result = await login()
  if (result === 'unbound') {
    goBind()
    return null
  }
  return state.token
}

/** 启动时调用：恢复本地登录；没有则自动登录；需要时跳到绑定页或改密码页 */
export async function bootstrap(): Promise<void> {
  restore()
  if (!state.token) {
    const result = await login()
    if (result === 'unbound') {
      goBind()
      return
    }
  }
  if (state.user?.must_change_password) goChangePassword(true)
}

export interface BindInput {
  staffNo: string
  password: string
  /** 账号仍是初始密码时必填 */
  newPassword?: string
}

/** 学工号 + 密码绑定当前微信。绑定凭证过期时自动换新再试一次。 */
export async function bind(input: BindInput): Promise<User> {
  const send = () =>
    request<TokenResponse>({
      url: '/auth/bind',
      method: 'POST',
      data: {
        bind_token: state.bindToken,
        staff_no: input.staffNo.trim(),
        password: input.password,
        new_password: input.newPassword || null,
      },
      auth: false,
      silent: true,
    })

  if (!state.bindToken && (await login()) === 'bound') return state.user as User
  let resp: TokenResponse
  try {
    resp = await send()
  } catch (err) {
    const code = (err as { code?: string }).code
    if (code !== 'TOKEN_EXPIRED' && code !== 'TOKEN_INVALID') throw err
    // 绑定凭证只有 10 分钟，停留过久后换新凭证再试
    if ((await login()) === 'bound') return state.user as User
    resp = await send()
  }
  setSession(resp)
  return resp.user
}

/** 修改密码。成功后旧凭证失效，换用新凭证。 */
export async function changePassword(oldPassword: string, newPassword: string): Promise<void> {
  const resp = await request<TokenResponse>({
    url: '/auth/change-password',
    method: 'POST',
    data: { old_password: oldPassword, new_password: newPassword },
    silent: true,
  })
  setSession(resp)
}

/** 刷新当前用户信息（角色、部门可能已被管理员调整） */
export async function fetchMe(): Promise<User> {
  const user = await request<User>({ url: '/me', silent: true })
  state.user = user
  persist()
  return user
}

/** 解除微信绑定，之后回到绑定页 */
export async function unbind(): Promise<void> {
  await request<void>({ url: '/auth/unbind', method: 'POST' })
  clearSession()
  await login()
  goBind()
}

setRequestHooks({
  getToken: () => state.token,
  relogin,
  clearToken: clearSession,
  onPasswordChangeRequired: () => goChangePassword(true),
})
