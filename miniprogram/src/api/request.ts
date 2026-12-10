/**
 * 小程序请求封装：uni.request / uni.uploadFile → Promise，统一处理登录凭证和错误。
 *
 * - 自动带登录凭证；还没有凭证时先自动登录（wx.login → /auth/login）。
 * - 凭证过期或失效（401）时自动重新登录并重试一次；未绑定则由登录模块跳到绑定页。
 * - 后端要求先修改初始密码时跳到改密码页。
 * - 错误统一转成 ApiError（message 可直接展示），默认弹出提示，silent 时由调用方处理。
 */
import { config } from '@/config'

import type { ErrorBody, StoredFileOut } from './types'

export const API_PREFIX = '/api/mp'

/** 接口错误：code 为后端错误码，message 为可直接展示的中文提示 */
export class ApiError extends Error {
  constructor(
    public readonly code: string,
    message: string,
    public readonly status: number,
    public readonly details?: unknown,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

export interface RequestHooks {
  getToken: () => string | null
  /** 重新登录：返回新凭证；当前微信未绑定账号时返回 null（并负责跳到绑定页） */
  relogin: () => Promise<string | null>
  /** 登录失效且无法自动恢复时清除本地凭证 */
  clearToken: () => void
  /** 后端要求先修改初始密码 */
  onPasswordChangeRequired: () => void
}

let hooks: RequestHooks = {
  getToken: () => null,
  relogin: async () => null,
  clearToken: () => {},
  onPasswordChangeRequired: () => {},
}

/** 由登录模块注入，避免请求封装与登录模块循环依赖 */
export function setRequestHooks(h: RequestHooks): void {
  hooks = h
}

export interface CommonOptions {
  /** 为 false 时不带登录凭证、也不自动登录（登录、绑定接口用） */
  auth?: boolean
  /** 为 true 时不弹出错误提示 */
  silent?: boolean
}

export interface RequestOptions extends CommonOptions {
  url: string
  /** 微信 wx.request 不支持 PATCH，小程序接口只用这几种方法 */
  method?: 'GET' | 'POST' | 'PUT' | 'DELETE'
  data?: Record<string, unknown> | unknown[]
  timeout?: number
}

interface RawResponse {
  statusCode: number
  data: unknown
}

type Send = (token: string | null) => Promise<RawResponse>

export function toApiError(status: number, data: unknown): ApiError {
  let body = data
  if (typeof body === 'string') {
    // uploadFile 返回的是字符串
    try {
      body = JSON.parse(body)
    } catch {
      body = undefined
    }
  }
  const err = (body as Partial<ErrorBody> | undefined)?.error
  if (err?.code) return new ApiError(err.code, err.message, status, err.details)
  return new ApiError('HTTP_ERROR', `请求失败（${status}）`, status)
}

const NETWORK_ERROR = () => new ApiError('NETWORK_ERROR', '网络异常，请检查网络后重试', 0)

export function showError(err: ApiError): void {
  uni.showToast({ title: err.message, icon: 'none', duration: 2500 })
}

async function execute(send: Send, opts: CommonOptions): Promise<unknown> {
  const useAuth = opts.auth !== false
  try {
    let token = useAuth ? hooks.getToken() : null
    if (useAuth && !token) {
      token = await hooks.relogin()
      if (!token) throw new ApiError('NOT_BOUND', '请先绑定账号', 401)
    }

    let resp = await send(token)
    if (resp.statusCode === 401 && token) {
      // 凭证过期、被吊销（改密码 / 解绑）：重新登录后重试一次
      hooks.clearToken()
      const fresh = await hooks.relogin()
      if (!fresh) throw new ApiError('NOT_BOUND', '请先绑定账号', 401)
      resp = await send(fresh)
    }

    if (resp.statusCode >= 200 && resp.statusCode < 300) return resp.data
    const err = toApiError(resp.statusCode, resp.data)
    if (err.status === 401 && useAuth) hooks.clearToken()
    if (err.code === 'PASSWORD_CHANGE_REQUIRED' && useAuth) hooks.onPasswordChangeRequired()
    throw err
  } catch (raw) {
    const err = raw instanceof ApiError ? raw : NETWORK_ERROR()
    // 未绑定时已跳转绑定页，不再提示
    if (!opts.silent && err.code !== 'NOT_BOUND') showError(err)
    throw err
  }
}

function authHeader(token: string | null): Record<string, string> {
  return token ? { Authorization: `Bearer ${token}` } : {}
}

export function request<T>(opts: RequestOptions): Promise<T> {
  const send: Send = (token) =>
    new Promise((resolve, reject) => {
      uni.request({
        url: config.apiBase + API_PREFIX + opts.url,
        method: opts.method ?? 'GET',
        data: opts.data as UniApp.RequestOptions['data'],
        header: { 'Content-Type': 'application/json', ...authHeader(token) },
        timeout: opts.timeout ?? 15000,
        dataType: 'json',
        success: (res) => resolve({ statusCode: res.statusCode, data: res.data }),
        fail: () => reject(NETWORK_ERROR()),
      })
    })
  return execute(send, opts) as Promise<T>
}

/** 上传一张照片（wx.uploadFile 经后端中转存储），返回文件 id 等信息 */
export async function uploadImage(filePath: string, opts: CommonOptions = {}): Promise<StoredFileOut> {
  const send: Send = (token) =>
    new Promise((resolve, reject) => {
      uni.uploadFile({
        url: config.apiBase + API_PREFIX + '/files',
        filePath,
        name: 'file',
        header: authHeader(token),
        timeout: 60000,
        success: (res) => resolve({ statusCode: res.statusCode, data: res.data }),
        fail: () => reject(NETWORK_ERROR()),
      })
    })
  const data = await execute(send, opts)
  return (typeof data === 'string' ? JSON.parse(data) : data) as StoredFileOut
}
