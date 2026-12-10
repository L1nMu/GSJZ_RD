// 与后端 validate_new_password 一致：8–64 位，同时包含字母和数字
export const PASSWORD_RULE = /^(?=.*[A-Za-z])(?=.*\d).{8,64}$/
export const PASSWORD_HINT = '8–64 位，且同时包含字母和数字'

export function isStrongPassword(value: string): boolean {
  return PASSWORD_RULE.test(value)
}

/** 校验新密码和确认密码，返回错误提示；通过时返回 null */
export function checkNewPassword(newPassword: string, confirm: string, old?: string): string | null {
  if (!isStrongPassword(newPassword)) return `新密码须为${PASSWORD_HINT}`
  if (newPassword !== confirm) return '两次输入的新密码不一致'
  if (old !== undefined && newPassword === old) return '新密码不能与原密码相同'
  return null
}
