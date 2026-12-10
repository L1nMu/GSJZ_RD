/** 页面配置与代码中的路由常量保持一致 */
import { existsSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'

import { describe, expect, it } from 'vitest'

import { ROUTES, TAB_ROUTES } from '@/utils/routes'

const src = resolve(__dirname, '../src')
const pagesJson = JSON.parse(readFileSync(resolve(src, 'pages.json'), 'utf8')) as {
  pages: { path: string }[]
  tabBar: { list: { pagePath: string }[] }
}
const manifest = JSON.parse(readFileSync(resolve(src, 'manifest.json'), 'utf8'))

describe('pages.json', () => {
  const registered = pagesJson.pages.map((p) => `/${p.path}`)

  it('启动页是上报页，底部导航为上报、我的上报、消息、我的', () => {
    expect(registered[0]).toBe(ROUTES.report)
    expect(pagesJson.tabBar.list.map((t) => `/${t.pagePath}`)).toEqual(TAB_ROUTES)
  })

  it('每个路由常量都已注册且有页面文件', () => {
    expect(new Set(registered)).toEqual(new Set(Object.values(ROUTES)))
    for (const route of registered) expect(existsSync(resolve(src, `${route.slice(1)}.vue`)), route).toBe(true)
  })
})

describe('manifest.json', () => {
  it('暂用 touristappid，声明定位用途', () => {
    expect(manifest['mp-weixin'].appid).toBe('touristappid')
    expect(manifest['mp-weixin'].requiredPrivateInfos).toContain('getLocation')
  })
})
