import { http } from './http'
import type { TokenResponse, User } from './types'

export async function login(staffNo: string, password: string): Promise<TokenResponse> {
  const { data } = await http.post<TokenResponse>(
    '/auth/login',
    { staff_no: staffNo, password },
    { silent: true }, // 登录页自己显示错误
  )
  return data
}

export async function changePassword(oldPassword: string, newPassword: string): Promise<TokenResponse> {
  const { data } = await http.post<TokenResponse>(
    '/auth/change-password',
    { old_password: oldPassword, new_password: newPassword },
    { silent: true },
  )
  return data
}

export async function fetchMe(): Promise<User> {
  const { data } = await http.get<User>('/me')
  return data
}
