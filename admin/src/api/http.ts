import axios, { AxiosError, type AxiosInstance, type InternalAxiosRequestConfig } from 'axios'
import { ElMessage } from 'element-plus'

import type { ErrorBody } from './types'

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

declare module 'axios' {
  interface AxiosRequestConfig {
    /** 为 true 时不弹出全局错误提示（由调用方自行处理） */
    silent?: boolean
  }
}

export interface HttpHooks {
  getToken: () => string | null
  /** 登录失效（401）时调用：清除登录状态并跳转登录页 */
  onUnauthorized: () => void
  /** 后端要求先修改初始密码时调用 */
  onPasswordChangeRequired: () => void
}

let hooks: HttpHooks = {
  getToken: () => null,
  onUnauthorized: () => {},
  onPasswordChangeRequired: () => {},
}

/** 由 main.ts 在创建 store 和 router 后注入，避免模块间循环依赖 */
export function setHttpHooks(h: HttpHooks): void {
  hooks = h
}

export function toApiError(err: unknown): ApiError {
  if (err instanceof ApiError) return err
  if (err instanceof AxiosError) {
    const status = err.response?.status ?? 0
    const body = err.response?.data as Partial<ErrorBody> | undefined
    if (body?.error?.code) {
      return new ApiError(body.error.code, body.error.message, status, body.error.details)
    }
    if (!err.response) return new ApiError('NETWORK_ERROR', '网络异常，请检查网络后重试', 0)
    return new ApiError('HTTP_ERROR', `请求失败（${status}）`, status)
  }
  return new ApiError('UNKNOWN_ERROR', '发生未知错误', 0)
}

export function createHttp(): AxiosInstance {
  const instance = axios.create({ baseURL: '/api/admin', timeout: 15000 })

  instance.interceptors.request.use((config: InternalAxiosRequestConfig) => {
    const token = hooks.getToken()
    if (token) config.headers.set('Authorization', `Bearer ${token}`)
    return config
  })

  instance.interceptors.response.use(
    (resp) => resp,
    (err: unknown) => {
      const apiError = toApiError(err)
      const config = err instanceof AxiosError ? err.config : undefined
      const hadToken = Boolean(config?.headers?.Authorization)
      if (apiError.status === 401 && hadToken) {
        // 登录过期或在别处修改了密码
        hooks.onUnauthorized()
      } else if (apiError.code === 'PASSWORD_CHANGE_REQUIRED') {
        hooks.onPasswordChangeRequired()
      }
      if (!config?.silent) ElMessage.error(apiError.message)
      return Promise.reject(apiError)
    },
  )
  return instance
}

export const http = createHttp()
