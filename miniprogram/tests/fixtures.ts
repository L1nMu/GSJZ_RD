import type { User } from '@/api/types'

export function makeUser(overrides: Partial<User> = {}): User {
  return {
    id: 1,
    staff_no: '2024001',
    name: '学生甲',
    phone: '138****0001',
    identity_type: 'student',
    department: null,
    roles: ['reporter'],
    must_change_password: false,
    wechat_bound: true,
    ...overrides,
  }
}

export function tokenResp(token: string, user: User = makeUser()) {
  return { access_token: token, token_type: 'bearer', expires_in: 3600, user }
}

export function errorResp(statusCode: number, code: string, message = code) {
  return { statusCode, data: { error: { code, message } } }
}
