/** 页面路径。底部导航页只能用 switchTab / reLaunch 跳转。 */
export const ROUTES = {
  report: '/pages/report/index',
  myReports: '/pages/my-reports/index',
  messages: '/pages/messages/index',
  mine: '/pages/mine/index',
  bind: '/pages/bind/index',
  changePassword: '/pages/change-password/index',
  handler: '/pages/handler/index',
} as const

export const TAB_ROUTES: readonly string[] = [
  ROUTES.report,
  ROUTES.myReports,
  ROUTES.messages,
  ROUTES.mine,
]

/** 当前页面路径（如 /pages/bind/index），没有页面时返回空字符串 */
export function currentRoute(): string {
  const pages = getCurrentPages()
  const top = pages[pages.length - 1]
  return top?.route ? `/${top.route}` : ''
}

/** 进入绑定页（清空页面栈，绑定前不能回到其他页面） */
export function goBind(): void {
  if (currentRoute() !== ROUTES.bind) uni.reLaunch({ url: ROUTES.bind })
}

/** 进入改密码页（强制改密时不允许返回） */
export function goChangePassword(force = false): void {
  if (currentRoute() === ROUTES.changePassword) return
  const url = `${ROUTES.changePassword}${force ? '?force=1' : ''}`
  if (force) uni.reLaunch({ url })
  else uni.navigateTo({ url })
}

/** 回到首页（上报页） */
export function goHome(): void {
  uni.reLaunch({ url: ROUTES.report })
}
