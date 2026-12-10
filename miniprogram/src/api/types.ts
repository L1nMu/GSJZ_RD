// 与后端 app/modules/account/schemas.py 对应

export type Role = 'reporter' | 'handler' | 'dispatcher' | 'admin'

export interface DepartmentBrief {
  id: number
  name: string
}

export interface User {
  id: number
  staff_no: string
  name: string
  phone: string | null // 已脱敏
  identity_type: 'student' | 'staff'
  department: DepartmentBrief | null
  roles: Role[]
  must_change_password: boolean
  wechat_bound: boolean
}

export interface TokenResponse {
  access_token: string
  token_type: string
  expires_in: number
  user: User
}

/** POST /api/mp/auth/login：已绑定返回登录凭证，未绑定返回绑定凭证 */
export interface MpLoginResponse {
  bound: boolean
  access_token: string | null
  expires_in: number | null
  user: User | null
  bind_token: string | null
}

export interface StoredFileOut {
  id: string
  content_type: string
  size_bytes: number
}

// 后端统一错误格式：{"error": {"code", "message", "details?"}}
export interface ErrorBody {
  error: { code: string; message: string; details?: unknown }
}
