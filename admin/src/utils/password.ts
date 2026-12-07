// 与后端 validate_new_password 一致：8–64 位，同时包含字母和数字
export const PASSWORD_RULE = /^(?=.*[A-Za-z])(?=.*\d).{8,64}$/
export const PASSWORD_HINT = '8–64 位，且同时包含字母和数字'

export function isStrongPassword(value: string): boolean {
  return PASSWORD_RULE.test(value)
}
