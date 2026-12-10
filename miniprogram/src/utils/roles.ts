import type { Role, User } from '@/api/types'

export const ROLE_LABELS: Record<Role, string> = {
  reporter: '上报人',
  handler: '处置人员',
  dispatcher: '调度员',
  admin: '系统管理员',
}

/** 小程序里只展示与小程序有关的角色（调度员、管理员在 Web 管理端工作） */
export function roleText(user: User | null): string {
  if (!user) return ''
  return user.roles
    .filter((r) => r === 'reporter' || r === 'handler')
    .map((r) => ROLE_LABELS[r])
    .join('、')
}

/** "我的"页是否显示处置工作台入口 */
export function canHandle(user: User | null): boolean {
  return user?.roles.includes('handler') ?? false
}
