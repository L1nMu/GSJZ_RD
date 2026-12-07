import type { Role } from '@/api/types'

export interface MenuItem {
  title: string
  path?: string
  icon?: string // @element-plus/icons-vue 组件名
  roles?: Role[] // 为空表示管理端所有人可见
  children?: MenuItem[]
}

const DISPATCH: Role[] = ['dispatcher', 'admin']
const ADMIN_ONLY: Role[] = ['admin']

// 侧边菜单。路由的 meta.roles 必须与这里一致（见 router/index.ts）
export const MENU: MenuItem[] = [
  { title: '工作台', path: '/dashboard', icon: 'Odometer', roles: DISPATCH },
  { title: '工单台账', path: '/tickets', icon: 'Tickets', roles: DISPATCH },
  {
    title: '基础配置',
    icon: 'Setting',
    roles: ADMIN_ONLY,
    children: [
      { title: '部门管理', path: '/config/departments' },
      { title: '楼栋楼层', path: '/config/buildings' },
      { title: '隐患类型', path: '/config/categories' },
      { title: '系统参数', path: '/config/settings' },
    ],
  },
  { title: '用户与权限', path: '/users', icon: 'User', roles: ADMIN_ONLY },
  { title: '操作日志', path: '/audit-logs', icon: 'Document', roles: ADMIN_ONLY },
]

/** 按角色过滤菜单；子菜单全部不可见时隐藏父菜单 */
export function filterMenu(items: MenuItem[], roles: readonly Role[]): MenuItem[] {
  const allowed = (item: MenuItem) => !item.roles?.length || item.roles.some((r) => roles.includes(r))
  return items.filter(allowed).flatMap((item) => {
    if (!item.children) return [item]
    const children = filterMenu(item.children, roles)
    return children.length ? [{ ...item, children }] : []
  })
}

/** 登录后的默认首页：第一个可见菜单 */
export function homePath(roles: readonly Role[]): string {
  const first = filterMenu(MENU, roles)[0]
  return first?.path ?? first?.children?.[0]?.path ?? '/forbidden'
}
