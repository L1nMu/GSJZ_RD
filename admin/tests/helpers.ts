import type { TokenResponse, User } from '@/api/types'

export function makeUser(overrides: Partial<User> = {}): User {
  return {
    id: 1,
    staff_no: 'd001',
    name: '调度员甲',
    phone: '138****0001',
    identity_type: 'staff',
    department: { id: 1, name: '保卫处' },
    roles: ['dispatcher', 'reporter'],
    must_change_password: false,
    wechat_bound: false,
    ...overrides,
  }
}

export function makeToken(user: Partial<User> = {}, token = 'tok-1'): TokenResponse {
  return { access_token: token, token_type: 'bearer', expires_in: 28800, user: makeUser(user) }
}
