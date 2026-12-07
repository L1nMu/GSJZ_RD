import { describe, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import { filterMenu, homePath, MENU, type MenuItem } from '@/router/menu'
import { routes } from '@/router/index'

const titles = (items: MenuItem[]): string[] =>
  items.flatMap((i) => [i.title, ...titles(i.children ?? [])])

describe('menu', () => {
  it('调度员只看到工作台和工单台账', () => {
    expect(titles(filterMenu(MENU, ['dispatcher', 'reporter']))).toEqual(['工作台', '工单台账'])
  })

  it('系统管理员看到全部菜单', () => {
    expect(titles(filterMenu(MENU, ['admin']))).toEqual(titles(MENU))
  })

  it('只有上报人角色时没有菜单，首页为无权限页', () => {
    expect(filterMenu(MENU, ['reporter'])).toEqual([])
    expect(homePath(['reporter'])).toBe('/forbidden')
  })

  it('每个菜单项都有路由，且路由的角色限制与菜单一致', () => {
    const router = createRouter({ history: createMemoryHistory(), routes })
    const walk = (items: MenuItem[], inherited?: MenuItem['roles']): void => {
      for (const item of items) {
        const roles = item.roles ?? inherited
        if (item.path) {
          const route = router.resolve(item.path)
          expect(route.name, item.path).not.toBe('not-found')
          expect(route.meta.roles, item.path).toEqual(roles)
        }
        walk(item.children ?? [], roles)
      }
    }
    walk(MENU)
  })
})

describe('menu icons', () => {
  it('菜单用到的图标都已在布局中注册', async () => {
    const src = (await import('@/layouts/AdminLayout.vue?raw')).default as string
    for (const item of MENU) {
      if (item.icon) expect(src, item.icon).toMatch(new RegExp(`ICONS[^\\n]*\\b${item.icon}\\b`))
    }
  })
})
