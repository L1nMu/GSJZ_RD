/**
 * 模拟 uni 全局对象和 getCurrentPages，每个用例前重置。
 *
 * 后端用 server.handle 模拟：按 "METHOD /path" 返回 { statusCode, data }。
 */
import { beforeEach, vi } from 'vitest'

export interface FakeRequest {
  method: string
  url: string
  path: string
  header: Record<string, string>
  data: unknown
  /** uploadFile 时为文件路径 */
  filePath?: string
}

export interface FakeResponse {
  statusCode: number
  data?: unknown
}

type Handler = (req: FakeRequest) => FakeResponse | 'network-error'

export const server = {
  requests: [] as FakeRequest[],
  handler: (() => ({ statusCode: 404, data: {} })) as Handler,
  handle(h: Handler) {
    this.handler = h
  },
  paths(): string[] {
    return this.requests.map((r) => `${r.method} ${r.path}`)
  },
}

export const storage = new Map<string, unknown>()
export const pageStack: string[] = []

const API = 'http://localhost:8000'

function dispatch(req: FakeRequest, success: (r: FakeResponse) => void, fail: (e: unknown) => void) {
  server.requests.push(req)
  const resp = server.handler(req)
  // 模拟异步回调
  setTimeout(() => (resp === 'network-error' ? fail({ errMsg: 'request:fail' }) : success(resp)), 0)
}

function makeUni() {
  return {
    request: vi.fn((opts: UniApp.RequestOptions) => {
      dispatch(
        {
          method: opts.method ?? 'GET',
          url: opts.url,
          path: opts.url.replace(API, ''),
          header: (opts.header ?? {}) as Record<string, string>,
          data: opts.data,
        },
        (r) => opts.success?.({ statusCode: r.statusCode, data: r.data } as UniApp.RequestSuccessCallbackResult),
        (e) => opts.fail?.(e as UniApp.GeneralCallbackResult),
      )
    }),
    uploadFile: vi.fn((opts: UniApp.UploadFileOption) => {
      dispatch(
        {
          method: 'UPLOAD',
          url: opts.url!,
          path: opts.url!.replace(API, ''),
          header: (opts.header ?? {}) as Record<string, string>,
          data: { name: opts.name },
          filePath: opts.filePath,
        },
        // uploadFile 的 data 总是字符串
        (r) =>
          opts.success?.({
            statusCode: r.statusCode,
            data: typeof r.data === 'string' ? r.data : JSON.stringify(r.data),
          } as UniApp.UploadFileSuccessCallbackResult),
        (e) => opts.fail?.(e as UniApp.GeneralCallbackResult),
      )
    }),
    login: vi.fn((opts: UniApp.LoginOptions) => {
      opts.success?.({ code: 'real-wx-code', errMsg: 'login:ok' } as UniApp.LoginRes)
    }),
    showToast: vi.fn(),
    showModal: vi.fn(),
    reLaunch: vi.fn((opts: { url: string }) => {
      pageStack.splice(0, pageStack.length, opts.url.split('?')[0])
    }),
    navigateTo: vi.fn((opts: { url: string }) => {
      pageStack.push(opts.url.split('?')[0])
    }),
    navigateBack: vi.fn(),
    getStorageSync: vi.fn((key: string) => (storage.has(key) ? structuredClone(storage.get(key)) : '')),
    setStorageSync: vi.fn((key: string, value: unknown) => {
      storage.set(key, structuredClone(value))
    }),
    removeStorageSync: vi.fn((key: string) => {
      storage.delete(key)
    }),
  }
}

export type FakeUni = ReturnType<typeof makeUni>

export function fakeUni(): FakeUni {
  return (globalThis as unknown as { uni: FakeUni }).uni
}

beforeEach(() => {
  server.requests = []
  server.handler = () => ({ statusCode: 404, data: {} })
  storage.clear()
  pageStack.splice(0)
  ;(globalThis as Record<string, unknown>).uni = makeUni()
  ;(globalThis as Record<string, unknown>).getCurrentPages = () =>
    pageStack.map((p) => ({ route: p.replace(/^\//, '') }))
  vi.resetModules()
})
